"""
agent.py — Groq-powered QA agent (validate_schema + detect_anomalies + optional custom check).
"""

import json
import pandas as pd
from openai import OpenAI
from tools import validate_schema, detect_anomalies, check_business_rules

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "validate_schema",
            "description": "Validate that the sales data has all required columns and correct data types.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "detect_anomalies",
            "description": "Detect null values, negative sales figures, zero prices, and statistical outliers.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_business_rules",
            "description": "Check business rules: sell-through range, cost vs price margin, MTD >= WTD, YTD >= MTD, non-negative stock.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    
]

SYSTEM_PROMPT = """You are a Senior Data Quality Analyst specialising in retail sales data.
You have access to three tools to validate a weekly sales dataset:

1. validate_schema       — check required columns and data types
2. detect_anomalies      — find nulls, negatives, outliers
3. check_business_rules  — verify margins, accumulation rules, stock
4. run_custom_check      — run a bespoke user-defined check

Call ALL three standard tools in order, then call run_custom_check if an additional
user instruction is present. After all tool calls, produce a structured JSON report:
{
  "qa_summary": "<one-paragraph executive summary>",
  "overall_status": "PASS" | "FAIL" | "WARN",
  "tool_results": {
    "validate_schema": { ... },
    "detect_anomalies": { ... },
    "check_business_rules": { ... }
  },
  "custom_findings": { ... } | null,
  "total_issues": <integer>,
  "recommendations": ["<recommendation 1>", ...]
}
Return ONLY valid JSON — no markdown fences, no extra text.
"""


def _dispatch_tool(name, args, df):
    if name == "validate_schema":    return validate_schema(df)
    elif name == "detect_anomalies":     return detect_anomalies(df)
    elif name == "check_business_rules": return check_business_rules(df)
    else:                            return {"error": f"Unknown tool: {name}"}


GROQ_API_KEY = "Please put your API Key number here"  # noqa

def run_agent(df, status_callback=None):
    api_key = GROQ_API_KEY
    client = OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1")

    def emit(msg):
        if status_callback:
            status_callback(msg)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Please run all standard QA checks on the uploaded sales dataset and return the JSON report."
            ),
        },
    ]

    tool_results_store = {}
    final_text = ""

    for _ in range(12):
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=messages,
            tools=TOOL_DEFINITIONS,
            tool_choice="auto",
        )

        message = response.choices[0].message
        messages.append(message)

        if not message.tool_calls:
            final_text = message.content or ""
            break

        for tool_call in message.tool_calls:
            fn_name = tool_call.function.name
            fn_args = json.loads(tool_call.function.arguments or "{}")

            result = _dispatch_tool(fn_name, fn_args, df)

            _EMIT_LABELS = {
                "validate_schema":      "✅ Schema validation performed",
                "detect_anomalies":     "✅ Outlier & anomaly check performed",
                "check_business_rules": "✅ Business rules check performed",
            }
            if fn_name in _EMIT_LABELS:
                emit(_EMIT_LABELS[fn_name])

    
            tool_results_store[fn_name] = result

            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(result, default=str),
            })

    report = _extract_json(final_text)

    if not report:
        total = sum(len(r.get("issues", [])) for r in tool_results_store.values())
        report = {
            "qa_summary": "QA analysis complete. See tool_results for detailed findings.",
            "overall_status": "FAIL" if total > 0 else "PASS",
            "tool_results": tool_results_store,
            "total_issues": total,
            "recommendations": _generate_recommendations(tool_results_store),
        }

   
        

    emit("📋 Report ready!")
    return {
        "tool_results": tool_results_store,
    
        "report": report,
        "raw_text": final_text,
    }


def _extract_json(text):
    import re
    text = re.sub(r"```(?:json)?", "", text).strip().rstrip("`")
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    return None


def _generate_recommendations(tool_results):
    recs = []
    for result in tool_results.values():
        for issue in result.get("issues", []):
            itype = issue.get("type", "")
            if itype == "MISSING_COLUMNS":
                recs.append(f"Ensure all required columns are present: {issue.get('detail')}")
            elif itype == "NEGATIVE_SALES_QTY":
                recs.append("Investigate SKUs with negative sales quantities — may be return processing errors.")
            elif itype == "NEGATIVE_SALES_DOLLARS":
                recs.append("Investigate SKUs with negative sales dollars — may indicate refund misposting.")
            elif itype == "ZERO_OR_NEGATIVE_PRICE":
                recs.append("Fix zero or negative Retail Price entries before analysis.")
            elif itype == "OUTLIER_YTD_SALES":
                recs.append("Review YTD Sales outliers — verify these are genuine high performers, not data errors.")
    return recs or ["No critical issues found. Data quality looks good."]


# ─── LLM Visualisation Interpreter ───────────────────────────────────────────

