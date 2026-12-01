"""
app.py — Sales Data QA Agent
Streamlit frontend for the Gemini-powered sales data quality analysis workflow.

Run with:
    streamlit run app.py
"""

import streamlit as st
import pandas as pd
import io
import json
from datetime import datetime

# ─── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Sales Data Processing and Visualiser",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── Custom CSS ───────────────────────────────────────────────────────────────
st.markdown("""
<style>
    .main-header {
        background: linear-gradient(135deg, #1F3864 0%, #2E4FA3 100%);
        color: white;
        padding: 1.5rem 2rem;
        border-radius: 10px;
        margin-bottom: 1.5rem;
    }
    .main-header h1 { margin: 0; font-size: 1.8rem; }
    .main-header p  { margin: 0.3rem 0 0; opacity: 0.85; font-size: 0.95rem; }

    .metric-card {
        background: white;
        border: 1px solid #e0e0e0;
        border-radius: 8px;
        padding: 1rem;
        text-align: center;
        box-shadow: 0 1px 4px rgba(0,0,0,.06);
    }
    .metric-card .value { font-size: 2rem; font-weight: 700; }
    .metric-card .label { font-size: 0.85rem; color: #666; margin-top: 4px; }

    .status-pass { color: #2e7d32; }
    .status-fail { color: #c62828; }
    .status-warn { color: #f57c00; }

    .tool-badge {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 12px;
        font-size: 0.78rem;
        font-weight: 600;
        color: white;
        margin-bottom: 4px;
    }
    .badge-validate   { background: #4472C4; }
    .badge-anomalies  { background: #C00000; }
    .badge-business   { background: #7030A0; }
    .badge-cross      { background: #375623; }
    .badge-custom     { background: #C55A11; }

    .issue-row {
        background: #fff8f8;
        border-left: 4px solid #e53935;
        padding: 0.6rem 0.8rem;
        margin: 0.4rem 0;
        border-radius: 4px;
        font-size: 0.88rem;
    }
    .pass-row {
        background: #f1f8e9;
        border-left: 4px solid #43a047;
        padding: 0.6rem 0.8rem;
        margin: 0.4rem 0;
        border-radius: 4px;
        font-size: 0.88rem;
    }
    .custom-section {
        background: #fff3e0;
        border: 2px solid #ff9800;
        border-radius: 8px;
        padding: 1rem;
        margin-top: 1rem;
    }
    div[data-testid="stExpander"] { border: 1px solid #e0e0e0; border-radius: 8px; }
    .stButton > button { border-radius: 8px; font-weight: 600; }
    .stTextInput > div > input { border-radius: 6px; }
    div.stButton > button[kind="primary"],
    div.stButton > button[kind="primary"]:focus {
        background-color: #FF9900 !important;
        border-color: #FF9900 !important;
        color: white !important;
    }
    div.stButton > button[kind="primary"]:hover {
        background-color: #e68a00 !important;
        border-color: #e68a00 !important;
        color: white !important;
    }
    div.stDownloadButton > button {
        background-color: #FF9900 !important;
        border-color: #FF9900 !important;
        color: white !important;
        border-radius: 8px;
        font-weight: 600;
    }
    div.stDownloadButton > button:hover {
        background-color: #e68a00 !important;
        border-color: #e68a00 !important;
        color: white !important;
    }
</style>
""", unsafe_allow_html=True)


# ─── Header ───────────────────────────────────────────────────────────────────
st.markdown("""
<div class="main-header">
    <h1>Sales Data Processing and Visualiser</h1>
    <p>AI-powered sales data processing, quality checks and visualisation</p>
</div>
""", unsafe_allow_html=True)


# ─── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("📁 Data Upload")
    uploaded_file = st.file_uploader(
        "Upload Sales Data (.xlsx)",
        type=["xlsx"],
        help="Upload the Weekly Sales Data workbook. Must contain the 'Store Sales Report' sheet.",
    )

    use_sample = st.checkbox(
        "Use sample data (Weekly Sales Data.xlsx)",
        value=uploaded_file is None,
        disabled=uploaded_file is not None,
    )

    st.markdown("---")
    st.header("📊 Visualisations")
    custom_instruction = st.text_area(
        "Natural-language instruction",
        placeholder='e.g. "Create pie chart showing ytd sales per brand"',
        height=100,
        help="Leave blank if you only want the Excel output.",
    )

    st.markdown("---")


