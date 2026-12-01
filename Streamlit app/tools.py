"""
tools.py — QA tool implementations for the Sales Data QA Agent.

Each function accepts a pandas DataFrame and returns a dict with findings.
These are called by the Gemini agent via function calling.
"""

import pandas as pd
import numpy as np
from typing import Any

REQUIRED_COLUMNS = [
    "Store Number",
    "Brand Name",
    "Category",
    "Product Name",
    "SKU Number",
    "Week to Date Sales Quantity",
    "Week to Date Sales $",
    "Week to Date Stock on Hand",
    "Month to Date Sales Quantity",
    "Month to Date Sales $",
    "Month to Date Stock on Hand",
    "Year to Date Sales Quantity",
    "Year to Date Sales $",
    "Year to Date Stock on Hand",
    "Unit Cost",
    "Retail Price",
    "Sell Through %",
]


def validate_schema(df: pd.DataFrame) -> dict[str, Any]:
    """Check that all required columns are present and have valid data types."""
    issues = []
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        issues.append({"type": "MISSING_COLUMNS", "detail": f"Missing columns: {missing}"})

    # Check for completely empty columns
    empty_cols = [c for c in df.columns if df[c].isna().all()]
    if empty_cols:
        issues.append({"type": "EMPTY_COLUMNS", "detail": f"All-null columns: {empty_cols}"})

    # Check numeric columns actually contain numbers
    numeric_cols = [
        "Week to Date Sales Quantity", "Week to Date Sales $",
        "Month to Date Sales Quantity", "Month to Date Sales $",
        "Year to Date Sales Quantity", "Year to Date Sales $",
        "Unit Cost", "Retail Price", "Sell Through %",
    ]
    for col in numeric_cols:
        if col in df.columns and not pd.api.types.is_numeric_dtype(df[col]):
            issues.append({"type": "WRONG_DTYPE", "detail": f"Column '{col}' is not numeric (found {df[col].dtype})"})

    row_count = len(df)
    return {
        "tool": "validate_schema",
        "status": "pass" if not issues else "fail",
        "row_count": row_count,
        "column_count": len(df.columns),
        "issues": issues,
        "summary": f"Schema validated: {row_count} rows, {len(df.columns)} columns, {len(issues)} issue(s) found.",
    }


def detect_anomalies(df: pd.DataFrame) -> dict[str, Any]:
    """Detect nulls, negative sales values, zero prices, and statistical outliers."""
    issues = []

    # Null checks
    null_counts = df.isnull().sum()
    null_cols = null_counts[null_counts > 0]
    for col, count in null_cols.items():
        issues.append({
            "type": "NULL_VALUES",
            "column": col,
            "count": int(count),
            "detail": f"{count} null value(s) in '{col}'",
        })

    # Negative sales quantities
    for col in ["Week to Date Sales Quantity", "Month to Date Sales Quantity", "Year to Date Sales Quantity"]:
        if col in df.columns:
            neg = df[df[col] < 0]
            if not neg.empty:
                issues.append({
                    "type": "NEGATIVE_SALES_QTY",
                    "column": col,
                    "count": int(len(neg)),
                    "skus": neg["SKU Number"].tolist()[:10],
                    "detail": f"{len(neg)} row(s) with negative quantity in '{col}'",
                })

    # Negative sales dollars
    for col in ["Week to Date Sales $", "Month to Date Sales $", "Year to Date Sales $"]:
        if col in df.columns:
            neg = df[df[col] < 0]
            if not neg.empty:
                issues.append({
                    "type": "NEGATIVE_SALES_DOLLARS",
                    "column": col,
                    "count": int(len(neg)),
                    "skus": neg["SKU Number"].tolist()[:10],
                    "detail": f"{len(neg)} row(s) with negative sales $ in '{col}'",
                })

    # Zero or missing retail price
    if "Retail Price" in df.columns:
        zero_price = df[df["Retail Price"] <= 0]
        if not zero_price.empty:
            issues.append({
                "type": "ZERO_OR_NEGATIVE_PRICE",
                "column": "Retail Price",
                "count": int(len(zero_price)),
                "skus": zero_price["SKU Number"].tolist()[:10],
                "detail": f"{len(zero_price)} row(s) with zero or negative Retail Price",
            })

    # Outlier detection using IQR for YTD Sales $
    if "Year to Date Sales $" in df.columns:
        col_data = df["Year to Date Sales $"].dropna()
        q1 = col_data.quantile(0.25)
        q3 = col_data.quantile(0.75)
        iqr = q3 - q1
        upper_fence = q3 + 3 * iqr
        outliers = df[df["Year to Date Sales $"] > upper_fence]
        if not outliers.empty:
            issues.append({
                "type": "OUTLIER_YTD_SALES",
                "column": "Year to Date Sales $",
                "count": int(len(outliers)),
                "threshold": round(float(upper_fence), 2),
                "skus": outliers["SKU Number"].tolist()[:10],
                "detail": f"{len(outliers)} row(s) with YTD Sales $ > {upper_fence:,.2f} (3×IQR outlier)",
            })

    return {
        "tool": "detect_anomalies",
        "status": "pass" if not issues else "fail",
        "issues": issues,
        "summary": f"Anomaly detection complete: {len(issues)} issue(s) found.",
    }


