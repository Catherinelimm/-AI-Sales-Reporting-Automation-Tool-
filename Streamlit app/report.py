"""
report.py — Generate the Weekly Sales Analysis output workbook.

Sheets produced (matching the reference format):
  1. Data           — raw input data with added ST% columns
  2. Sales by Brand — WTD/MTD/YTD metrics aggregated by brand + Grand Total
  3. Sales by Store — same metrics per store with brand sub-rows + Grand Total
  4. QA Issues      — any issues flagged by the QA agent (custom check findings)
"""

import io
import pandas as pd
import numpy as np
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# ─── Styles ───────────────────────────────────────────────────────────────────
DARK_BLUE   = PatternFill("solid", fgColor="1F3864")
MID_BLUE    = PatternFill("solid", fgColor="2E4FA3")
LIGHT_BLUE  = PatternFill("solid", fgColor="D9E8FF")
GRAND_FILL  = PatternFill("solid", fgColor="C9C9C9")
ALT_FILL    = PatternFill("solid", fgColor="F2F2F2")
ORANGE_FILL = PatternFill("solid", fgColor="FF9900")
GREEN_FILL  = PatternFill("solid", fgColor="6AAB6A")
RED_FILL    = PatternFill("solid", fgColor="FF4444")

WHITE_BOLD  = Font(bold=True, color="FFFFFF", name="Arial", size=10)
DARK_BOLD   = Font(bold=True, color="1F3864", name="Arial", size=10)
BODY        = Font(name="Arial", size=9)
BODY_BOLD   = Font(bold=True, name="Arial", size=9)

CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT   = Alignment(horizontal="left",   vertical="center")
RIGHT  = Alignment(horizontal="right",  vertical="center")

THIN = Border(
    left=Side(style="thin"), right=Side(style="thin"),
    top=Side(style="thin"),  bottom=Side(style="thin"),
)

PCT_FMT  = "0.00%"
NUM_FMT  = "#,##0"
DLR_FMT  = "#,##0.00"


def _cell(ws, row, col, value=None, fill=None, font=None, align=None,
          number_format=None, border=True):
    c = ws.cell(row=row, column=col, value=value)
    if fill:   c.fill   = fill
    if font:   c.font   = font or BODY
    c.font = font or BODY
    if align:  c.alignment = align
    if number_format: c.number_format = number_format
    if border: c.border = THIN
    return c


# ─── Summary columns ──────────────────────────────────────────────────────────
SUMMARY_COLS = [
    ("Brand",              None,    LEFT),
    ("WTD Sales Qty",      NUM_FMT, RIGHT),
    ("WTD Total Sales $",  DLR_FMT, RIGHT),
    ("WTD Stock on Hand",  NUM_FMT, RIGHT),
    ("WTD ST%",            PCT_FMT, RIGHT),
    ("MTD Sales Qty",      NUM_FMT, RIGHT),
    ("MTD Total Sales $",  DLR_FMT, RIGHT),
    ("MTD Stock on Hand",  NUM_FMT, RIGHT),
    ("MTD ST%",            PCT_FMT, RIGHT),
    ("YTD Sales Qty",      NUM_FMT, RIGHT),
    ("YTD Total Sales $",  DLR_FMT, RIGHT),
    ("YTD Stock on Hand",  NUM_FMT, RIGHT),
    ("YTD ST%",            PCT_FMT, RIGHT),
]


def _compute_st(sales_qty, stock_on_hand):
    """Sell Through % = Sales Qty / (Stock on Hand)"""
    return np.where(stock_on_hand > 0, sales_qty / stock_on_hand, 0.0)