# ─── Load data ────────────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False)
def load_data(file_bytes: bytes | None, use_sample: bool) -> pd.DataFrame | None:
    try:
        if file_bytes is not None:
            return pd.read_excel(io.BytesIO(file_bytes), sheet_name=0)
        elif use_sample:
            # Try to load bundled sample
            import os
            sample_path = os.path.join(os.path.dirname(__file__), "sample_data", "Weekly_Sales_Data.xlsx")
            if os.path.exists(sample_path):
                return pd.read_excel(sample_path, sheet_name=0)
    except Exception as e:
        st.error(f"Failed to load data: {e}")
    return None


file_bytes = uploaded_file.read() if uploaded_file else None
df = load_data(file_bytes, use_sample)

if df is None and not uploaded_file and not use_sample:
    st.info("Upload a sales data file or check **Use sample data** in the sidebar to begin.")
    st.stop()

if df is None:
    st.error("Could not load data. Please upload a valid .xlsx file.")
    st.stop()


# ─── Data Preview ─────────────────────────────────────────────────────────────
with st.expander("📊 Data Preview", expanded=False):
    st.caption(f"{len(df):,} rows · {len(df.columns)} columns")
    st.dataframe(df.head(20), use_container_width=True)



# ─── Visualisation renderer ───────────────────────────────────────────────────