def check_business_rules(df: pd.DataFrame) -> dict[str, Any]:
    """Check business rules: sell-through logic, cost vs price, MTD >= WTD, YTD >= MTD."""
    issues = []

    # Sell Through % should be between 0 and 1 (or 0 and 100 if stored as percentage)
    if "Sell Through %" in df.columns:
        invalid_st = df[(df["Sell Through %"] < 0) | (df["Sell Through %"] > 1)]
        if not invalid_st.empty:
            issues.append({
                "type": "INVALID_SELL_THROUGH",
                "count": int(len(invalid_st)),
                "skus": invalid_st["SKU Number"].tolist()[:10],
                "detail": f"{len(invalid_st)} row(s) with Sell Through % outside [0, 1]",
            })

    # MTD Sales $ should be >= WTD Sales $ (MTD accumulates WTD)
    if "Month to Date Sales $" in df.columns and "Week to Date Sales $" in df.columns:
        mtd_lt_wtd = df[df["Month to Date Sales $"] < df["Week to Date Sales $"]]
        if not mtd_lt_wtd.empty:
            issues.append({
                "type": "MTD_LESS_THAN_WTD",
                "count": int(len(mtd_lt_wtd)),
                "skus": mtd_lt_wtd["SKU Number"].tolist()[:10],
                "detail": f"{len(mtd_lt_wtd)} row(s) where MTD Sales $ < WTD Sales $ (MTD should accumulate WTD)",
            })

    # YTD Sales $ should be >= MTD Sales $
    if "Year to Date Sales $" in df.columns and "Month to Date Sales $" in df.columns:
        ytd_lt_mtd = df[df["Year to Date Sales $"] < df["Month to Date Sales $"]]
        if not ytd_lt_mtd.empty:
            issues.append({
                "type": "YTD_LESS_THAN_MTD",
                "count": int(len(ytd_lt_mtd)),
                "skus": ytd_lt_mtd["SKU Number"].tolist()[:10],
                "detail": f"{len(ytd_lt_mtd)} row(s) where YTD Sales $ < MTD Sales $ (YTD should be >= MTD)",
            })

    # Stock on Hand should not be negative
    for col in ["Week to Date Stock on Hand", "Month to Date Stock on Hand", "Year to Date Stock on Hand"]:
        if col in df.columns:
            neg_stock = df[df[col] < 0]
            if not neg_stock.empty:
                issues.append({
                    "type": "NEGATIVE_STOCK",
                    "column": col,
                    "count": int(len(neg_stock)),
                    "skus": neg_stock["SKU Number"].tolist()[:10],
                    "detail": f"{len(neg_stock)} row(s) with negative stock in '{col}'",
                })

    return {
        "tool": "check_business_rules",
        "status": "pass" if not issues else "fail",
        "issues": issues,
        "summary": f"Business rules check complete: {len(issues)} issue(s) found.",
    }




# ─── Visualisation engine ────────────────────────────────────────────────────

import re as _re

# ── Intent detection ──────────────────────────────────────────────────────────

def _is_viz_request(instruction: str) -> bool:
    keywords = [
        "chart", "graph", "plot", "visual", "show me", "display",
        "compare", "breakdown", "performance", "trend", "top 10", "top 5",
        "create", "draw", "generate", "make a", "build a", "ranked",
        "waterfall", "variance", "dual", "stacked", "grouped", "horizontal", "pie",
        "selling price", "sell through", "margin", "stock on hand",
        "days of supply", "contribution", "above", "below average",
    ]
    low = instruction.lower()
    return any(k in low for k in keywords)