def _build_summary_row(group_df):
    """Aggregate a group into one summary row dict."""
    wtd_qty   = group_df["Week to Date Sales Quantity"].sum()
    wtd_dol   = group_df["Week to Date Sales $"].sum()
    wtd_stock = group_df["Week to Date Stock on Hand"].sum()
    mtd_qty   = group_df["Month to Date Sales Quantity"].sum()
    mtd_dol   = group_df["Month to Date Sales $"].sum()
    mtd_stock = group_df["Month to Date Stock on Hand"].sum()
    ytd_qty   = group_df["Year to Date Sales Quantity"].sum()
    ytd_dol   = group_df["Year to Date Sales $"].sum()
    ytd_stock = group_df["Year to Date Stock on Hand"].sum()
    return {
        "WTD Sales Qty":     wtd_qty,
        "WTD Total Sales $":       wtd_dol,
        "WTD Stock on Hand": wtd_stock,
        "WTD ST%":           float(_compute_st(float(wtd_qty), float(wtd_stock))),
        "MTD Sales Qty":     mtd_qty,
        "MTD Total Sales $":       mtd_dol,
        "MTD Stock on Hand": mtd_stock,
        "MTD ST%":           float(_compute_st(float(mtd_qty), float(mtd_stock))),
        "YTD Sales Qty":     ytd_qty,
        "YTD Total Sales $":       ytd_dol,
        "YTD Stock on Hand": ytd_stock,
        "YTD ST%":           float(_compute_st(float(ytd_qty), float(ytd_stock))),
    }


def _write_summary_header(ws, row):
    ws.row_dimensions[row].height = 30
    for col_idx, (label, _, align) in enumerate(SUMMARY_COLS, 1):
        _cell(ws, row, col_idx, label, fill=DARK_BLUE, font=WHITE_BOLD,
              align=CENTER)


def _write_summary_data_row(ws, row, label, data, fill=None, label_font=None):
    ws.row_dimensions[row].height = 16
    font = label_font or BODY
    _cell(ws, row, 1, label, fill=fill, font=font, align=LEFT)
    for col_idx, (key, fmt, align) in enumerate(SUMMARY_COLS[1:], 2):
        val = data.get(key, 0)
        _cell(ws, row, col_idx, val, fill=fill, font=font,
              align=align, number_format=fmt)


# ─── Sheet: Data ──────────────────────────────────────────────────────────────

def _write_data_sheet(wb, df):
    ws = wb.create_sheet("Data")
    ws.freeze_panes = "A2"
    ws.sheet_view.showGridLines = False

    # Add calculated ST% columns if not present
    df = df.copy()
    df.insert(0, "Concatenate", df["Store Number"].astype(str) + df["Brand Name"].astype(str))
    if "Week to Date ST%" not in df.columns:
        df["Week to Date ST%"] = _compute_st(
            df["Week to Date Sales Quantity"], df["Week to Date Stock on Hand"])
    if "Month to Date ST%" not in df.columns:
        df["Month to Date ST%"] = _compute_st(
            df["Month to Date Sales Quantity"], df["Month to Date Stock on Hand"])
    if "Year to Date ST%" not in df.columns:
        df["Year to Date ST%"] = _compute_st(
            df["Year to Date Sales Quantity"], df["Year to Date Stock on Hand"])


    headers = list(df.columns)
    for col_idx, h in enumerate(headers, 1):
        _cell(ws, 1, col_idx, h, fill=DARK_BLUE, font=WHITE_BOLD, align=CENTER)

    for r_idx, row_data in enumerate(df.values, 2):
        fill = ALT_FILL if r_idx % 2 == 0 else None
        for col_idx, val in enumerate(row_data, 1):
            col_name = headers[col_idx - 1]
            if "ST%" in col_name:
                fmt = PCT_FMT
            elif "$" in col_name or col_name in ("Unit Cost", "Retail Price"):
                fmt = DLR_FMT
            elif any(k in col_name for k in ["Quantity", "Stock", "Number"]):
                fmt = NUM_FMT
            else:
                fmt = None
            c = _cell(ws, r_idx, col_idx, val, fill=fill, font=BODY,
                      align=LEFT if col_idx <= 5 else RIGHT,
                      number_format=fmt)

    # Column widths
    for col_cells in ws.columns:
        col_letter = get_column_letter(col_cells[0].column)
        max_len = max((len(str(c.value)) for c in col_cells if c.value), default=8)
        ws.column_dimensions[col_letter].width = min(max_len + 2, 40)


# ─── Sheet: Sales by Brand ────────────────────────────────────────────────────