def _render_visualisation(cf: dict):
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    chart_kind = cf.get("chart_kind", "grouped_bar")
    title      = cf.get("title", "Chart")
    records    = cf.get("records", cf.get("chart_data", []))
    dim_col    = cf.get("dim_col", "Brand Name")
    y_col      = cf.get("y_col")
    y_format   = cf.get("y_format", "$")
    periods    = cf.get("periods", ["WTD", "MTD", "YTD"])
    metric     = cf.get("metric", "sales_dollars")
    viz_type   = cf.get("viz_type", chart_kind)

    PALETTE = [
        "#2E4FA3", "#C00000", "#7030A0", "#375623", "#C55A11",
        "#1F3864", "#4472C4", "#ED7D31", "#A9D18E", "#FF6666",
        "#5A9BD5", "#70AD47",
    ]
    PERIOD_COLOURS = {"WTD": "#2E4FA3", "MTD": "#7030A0", "YTD": "#C00000"}

    if not records:
        st.warning("No data available for this visualisation.")
        return

    df_c = pd.DataFrame(records)

    def fmt_val(v, f):
        if f == "$":    return f"${v:,.0f}"
        if f == "%":    return f"{v:.1%}"
        if f == "days": return f"{v:.1f}d"
        return f"{v:,.0f}"

    def y_axis_fmt(f):
        if f == "$":    return "$,.0f"
        if f == "%":    return ".1%"
        return ",.0f"

    base_layout = dict(
        title=dict(text=title, font=dict(size=15, color="#1F3864")),
        paper_bgcolor="white", plot_bgcolor="white",
        margin=dict(t=70, b=50, l=60, r=30), height=460,
        legend=dict(font=dict(color="black")),
        xaxis=dict(tickfont=dict(color="black"), title_font=dict(color="black")),
        yaxis=dict(tickfont=dict(color="black"), title_font=dict(color="black")),
    )

    # ── WATERFALL ──────────────────────────────────────────────────────────
    if chart_kind == "waterfall":
        total  = cf.get("total", sum(r["value"] for r in records))
        labels = [r["label"] for r in records] + ["Total"]
        values = [r["value"] for r in records]
        measure = ["relative"] * len(values) + ["total"]
        values_wf = values + [total]
        fig = go.Figure(go.Waterfall(
            orientation="v",
            measure=measure,
            x=labels,
            y=values_wf,
            text=[f"${v:,.0f}" for v in values_wf],
            textposition="outside",
            textfont=dict(color="black"),
            connector=dict(line=dict(color="#AAAAAA", width=1)),
            increasing=dict(marker_color=PALETTE[0]),
            totals=dict(marker_color="#1F3864"),
        ))
        fig.update_layout(**base_layout, yaxis_tickformat="$,.0f")
        fig.update_xaxes(showgrid=False, tickfont=dict(color="black"), title_font=dict(color="black"))
        fig.update_yaxes(showgrid=True, gridcolor="#E0E0E0", tickfont=dict(color="black"), title_font=dict(color="black"))
        st.plotly_chart(fig, use_container_width=True)
        tbl = pd.DataFrame(records).rename(columns={"label": dim_col, "value": "YTD Sales ($)", "pct": "Share (%)"})
        tbl["YTD Sales ($)"] = tbl["YTD Sales ($)"].apply(lambda v: f"${v:,.2f}")
        tbl["Share (%)"] = tbl["Share (%)"].apply(lambda v: f"{v:.1f}%")
        st.dataframe(tbl, use_container_width=True, hide_index=True)
        return

    # ── VARIANCE ──────────────────────────────────────────────────────────
    if chart_kind == "variance":
        avg    = cf.get("average", 0)
        grp_col = cf.get("dim_col", dim_col)
        labels = [r[grp_col] for r in records]
        values = [r["Variance"] for r in records]
        colours = [PALETTE[0] if v >= 0 else PALETTE[1] for v in values]
        fig = go.Figure(go.Bar(
            x=labels, y=values,
            marker_color=colours,
            text=[fmt_val(v, "$") for v in values],
            textposition="outside",
            textfont=dict(color="black"),
        ))
        fig.add_hline(y=0, line_color="#333333", line_width=1.5)
        fig.update_layout(**base_layout,
            yaxis_tickformat="$,.0f",
            xaxis_title=grp_col, yaxis_title="Variance from Average ($)",
        )
        fig.update_xaxes(showgrid=False, tickfont=dict(color="black"), title_font=dict(color="black"))
        fig.update_yaxes(showgrid=True, gridcolor="#E0E0E0", tickfont=dict(color="black"), title_font=dict(color="black"))
        st.plotly_chart(fig, use_container_width=True)
        st.caption(f"Average YTD Sales: ${avg:,.2f}")
        return

    # ── DUAL AXIS ─────────────────────────────────────────────────────────
    if chart_kind == "dual_axis":
        period  = cf.get("period", "YTD")
        labels  = [r[dim_col] for r in records]
        sales   = [r.get("Sales", 0) for r in records]
        qty     = [r.get("Qty", 0) for r in records]
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        fig.add_trace(go.Bar(
            name="Sales $", x=labels, y=sales,
            marker_color=PALETTE[0],
            text=[f"${v:,.0f}" for v in sales], textposition="outside", textfont=dict(color="black"),
        ), secondary_y=False)
        fig.add_trace(go.Scatter(
            name="Sales Qty", x=labels, y=qty,
            mode="lines+markers",
            line=dict(color=PALETTE[1], width=2.5),
            marker=dict(size=7),
        ), secondary_y=True)
        fig.update_layout(**base_layout,)
        fig.update_yaxes(title_text="Sales ($)", tickformat="$,.0f", tickfont=dict(color="black"), title_font=dict(color="black"), secondary_y=False, showgrid=True, gridcolor="#E0E0E0")
        fig.update_yaxes(title_text="Sales Qty", tickformat=",.0f", tickfont=dict(color="black"), title_font=dict(color="black"), secondary_y=True, showgrid=False)
        fig.update_xaxes(showgrid=False)
        st.plotly_chart(fig, use_container_width=True)
        return

    # ── PIE ───────────────────────────────────────────────────────────────
    if chart_kind == "pie":
        labels = [r[dim_col] for r in records]
        values = [r.get(y_col, 0) for r in records]
        fig = go.Figure(go.Pie(
            labels=labels, values=values,
            textinfo="label+percent",
            textfont=dict(color="black"),
            hovertemplate="%{label}<br>" + ("$%{value:,.2f}" if y_format == "$" else "%{value:.2%}") + "<br>%{percent}<extra></extra>",
            marker=dict(colors=PALETTE), hole=0.3,
        ))
        fig.update_layout(**base_layout)
        fig.update_xaxes(showgrid=False, tickfont=dict(color="black"), title_font=dict(color="black"))
        fig.update_yaxes(showgrid=True, gridcolor="#E0E0E0", tickfont=dict(color="black"), title_font=dict(color="black"))
        st.plotly_chart(fig, use_container_width=True)
        total = sum(values)
        tbl = pd.DataFrame({dim_col: labels, "Value": [fmt_val(v, y_format) for v in values],
                             "Share": [f"{v/total:.1%}" if total > 0 else "–" for v in values]})
        st.dataframe(tbl, use_container_width=True, hide_index=True)
        return

    # ── HORIZONTAL BAR ────────────────────────────────────────────────────
    if chart_kind == "horizontal_bar":
        labels = [r.get(dim_col, "") for r in records]
        values = [r.get(y_col, 0) for r in records]
        colours = [PALETTE[i % len(PALETTE)] for i in range(len(labels))]
        fig = go.Figure(go.Bar(
            x=values, y=labels, orientation="h",
            marker_color=colours,
            text=[fmt_val(v, y_format) for v in values],
            textposition="outside",
            textfont=dict(color="black"),
        ))
        hbar_layout = dict(
        title=dict(text=title, font=dict(size=15, color="#1F3864")),
        paper_bgcolor="white", plot_bgcolor="white",
        margin=dict(t=70, b=40, l=180, r=80),
        height=max(380, 30 * len(labels) + 100),
        xaxis_tickformat=y_axis_fmt(y_format),
        xaxis_title=y_col or "Value",
        legend=dict(font=dict(color="black")),
    )
        fig.update_layout(**hbar_layout)
        fig.update_yaxes(showgrid=False)
        fig.update_xaxes(showgrid=True, gridcolor="#E0E0E0")
        fig.update_xaxes(showgrid=False, tickfont=dict(color="black"), title_font=dict(color="black"))
        fig.update_yaxes(showgrid=True, gridcolor="#E0E0E0", tickfont=dict(color="black"), title_font=dict(color="black"))
        st.plotly_chart(fig, use_container_width=True)
        tbl = pd.DataFrame({dim_col: labels, (y_col or "Value"): [fmt_val(v, y_format) for v in values]})
        st.dataframe(tbl, use_container_width=True, hide_index=True)
        return

    # ── SINGLE-SERIES BAR (stock, margin, sell-through, asp, dos) ─────────
    if y_col and chart_kind in ("bar", "horizontal_bar"):
        labels = [r.get(dim_col, "") for r in records]
        values = [r.get(y_col, 0) for r in records]
        fig = go.Figure(go.Bar(
            x=labels, y=values,
            marker_color=PALETTE[:len(labels)],
            text=[fmt_val(v, y_format) for v in values],
            textposition="outside",
            textfont=dict(color="black"),
        ))
        fig.update_layout(**base_layout,
            yaxis_tickformat=y_axis_fmt(y_format),
            xaxis_title=dim_col, yaxis_title=y_col,
        )
        fig.update_xaxes(showgrid=False)
        fig.update_yaxes(showgrid=True, gridcolor="#E0E0E0")
        fig.update_xaxes(showgrid=False, tickfont=dict(color="black"), title_font=dict(color="black"))
        fig.update_yaxes(showgrid=True, gridcolor="#E0E0E0", tickfont=dict(color="black"), title_font=dict(color="black"))

        st.plotly_chart(fig, use_container_width=True)
        tbl = pd.DataFrame({dim_col: labels, y_col: [fmt_val(v, y_format) for v in values]})
        st.dataframe(tbl, use_container_width=True, hide_index=True)
        return

    # ── GROUPED / STACKED BAR — multi-period ─────────────────────────────
    labels = [r.get(dim_col, "") for r in records]
    fig = go.Figure()
    barmode = "stack" if chart_kind == "stacked_bar" else "group"
    for p in periods:
        col = f"{p}_Sales"
        vals = [r.get(col, 0) for r in records]
        fig.add_trace(go.Bar(
            name=f"{p} Sales $",
            x=labels, y=vals,
            marker_color=PERIOD_COLOURS.get(p, PALETTE[0]),
            text=[f"${v:,.0f}" for v in vals],
            textposition="inside" if chart_kind == "stacked_bar" else "outside",
            textfont=dict(size=9, color="black"),
        ))
    fig.update_layout(**base_layout,
        barmode=barmode,
        yaxis_tickformat="$,.0f",
        xaxis_title=dim_col, yaxis_title="Sales ($)",
        
    )
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(showgrid=True, gridcolor="#E0E0E0")
    fig.update_xaxes(showgrid=False, tickfont=dict(color="black"), title_font=dict(color="black"))
    fig.update_yaxes(showgrid=True, gridcolor="#E0E0E0", tickfont=dict(color="black"), title_font=dict(color="black"))
    st.plotly_chart(fig, use_container_width=True)

    # Summary table
    tbl_data = {dim_col: labels}
    for p in periods:
        col = f"{p}_Sales"
        tbl_data[f"{p} Sales $"] = [f"${r.get(col, 0):,.2f}" for r in records]
    st.dataframe(pd.DataFrame(tbl_data), use_container_width=True, hide_index=True)