def _detect_chart_kind(low: str) -> str:
    if "waterfall" in low or "contribution" in low:
        return "waterfall"
    if "variance" in low or "above" in low or "below average" in low:
        return "variance"
    if ("dual axis" in low or "dual-axis" in low or "qty vs" in low
            or "quantity vs" in low or "sales quantity vs" in low
            or "volume vs" in low or ("dual" in low and "individual" not in low)):
        return "dual_axis"
    if "pie" in low or "donut" in low:
        return "pie"
    if "stacked" in low:
        return "stacked_bar"
    if "horizontal" in low or "ranked" in low:
        return "horizontal_bar"
    if "top 10" in low or "top 5" in low or "top ten" in low:
        return "horizontal_bar"
    return "grouped_bar"


def _detect_dimension(low: str) -> str:
    if "category" in low or "categor" in low:
        return "Category"
    if "sku" in low or "individual" in low or "per product" in low:
        return "SKU"
    if "product" in low and ("top" in low or "individual" in low or "by product" in low):
        return "Product"
    return "Brand"          # default


def _detect_period(low: str) -> str:
    if "wtd" in low or "week to date" in low or "weekly" in low or "this week" in low:
        return "WTD"
    if "mtd" in low or "month to date" in low or "monthly" in low or "this month" in low:
        return "MTD"
    return "YTD"            # default


def _detect_periods_multi(low: str) -> list[str]:
    """Return which periods to include for grouped/stacked charts."""
    periods = []
    if "wtd" in low or "week" in low:
        periods.append("WTD")
    if "mtd" in low or "month" in low:
        periods.append("MTD")
    if "ytd" in low or "year" in low or "annual" in low:
        periods.append("YTD")
    return periods or ["WTD", "MTD", "YTD"]   # all three if unspecified


def _detect_metric(low: str) -> str:
    if "sell through" in low or "st%" in low or "sell-through" in low:
        return "sell_through"
    if "margin" in low:
        return "margin"
    if ("stock on hand" in low or "inventory" in low or "stock" in low
            and "sell" not in low and "sales" not in low):
        return "stock"
    if ("average selling price" in low or "avg selling" in low
            or "asp" in low or "selling price" in low
            or ("average selling" in low and "price" not in low)):
        return "avg_selling_price"
    if "days of supply" in low or "dos" in low or "cover" in low:
        return "days_of_supply"
    if "quantity" in low and "vs" in low:
        return "qty_vs_sales"           # dual-axis
    if "quantity" in low or "units" in low or " qty" in low:
        return "qty"
    return "sales_dollars"


def _detect_top_n(low: str) -> int | None:
    m = _re.search(r'top\s+(\d+)', low)
    if m:
        return int(m.group(1))
    return None


def _detect_aggregation(low: str) -> str:
    if "average" in low or "avg" in low or " mean" in low:
        return "mean"
    if "maximum" in low or " max " in low or "highest" in low:
        return "max"
    if "minimum" in low or " min " in low or "lowest" in low:
        return "min"
    return "sum"


# ── Data builders ─────────────────────────────────────────────────────────────

_PERIOD_COLS = {
    "WTD": ("Week to Date Sales $", "Week to Date Sales Quantity", "Week to Date Stock on Hand"),
    "MTD": ("Month to Date Sales $", "Month to Date Sales Quantity", "Month to Date Stock on Hand"),
    "YTD": ("Year to Date Sales $", "Year to Date Sales Quantity", "Year to Date Stock on Hand"),
}



def _enrich(df: pd.DataFrame) -> pd.DataFrame:
    """Add computed columns if missing."""
    df = df.copy()
    if "Margin %" not in df.columns:
        denom = df["Retail Price"].replace(0, np.nan)
        df["Margin %"] = (df["Retail Price"] - df["Unit Cost"]) / denom
    if "Sell Through %" not in df.columns:
        df["Sell Through %"] = df.get("Sell Through %", np.nan)
    return df


def _group_sales(df: pd.DataFrame, dim_col: str, periods: list[str],
                 agg: str = "sum") -> pd.DataFrame:
    """Aggregate sales $ (and qty) for given periods."""
    agg_dict = {}
    for p in periods:
        scol, qcol, stkcol = _PERIOD_COLS[p]
        agg_dict[f"{p}_Sales"] = (scol, agg)
        agg_dict[f"{p}_Qty"]   = (qcol, agg)
    return df.groupby(dim_col).agg(**agg_dict).reset_index()