def _write_sales_by_brand(wb, df):
    ws = wb.create_sheet("Sales by Brand")
    ws.sheet_view.showGridLines = False

    _write_summary_header(ws, 1)
    row = 2
    brands = sorted(df["Brand Name"].dropna().unique())

    for i, brand in enumerate(brands):
        brand_df = df[df["Brand Name"] == brand]
        data = _build_summary_row(brand_df)
        fill = ALT_FILL if i % 2 == 0 else None
        _write_summary_data_row(ws, row, brand, data, fill=fill)
        row += 1

    # Grand Total
    data = _build_summary_row(df)
    _write_summary_data_row(ws, row, "Grand Total", data,
                             fill=GRAND_FILL, label_font=BODY_BOLD)

    # Column widths
    ws.column_dimensions["A"].width = 22
    for col_idx in range(2, len(SUMMARY_COLS) + 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = 16


# ─── Sheet: Sales by Store ────────────────────────────────────────────────────

def _write_sales_by_store(wb, df):
    ws = wb.create_sheet("Sales by Store")
    ws.sheet_view.showGridLines = False

    _write_summary_header(ws, 1)
    row = 2
    stores = sorted(df["Store Number"].dropna().unique())
    brands = sorted(df["Brand Name"].dropna().unique())

    for store in stores:
        store_df = df[df["Store Number"] == store]
        store_data = _build_summary_row(store_df)
        # Store total row (bold, light blue)
        _write_summary_data_row(ws, row, str(store), store_data,
                                 fill=LIGHT_BLUE, label_font=BODY_BOLD)
        row += 1
        # Brand sub-rows under each store
        for j, brand in enumerate(brands):
            sub_df = store_df[store_df["Brand Name"] == brand]
            if sub_df.empty:
                continue
            data = _build_summary_row(sub_df)
            fill = ALT_FILL if j % 2 == 0 else None
            _write_summary_data_row(ws, row, f"   {brand}", data, fill=fill)
            row += 1

    # Grand Total
    data = _build_summary_row(df)
    _write_summary_data_row(ws, row, "Grand Total", data,
                             fill=GRAND_FILL, label_font=BODY_BOLD)

    ws.column_dimensions["A"].width = 24
    for col_idx in range(2, len(SUMMARY_COLS) + 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = 16


# ─── Sheet: QA Issues ─────────────────────────────────────────────────────────

def _write_qa_issues(wb, agent_output):
    ws = wb.create_sheet("QA Issues")
    ws.sheet_view.showGridLines = False

    report        = agent_output.get("report", {})
    tool_results  = agent_output.get("tool_results", {})
    custom        = agent_output.get("custom_findings")

    row = 1

    # Title
    c = ws.cell(row=row, column=1, value="QA Analysis Results")
    c.font = Font(bold=True, color="1F3864", name="Arial", size=14)
    ws.merge_cells(f"A{row}:G{row}")
    row += 1

    # Overall status
    status = report.get("overall_status", "UNKNOWN")
    status_fill = GREEN_FILL if status == "PASS" else (ORANGE_FILL if status == "WARN" else RED_FILL)
    _cell(ws, row, 1, "Overall Status", fill=DARK_BLUE, font=WHITE_BOLD, align=CENTER)
    _cell(ws, row, 2, status, fill=status_fill, font=WHITE_BOLD, align=CENTER)
    ws.merge_cells(f"B{row}:G{row}")
    row += 1

    # Summary
    if report.get("qa_summary"):
        _cell(ws, row, 1, "Summary", fill=DARK_BLUE, font=WHITE_BOLD, align=LEFT)
        c = ws.cell(row=row, column=2, value=report["qa_summary"])
        c.font = BODY
        c.alignment = Alignment(horizontal="left", wrap_text=True)
        ws.merge_cells(f"B{row}:G{row}")
        ws.row_dimensions[row].height = 45
        row += 1

    row += 1  # spacer

    # Issues table header
    issue_headers = ["#", "Tool", "Issue Type", "Column/Metric", "Count", "Sample SKUs", "Detail"]
    for col_idx, h in enumerate(issue_headers, 1):
        _cell(ws, row, col_idx, h, fill=DARK_BLUE, font=WHITE_BOLD, align=CENTER)
    row += 1

    issue_num = 1
    for tool_name, result in tool_results.items():
        for issue in result.get("issues", []):
            fill = ALT_FILL if issue_num % 2 == 0 else None
            _cell(ws, row, 1, issue_num, fill=fill, font=BODY, align=CENTER)
            _cell(ws, row, 2, tool_name.replace("_", " ").title(), fill=fill, font=BODY, align=LEFT)
            _cell(ws, row, 3, issue.get("type", ""), fill=fill, font=BODY, align=LEFT)
            _cell(ws, row, 4, issue.get("column", ""), fill=fill, font=BODY, align=LEFT)
            _cell(ws, row, 5, issue.get("count", ""), fill=fill, font=BODY, align=RIGHT)
            skus = ", ".join(str(s) for s in issue.get("skus", [])[:5])
            _cell(ws, row, 6, skus, fill=fill, font=BODY, align=LEFT)
            _cell(ws, row, 7, issue.get("detail", ""), fill=fill, font=BODY, align=LEFT)
            row += 1
            issue_num += 1

    if issue_num == 1:
        _cell(ws, row, 1, "✅ No standard QA issues found.", fill=GREEN_FILL,
              font=Font(bold=True, color="FFFFFF", name="Arial", size=10), align=LEFT)
        ws.merge_cells(f"A{row}:G{row}")
        row += 1

    # Custom check section
    if custom:
        row += 1
        c = ws.cell(row=row, column=1, value="CUSTOM CHECK RESULTS")
        c.font = Font(bold=True, color="FFFFFF", name="Arial", size=11)
        c.fill = ORANGE_FILL
        c.alignment = CENTER
        ws.merge_cells(f"A{row}:G{row}")
        row += 1

        _cell(ws, row, 1, "Instruction:", fill=None, font=BODY_BOLD, align=LEFT)
        c = ws.cell(row=row, column=2, value=custom.get("instruction", ""))
        c.font = BODY; c.alignment = LEFT
        ws.merge_cells(f"B{row}:G{row}")
        row += 1

        _cell(ws, row, 1, "Query:", fill=None, font=BODY_BOLD, align=LEFT)
        c = ws.cell(row=row, column=2, value=custom.get("query_description", ""))
        c.font = BODY; c.alignment = LEFT
        ws.merge_cells(f"B{row}:G{row}")
        row += 1

        match_count = custom.get("match_count", 0)
        _cell(ws, row, 1, "Matches Found:", fill=None, font=BODY_BOLD, align=LEFT)
        mc_cell = ws.cell(row=row, column=2, value=match_count)
        mc_cell.font = Font(bold=True, name="Arial", size=10,
                            color="C00000" if match_count > 0 else "375623")
        row += 2

        matching_rows = custom.get("matching_rows", [])
        if matching_rows:
            sub_cols = list(matching_rows[0].keys())
            for col_idx, h in enumerate(sub_cols, 1):
                _cell(ws, row, col_idx, h, fill=ORANGE_FILL, font=WHITE_BOLD, align=CENTER)
            row += 1
            for r_idx, data_row in enumerate(matching_rows):
                fill = ALT_FILL if r_idx % 2 == 0 else None
                for col_idx, key in enumerate(sub_cols, 1):
                    _cell(ws, row, col_idx, data_row.get(key, ""),
                          fill=fill, font=BODY, align=LEFT)
                row += 1
        else:
            c = ws.cell(row=row, column=1, value="✅ No rows matched this custom check.")
            c.font = Font(bold=True, color="FFFFFF", name="Arial", size=10)
            c.fill = GREEN_FILL
            c.alignment = LEFT
            ws.merge_cells(f"A{row}:G{row}")

    # Column widths
    widths = [5, 22, 28, 26, 8, 35, 55]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


# ─── Main entry point ─────────────────────────────────────────────────────────

def generate_report(df: pd.DataFrame, agent_output: dict) -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    _write_data_sheet(wb, df)
    _write_sales_by_brand(wb, df)
    _write_sales_by_store(wb, df)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()