# ─── Run QA button ────────────────────────────────────────────────────────────
col_btn, col_info = st.columns([2, 5])
with col_btn:
    run_btn = st.button(
        "Generate Report and Visualisation",
        type="primary",

        use_container_width=True,
    )



# ─── Run agent ────────────────────────────────────────────────────────────────
if run_btn:
    from agent import run_agent, interpret_viz_instruction, generate_insights
    from report import generate_report

    log_messages = []
    def update_log(msg: str):
        log_messages.append(msg)

    with st.spinner("Running QA agent…"):
        try:
            instr = custom_instruction.strip() or None
            result = run_agent(
                df=df,
                status_callback=update_log,
            )
            st.session_state["qa_result"] = result
            st.session_state["qa_df"]     = df
            st.session_state["insights"]  = []
            st.session_state["viz_result"] = None

            # If user typed something, use LLM to interpret as viz
            if instr:
                update_log("🔍 Interpreting custom instruction…")
                from tools import build_visualisation
                spec = interpret_viz_instruction(instr, df)
                if spec:
                    viz = build_visualisation(df, instr, spec=spec)
                    st.session_state["viz_result"] = viz
                    update_log("📊 Visualisation ready")
                    # Generate insights from chart data
                    update_log("💡 Generating insights…")
                    insights = generate_insights(
                        viz.get("title", ""),
                        viz.get("records", []),
                        viz.get("dim_col", ""),
                        viz.get("y_format", "$"),
                    )
                    st.session_state["insights"] = insights

        except Exception as e:
            st.error(f"Agent error: {e}")
            st.exception(e)
            st.stop()