def _build_from_spec(df: pd.DataFrame, spec: dict) -> dict:
    """Build visualisation data from an LLM-generated spec dict."""
    chart_kind = spec.get("chart_kind", "grouped_bar")
    dim_col    = spec.get("dimension", "Brand Name")
    periods    = spec.get("periods", ["YTD"])
    metric     = spec.get("metric", "sales_dollars")
    agg        = spec.get("aggregation", "sum")
    top_n      = spec.get("top_n")
    title      = spec.get("title", "Sales Chart")

    # Ensure periods is a list
    if isinstance(periods, str):
        periods = [periods]

    period     = periods[0] if periods else "YTD"
    agg_label  = {"sum": "Total", "mean": "Avg", "max": "Max", "min": "Min"}.get(agg, "")
    scol, qcol, stkcol = _PERIOD_COLS.get(period, _PERIOD_COLS["YTD"])

    df = _enrich(df)

    # ── Sell Through % ──────────────────────────────────────────────────────
    if metric == "sell_through":
        grp = df.groupby(dim_col)["Sell Through %"].mean().reset_index()
        grp.columns = [dim_col, "Sell Through %"]
        grp = grp.sort_values("Sell Through %", ascending=False)
        return {"is_visualisation": True, "tool": "run_custom_check",
                "chart_kind": chart_kind if chart_kind != "grouped_bar" else "horizontal_bar",
                "title": title, "records": grp.to_dict(orient="records"),
                "dim_col": dim_col, "y_col": "Sell Through %", "y_format": "%", "metric": metric}

    # ── Margin % ────────────────────────────────────────────────────────────
    if metric == "margin":
        grp = df.groupby(dim_col)["Margin %"].mean().reset_index()
        grp.columns = [dim_col, "Margin %"]
        grp = grp.sort_values("Margin %", ascending=False)
        return {"is_visualisation": True, "tool": "run_custom_check",
                "chart_kind": chart_kind if chart_kind != "grouped_bar" else "horizontal_bar",
                "title": title, "records": grp.to_dict(orient="records"),
                "dim_col": dim_col, "y_col": "Margin %", "y_format": "%", "metric": metric}

    # ── Stock on Hand ────────────────────────────────────────────────────────
    if metric == "stock":
        grp = df.groupby(dim_col)[stkcol].sum().reset_index()
        grp.columns = [dim_col, "Stock on Hand"]
        grp = grp.sort_values("Stock on Hand", ascending=False)
        return {"is_visualisation": True, "tool": "run_custom_check",
                "chart_kind": chart_kind if chart_kind != "grouped_bar" else "bar",
                "title": title, "records": grp.to_dict(orient="records"),
                "dim_col": dim_col, "y_col": "Stock on Hand", "y_format": "#", "metric": metric}

    # ── Avg Selling Price ────────────────────────────────────────────────────
    if metric == "avg_selling_price":
        grp = df.groupby(dim_col).agg(Sales=(scol, "sum"), Qty=(qcol, "sum")).reset_index()
        grp["Avg Selling Price"] = np.where(grp["Qty"] > 0, grp["Sales"] / grp["Qty"], 0)
        grp = grp[[dim_col, "Avg Selling Price"]].sort_values("Avg Selling Price", ascending=False)
        return {"is_visualisation": True, "tool": "run_custom_check",
                "chart_kind": chart_kind if chart_kind != "grouped_bar" else "bar",
                "title": title, "records": grp.to_dict(orient="records"),
                "dim_col": dim_col, "y_col": "Avg Selling Price", "y_format": "$", "metric": metric}

    # ── Days of Supply ───────────────────────────────────────────────────────
    if metric == "days_of_supply":
        yt_qcol, yt_stkcol = _PERIOD_COLS["YTD"][1], _PERIOD_COLS["YTD"][2]
        grp = df.groupby(dim_col).agg(Qty=(yt_qcol, "sum"), Stock=(yt_stkcol, "sum")).reset_index()
        grp["Days of Supply"] = np.where(grp["Qty"] > 0, grp["Stock"] / (grp["Qty"] / 365), 0)
        grp = grp[[dim_col, "Days of Supply"]].sort_values("Days of Supply", ascending=False)
        return {"is_visualisation": True, "tool": "run_custom_check",
                "chart_kind": chart_kind if chart_kind != "grouped_bar" else "bar",
                "title": title, "records": grp.to_dict(orient="records"),
                "dim_col": dim_col, "y_col": "Days of Supply", "y_format": "days", "metric": metric}

    # ── Waterfall ────────────────────────────────────────────────────────────
    if chart_kind == "waterfall":
        grp  = df.groupby(dim_col)[scol].sum().sort_values(ascending=False)
        total = float(grp.sum())
        records = [{"label": k, "value": float(v), "pct": float(v / total * 100)} for k, v in grp.items()]
        return {"is_visualisation": True, "tool": "run_custom_check",
                "chart_kind": "waterfall", "title": title, "records": records,
                "total": total, "y_format": "$", "metric": metric}

    # ── Variance ─────────────────────────────────────────────────────────────
    if chart_kind == "variance":
        grp = df.groupby(dim_col)[scol].sum().reset_index()
        grp.columns = [dim_col, "Sales"]
        avg = float(grp["Sales"].mean())
        grp["Variance"] = grp["Sales"] - avg
        grp = grp.sort_values("Variance", ascending=True)
        return {"is_visualisation": True, "tool": "run_custom_check",
                "chart_kind": "variance", "title": title,
                "records": grp.to_dict(orient="records"),
                "dim_col": dim_col, "average": avg, "y_format": "$", "metric": metric}

    # ── Dual Axis ─────────────────────────────────────────────────────────────
    if chart_kind == "dual_axis":
        grp = df.groupby(dim_col).agg(Sales=(scol, "sum"), Qty=(qcol, "sum")).reset_index()
        grp = grp.sort_values("Sales", ascending=False)
        return {"is_visualisation": True, "tool": "run_custom_check",
                "chart_kind": "dual_axis", "title": title,
                "records": grp.to_dict(orient="records"),
                "dim_col": dim_col, "period": period, "metric": metric}

    # ── Top N Products ────────────────────────────────────────────────────────
    if top_n or dim_col == "Product Name":
        n = top_n or 10
        grp = df.groupby("Product Name").agg(Sales=(scol, agg), Qty=(qcol, agg)).reset_index()
        grp = grp.nlargest(n, "Sales")
        grp["Short Name"] = grp["Product Name"].str[:35]
        return {"is_visualisation": True, "tool": "run_custom_check",
                "chart_kind": "horizontal_bar", "title": title,
                "records": grp[["Short Name", "Sales", "Qty"]].to_dict(orient="records"),
                "dim_col": "Short Name", "y_col": "Sales", "y_format": "$", "metric": metric}

    # ── Pie ───────────────────────────────────────────────────────────────────
    if chart_kind == "pie":
        grp = df.groupby(dim_col).agg(**{f"{p}_Sales": (scol, agg) for p in [period]}).reset_index()
        y_col = f"{period}_Sales"
        grp = grp.sort_values(y_col, ascending=False)
        return {"is_visualisation": True, "tool": "run_custom_check",
                "chart_kind": "pie", "title": title,
                "records": grp.to_dict(orient="records"),
                "dim_col": dim_col, "y_col": y_col, "y_format": "$", "metric": metric}

    # ── Horizontal Bar (ranked) ───────────────────────────────────────────────
    if chart_kind == "horizontal_bar":
        grp = _group_sales(df, dim_col, [period], agg=agg)
        y_col = f"{period}_Sales"
        grp = grp.sort_values(y_col, ascending=True)
        return {"is_visualisation": True, "tool": "run_custom_check",
                "chart_kind": "horizontal_bar", "title": title,
                "records": grp.to_dict(orient="records"),
                "dim_col": dim_col, "y_col": y_col, "y_format": "$", "metric": metric}

    # ── Grouped / Stacked Bar (multi-period) ──────────────────────────────────
    grp = _group_sales(df, dim_col, periods, agg=agg)
    return {"is_visualisation": True, "tool": "run_custom_check",
            "chart_kind": chart_kind, "title": title,
            "records": grp.to_dict(orient="records"),
            "dim_col": dim_col, "periods": periods, "y_format": "$", "metric": metric}



def build_visualisation(df: pd.DataFrame, instruction: str, spec: dict | None = None) -> dict:
    """
    Build a visualisation dict. If `spec` is provided (from LLM), use it directly.
    Otherwise fall back to rule-based pattern matching.
    """
    if spec:
        return _build_from_spec(df, spec)
    """
    Parse instruction and build a viz spec dict with chart_data ready to render.
    """