VIZ_SYSTEM_PROMPT = """You are a data visualisation assistant for a retail sales dataset.

The dataset has these columns:
- Brand Name, Category, Product Name, SKU Number, Store Number
- Week to Date Sales $ (WTD), Month to Date Sales $ (MTD), Year to Date Sales $ (YTD)
- Week to Date Sales Quantity, Month to Date Sales Quantity, Year to Date Sales Quantity
- Week to Date Stock on Hand, Month to Date Stock on Hand, Year to Date Stock on Hand
- Unit Cost, Retail Price, Sell Through %

Supported chart kinds:
- grouped_bar: multiple period bars side by side
- stacked_bar: periods stacked
- horizontal_bar: ranked horizontal bars (good for top N, comparisons)
- pie: proportional breakdown
- waterfall: contribution of each group to total
- variance: each group vs the average (positive=green, negative=red)
- dual_axis: Sales $ as bar, Sales Qty as line on second axis

Supported dimensions: "Brand Name", "Category", "Product Name"
Supported periods: "WTD", "MTD", "YTD" (use list for multi-period charts)
Supported metrics: "sales_dollars", "qty", "sell_through", "margin", "stock", "avg_selling_price", "days_of_supply"
Supported aggregations: "sum", "mean", "max", "min", "avg"

Given a user instruction, return ONLY a JSON object with this schema:
{
  "is_visualisation": true,
  "chart_kind": "<one of the supported chart kinds>",
  "dimension": "<Brand Name | Category | Product Name>",
  "periods": ["WTD", "MTD", "YTD"],
  "metric": "<one of the supported metrics>",
  "aggregation": "<sum | mean | max | min | avg>",
  "top_n": <integer or null>,
  "title": "<concise chart title>"
}

Rules:
- For sell_through, margin, avg_selling_price: always use aggregation "mean"
- For top N products: use dimension "Product Name", horizontal_bar, top_n = N
- For "average": set aggregation to "mean"
- For sell_through, margin, stock, avg_selling_price, days_of_supply: periods = ["YTD"]
- For sales_dollars and qty metrics, if no period is mentioned use periods = ["WTD", "MTD", "YTD"]
- Return ONLY valid JSON, no markdown, no explanation.
"""


def interpret_viz_instruction(instruction: str, df: pd.DataFrame) -> dict | None:
    """
    Ask the LLM to parse a visualisation instruction into a structured spec.
    Returns a spec dict, or None if the LLM cannot interpret it.
    """
    client = OpenAI(api_key=GROQ_API_KEY, base_url="https://api.groq.com/openai/v1")

    brands     = sorted(df["Brand Name"].dropna().unique().tolist())
    categories = sorted(df["Category"].dropna().unique().tolist())
    context    = f"Available brands: {brands}\nAvailable categories: {categories}"

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": VIZ_SYSTEM_PROMPT},
                {"role": "user",   "content": f"{context}\n\nUser instruction: {instruction}"},
            ],
            max_tokens=400,
            temperature=0,
        )
        raw  = response.choices[0].message.content or ""
        spec = _extract_json(raw)
        if spec and spec.get("is_visualisation"):
            return spec
    except Exception:
        pass
    return None


INSIGHTS_SYSTEM_PROMPT = """You are a retail analytics expert. Given a chart title and its underlying data,
write 3-4 concise, actionable insights in plain English. Each insight should be a single sentence.
Focus on: top performers, underperformers, notable gaps, trends, or anomalies.
Return ONLY a JSON array of strings, e.g. ["Insight 1.", "Insight 2.", "Insight 3."]
No markdown, no extra text."""


def generate_insights(title: str, records: list[dict], dim_col: str, y_format: str) -> list[str]:
    """
    Ask the LLM to generate 3-4 insights from the chart data.
    Returns a list of insight strings.
    """
    import json as _json, re as _re

    client = OpenAI(api_key=GROQ_API_KEY, base_url="https://api.groq.com/openai/v1")
    sample   = records[:15]
    data_str = _json.dumps(sample, indent=2, default=str)

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": INSIGHTS_SYSTEM_PROMPT},
                {"role": "user",   "content": f"Chart: {title}\n\nData:\n{data_str}"},
            ],
            max_tokens=500,
            temperature=0.3,
        )
        raw = (response.choices[0].message.content or "").strip()

        # Try JSON array parse first
        match = _re.search(r"\[.*?\]", raw, _re.DOTALL)
        if match:
            try:
                parsed = _json.loads(match.group())
                if isinstance(parsed, list) and parsed:
                    return [str(i).strip() for i in parsed]
            except _json.JSONDecodeError:
                pass

        # Fallback: split on newlines / bullet points
        lines = [
            _re.sub(r"^[\-\*\d\.\s]+", "", ln).strip()
            for ln in raw.splitlines()
            if ln.strip() and len(ln.strip()) > 20
        ]
        if lines:
            return lines[:4]

    except Exception as e:
        print(f"generate_insights error: {e}")

    return []