# ─── Display results ──────────────────────────────────────────────────────────
if "qa_result" in st.session_state:
    result = st.session_state["qa_result"]
    df_used = st.session_state["qa_df"]
    report  = result.get("report", {})

    st.markdown("---")
    st.subheader("Data Quality Checks")

    # Top KPI row
    overall   = report.get("overall_status", "?")
    total_iss = report.get("total_issues", 0)
    n_tools   = len(result.get("tool_results", {}))
    has_custom = result.get("custom_findings") is not None

    k1, k2, k3, k4 = st.columns(4)
    def kpi(col, value, label, colour_class=""):
        col.markdown(
            f'<div class="metric-card">'
            f'<div class="value {colour_class}">{value}</div>'
            f'<div class="label">{label}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    status_cls = "status-pass" if overall == "PASS" else ("status-warn" if overall == "WARN" else "status-fail")
    kpi(k1, overall, "Overall Status", status_cls)
    kpi(k2, total_iss, "Total Issues Found", "status-fail" if total_iss > 0 else "status-pass")
    kpi(k3, n_tools, "Tools Executed")
    kpi(k4, "✓" if has_custom else "—", "Custom Check Run")

    st.markdown("<br>", unsafe_allow_html=True)

    # Executive summary
    if report.get("qa_summary"):
        st.info(f"**Executive Summary:** {report['qa_summary']}")

    # ── Tool-by-tool results ─────────────────────────────────────────────────
    TOOL_META = {
        "validate_schema":      ("badge-validate",  "Schema Validation"),
        "detect_anomalies":     ("badge-anomalies", "Anomaly Detection"),
        "check_business_rules": ("badge-business",  "Business Rules"),
    }

    st.subheader("Check Results")
    for tool_name, tool_result in result.get("tool_results", {}).items():
        badge_cls, label = TOOL_META.get(tool_name, ("🔹", "badge-validate", tool_name))
        issues = tool_result.get("issues", [])
        status = "PASS" if not issues else f"{len(issues)} issue(s)"

        with st.expander(f"{label} — {status}", expanded=bool(issues)):
            st.caption(tool_result.get("summary", ""))
            if issues:
                for iss in issues:
                    skus_str = ""
                    if iss.get("skus"):
                        skus_str = f"  ·  SKUs: `{', '.join(str(s) for s in iss['skus'][:5])}`"
                
    

    # ── Visualisation + Insights (LLM-powered) ───────────────────────────────
    viz      = st.session_state.get("viz_result")
    insights = st.session_state.get("insights", [])

    if viz:
        st.markdown("---")
        st.subheader("Visualisation")
        _render_visualisation(viz)

        st.subheader("Insights")
        if insights:
            for insight in insights:
                st.markdown(f"- {insight}")
        else:
            st.caption("No insights generated.")



    # ── Download ─────────────────────────────────────────────────────────────
    st.markdown("---")
    st.subheader("Download Weekly Sales Analysis Report")

    from report import generate_report
    xlsx_bytes = generate_report(df_used, result)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    st.download_button(
        label="Download Report (.xlsx)",
        data=xlsx_bytes,
        file_name=f"Weekly_Sales_Analysis_Report_{timestamp}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=False,
    )


