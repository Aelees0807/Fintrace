import csv
from decimal import Decimal
import io
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape
import openpyxl
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

_REGISTERED_FONT_PAIR: tuple[str, str, bool] | None = None


def _get_pdf_font_pair() -> tuple[str, str, bool]:
    """
    Register a Unicode TTF font supporting the INR Rupee glyph (U+20B9) when available.
    Returns (regular_font_name, bold_font_name, supports_rupee_glyph).
    """
    global _REGISTERED_FONT_PAIR
    if _REGISTERED_FONT_PAIR is not None:
        return _REGISTERED_FONT_PAIR

    candidates = [
        (Path("C:/Windows/Fonts/segoeui.ttf"), Path("C:/Windows/Fonts/segoeuib.ttf"), "FintraceSans"),
        (Path("C:/Windows/Fonts/arial.ttf"), Path("C:/Windows/Fonts/arialbd.ttf"), "FintraceArial"),
        (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"), "FintraceDejaVu"),
    ]
    for reg_path, bold_path, base_name in candidates:
        if reg_path.exists():
            try:
                reg_font = TTFont(base_name, str(reg_path))
                supports_inr = 0x20B9 in getattr(reg_font.face, "charToGlyph", {})
                pdfmetrics.registerFont(reg_font)
                bold_name = base_name
                if bold_path.exists():
                    bold_font = TTFont(f"{base_name}Bold", str(bold_path))
                    pdfmetrics.registerFont(bold_font)
                    bold_name = f"{base_name}Bold"
                _REGISTERED_FONT_PAIR = (base_name, bold_name, supports_inr)
                return _REGISTERED_FONT_PAIR
            except Exception:
                continue

    _REGISTERED_FONT_PAIR = ("Helvetica", "Helvetica-Bold", False)
    return _REGISTERED_FONT_PAIR


def sanitize_spreadsheet_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection (=, +, -, @, TAB, CR)."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def format_indian_currency(amount_str: str | Decimal, currency: str = "INR", *, use_rupee_symbol: bool = True) -> str:
    val = Decimal(str(amount_str or "0.00"))
    sign = "-" if val < Decimal("0") else ""
    abs_val = abs(val)
    int_part, dec_part = f"{abs_val:.2f}".split(".")
    if currency == "INR":
        if len(int_part) > 3:
            last3 = int_part[-3:]
            rest = int_part[:-3]
            groups = []
            while len(rest) > 2:
                groups.append(rest[-2:])
                rest = rest[:-2]
            if rest:
                groups.append(rest)
            grouped = ",".join(reversed(groups)) + "," + last3
        else:
            grouped = int_part
        prefix = "₹" if use_rupee_symbol else "INR "
    else:
        grouped = f"{int(int_part):,}"
        prefix = f"{currency} "
    return f"{sign}{prefix}{grouped}.{dec_part}"


def export_csv_bytes(dataset: dict[str, Any]) -> bytes:
    """Export safe UTF-8 CSV tailored cleanly to the selected report type."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    rtype = dataset["report_type"]
    currency = dataset["user"].get("currency", "INR")

    if rtype == "budget":
        writer.writerow(
            ["Scope", "Period", "Start Date", "End Date", f"Allocated ({currency})", f"Spent ({currency})", f"Remaining ({currency})", "Utilization (%)", "Status"]
        )
        for b in dataset["budget_performance"].get("budgets", []):
            writer.writerow(
                [
                    sanitize_spreadsheet_cell(b["scope_name"]),
                    sanitize_spreadsheet_cell(b["period"]),
                    b["start_date"],
                    b["end_date"],
                    b["amount"],
                    b["spent_amount"],
                    b["remaining_amount"],
                    b["utilization_pct"],
                    sanitize_spreadsheet_cell(b["status"]),
                ]
            )
    elif rtype == "recurring":
        writer.writerow(
            ["Title", "Type", "Category", "Frequency", "Next Due Date", "Mode", "Status", f"Amount ({currency})", "Payment Method", "Channel"]
        )
        for s in dataset["recurring"].get("schedules", []):
            writer.writerow(
                [
                    sanitize_spreadsheet_cell(s["title"]),
                    s["transaction_type"],
                    sanitize_spreadsheet_cell((s.get("category") or {}).get("name") or "Category"),
                    s["recurrence_frequency"],
                    s.get("next_due_date") or "",
                    s["generation_mode"],
                    s["status"],
                    s["amount"],
                    s["payment_method"],
                    s["transaction_channel"],
                ]
            )
    else:
        writer.writerow(
            ["Date", "Type", "Title", "Category", "Payment Method", "Channel", f"Amount ({currency})", "Description", "Notes"]
        )
        for t in dataset.get("transactions", []):
            writer.writerow(
                [
                    t["transaction_date"],
                    t["transaction_type"],
                    sanitize_spreadsheet_cell(t["title"]),
                    sanitize_spreadsheet_cell((t.get("category") or {}).get("name") or "Other"),
                    t["payment_method"],
                    t["transaction_channel"],
                    t["amount"],
                    sanitize_spreadsheet_cell(t.get("description") or ""),
                    sanitize_spreadsheet_cell(t.get("notes") or ""),
                ]
            )

    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _style_excel_header(ws, row_idx: int, col_count: int) -> None:
    fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    for c in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(vertical="center")


def _autosize_excel_columns(ws) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 10
        for cell in col:
            val_str = str(cell.value or "")
            if len(val_str) > max_len:
                max_len = min(44, len(val_str))
        ws.column_dimensions[col_letter].width = max_len + 4


def export_excel_bytes(dataset: dict[str, Any]) -> bytes:
    """Export a styled multi-sheet OpenPyXL workbook matching report calculations."""
    wb = openpyxl.Workbook()
    rtype = dataset["report_type"]
    summary = dataset["summary"]
    currency = dataset["user"].get("currency", "INR")
    inr_fmt = '[$₹-4009]#,##0.00' if currency == "INR" else "#,##0.00"
    thin_border = Border(
        bottom=Side(style="thin", color="E2E8F0"),
        top=Side(style="thin", color="E2E8F0"),
    )

    # 1. Financial Summary Sheet
    ws_sum = wb.active
    ws_sum.title = "Financial Summary"
    ws_sum["A1"] = f"FINTRACE — {dataset['report_title']}"
    ws_sum["A1"].font = Font(name="Calibri", size=15, bold=True, color="0F766E")
    ws_sum["A2"] = f"Account Holder: {sanitize_spreadsheet_cell(dataset['user']['name'])}"
    ws_sum["A3"] = f"Reporting Period: {dataset['period_start']} to {dataset['period_end']} ({dataset['period_preset']})"
    ws_sum["A4"] = f"Generated (UTC): {dataset['generated_at'][:19]}Z"

    ws_sum.append([])
    ws_sum.append(["Metric", "Value"])
    _style_excel_header(ws_sum, 6, 2)

    kpi_rows: list[tuple[str, Any, str | None]] = []
    if rtype in ("complete", "income"):
        kpi_rows.append(("Total Income", float(Decimal(summary["total_income"])), inr_fmt))
    if rtype in ("complete", "expense"):
        kpi_rows.append(("Total Expenses", float(Decimal(summary["total_expenses"])), inr_fmt))
    if rtype == "complete":
        kpi_rows.extend([
            ("Net Balance", float(Decimal(summary["net_balance"])), inr_fmt),
            ("Savings", float(Decimal(summary["savings"])), inr_fmt),
            ("Savings Rate (%)", float(Decimal(summary["savings_rate"])), "0.00"),
        ])
    if rtype == "expense":
        kpi_rows.append(("Average Expense", float(Decimal(summary["average_expense"])), inr_fmt))
    if rtype == "income":
        kpi_rows.append(("Average Income", float(Decimal(summary["average_income"])), inr_fmt))
    if rtype in ("complete", "expense", "income"):
        kpi_rows.append(("Transaction Count", int(summary["transaction_count"]), "#,##0"))

    if rtype in ("complete", "budget") and dataset["budget_performance"].get("included"):
        bp = dataset["budget_performance"]
        kpi_rows.extend([
            ("Total Budget Allocated", float(Decimal(bp["total_allocated"])), inr_fmt),
            ("Budget Actual Spent", float(Decimal(bp["total_spent"])), inr_fmt),
            ("Remaining Budget", float(Decimal(bp["total_remaining"])), inr_fmt),
        ])

    if rtype in ("complete", "recurring") and dataset["recurring"].get("included"):
        rec_sum = dataset["recurring"].get("summary") or {}
        kpi_rows.extend([
            ("Active Recurring Schedules", int(rec_sum.get("active_count", 0)), "#,##0"),
            ("Monthly Recurring Outflow", float(Decimal(rec_sum.get("monthly_recurring_expense", "0.00"))), inr_fmt),
            ("Monthly Recurring Inflow", float(Decimal(rec_sum.get("monthly_recurring_income", "0.00"))), inr_fmt),
        ])

    for label, val, num_fmt in kpi_rows:
        r_idx = ws_sum.max_row + 1
        ws_sum.cell(row=r_idx, column=1, value=label).border = thin_border
        c2 = ws_sum.cell(row=r_idx, column=2, value=val)
        c2.border = thin_border
        if num_fmt:
            c2.number_format = num_fmt

    if rtype in ("complete", "expense", "income") and dataset.get("expense_breakdown"):
        start_chart_row = ws_sum.max_row + 2
        ws_sum.cell(row=start_chart_row, column=1, value="Category")
        ws_sum.cell(row=start_chart_row, column=2, value="Expenses")
        _style_excel_header(ws_sum, start_chart_row, 2)
        for cat in dataset["expense_breakdown"][:8]:
            ws_sum.append([sanitize_spreadsheet_cell(cat["name"]), float(Decimal(cat["amount"]))])
            ws_sum.cell(row=ws_sum.max_row, column=2).number_format = inr_fmt
        end_chart_row = ws_sum.max_row
        if end_chart_row > start_chart_row:
            chart = BarChart()
            chart.title = "Top Expense Categories"
            chart.y_axis.title = currency
            data_ref = Reference(ws_sum, min_col=2, min_row=start_chart_row, max_row=end_chart_row)
            cats_ref = Reference(ws_sum, min_col=1, min_row=start_chart_row + 1, max_row=end_chart_row)
            chart.add_data(data_ref, titles_from_data=True)
            chart.set_categories(cats_ref)
            chart.width = 16
            chart.height = 9
            ws_sum.add_chart(chart, "D6")

    _autosize_excel_columns(ws_sum)

    # 2. Transactions Sheet
    if rtype in ("complete", "expense", "income"):
        ws_tx = wb.create_sheet("Transactions")
        headers = ["Date", "Type", "Title", "Category", "Payment Method", "Channel", f"Amount ({currency})", "Description"]
        ws_tx.append(headers)
        _style_excel_header(ws_tx, 1, len(headers))
        ws_tx.freeze_panes = "A2"

        txns = dataset.get("transactions", [])
        for t in txns:
            ws_tx.append([
                t["transaction_date"],
                t["transaction_type"].title(),
                sanitize_spreadsheet_cell(t["title"]),
                sanitize_spreadsheet_cell((t.get("category") or {}).get("name") or "Other"),
                PAYMENT_METHOD_LABEL_SAFE(t["payment_method"]),
                t["transaction_channel"].title(),
                float(Decimal(t["amount"])),
                sanitize_spreadsheet_cell(t.get("description") or ""),
            ])
            ws_tx.cell(row=ws_tx.max_row, column=7).number_format = inr_fmt

        if txns:
            ws_tx.auto_filter.ref = f"A1:H{len(txns) + 1}"
            tot_row = len(txns) + 2
            ws_tx.cell(row=tot_row, column=6, value="Total").font = Font(bold=True)
            tot_cell = ws_tx.cell(row=tot_row, column=7, value=f"=SUM(G2:G{len(txns) + 1})")
            tot_cell.font = Font(bold=True)
            tot_cell.number_format = inr_fmt
        _autosize_excel_columns(ws_tx)

    # 3. Expense Breakdown Sheet
    if rtype in ("complete", "expense"):
        ws_exp = wb.create_sheet("Expense Breakdown")
        ws_exp.append(["Category", f"Spent ({currency})", "Share (%)", "Transactions"])
        _style_excel_header(ws_exp, 1, 4)
        ws_exp.freeze_panes = "A2"
        for item in dataset.get("expense_breakdown", []):
            ws_exp.append([
                sanitize_spreadsheet_cell(item["name"]),
                float(Decimal(item["amount"])),
                float(Decimal(item["percentage"])),
                int(item["transaction_count"]),
            ])
            ws_exp.cell(row=ws_exp.max_row, column=2).number_format = inr_fmt
            ws_exp.cell(row=ws_exp.max_row, column=3).number_format = "0.00"
        _autosize_excel_columns(ws_exp)

    # 4. Income Breakdown Sheet
    if rtype in ("complete", "income"):
        ws_inc = wb.create_sheet("Income Breakdown")
        ws_inc.append(["Category", f"Earned ({currency})", "Share (%)", "Transactions"])
        _style_excel_header(ws_inc, 1, 4)
        ws_inc.freeze_panes = "A2"
        for item in dataset.get("income_breakdown", []):
            ws_inc.append([
                sanitize_spreadsheet_cell(item["name"]),
                float(Decimal(item["amount"])),
                float(Decimal(item["percentage"])),
                int(item["transaction_count"]),
            ])
            ws_inc.cell(row=ws_inc.max_row, column=2).number_format = inr_fmt
            ws_inc.cell(row=ws_inc.max_row, column=3).number_format = "0.00"
        _autosize_excel_columns(ws_inc)

    # 5. Budget Performance Sheet
    if rtype in ("complete", "budget") and dataset["budget_performance"].get("included"):
        ws_b = wb.create_sheet("Budget Performance")
        ws_b.append(["Scope", "Period", "Start", "End", f"Allocated ({currency})", f"Spent ({currency})", f"Remaining ({currency})", "Utilization (%)", "Status"])
        _style_excel_header(ws_b, 1, 9)
        ws_b.freeze_panes = "A2"
        for b in dataset["budget_performance"].get("budgets", []):
            ws_b.append([
                sanitize_spreadsheet_cell(b["scope_name"]),
                b["period"].title(),
                b["start_date"],
                b["end_date"],
                float(Decimal(b["amount"])),
                float(Decimal(b["spent_amount"])),
                float(Decimal(b["remaining_amount"])),
                float(Decimal(b["utilization_pct"])),
                b["status"].title(),
            ])
            for col_i in (5, 6, 7):
                ws_b.cell(row=ws_b.max_row, column=col_i).number_format = inr_fmt
            ws_b.cell(row=ws_b.max_row, column=8).number_format = "0.00"
        _autosize_excel_columns(ws_b)

    # 6. Recurring Transactions Sheet
    if rtype in ("complete", "recurring") and dataset["recurring"].get("included"):
        ws_r = wb.create_sheet("Recurring Transactions")
        ws_r.append(["Title", "Type", "Category", "Frequency", "Next Due", "Mode", "Status", f"Amount ({currency})"])
        _style_excel_header(ws_r, 1, 8)
        ws_r.freeze_panes = "A2"
        for s in dataset["recurring"].get("schedules", []):
            ws_r.append([
                sanitize_spreadsheet_cell(s["title"]),
                s["transaction_type"].title(),
                sanitize_spreadsheet_cell((s.get("category") or {}).get("name") or "Category"),
                s["recurrence_frequency"].title(),
                s.get("next_due_date") or "—",
                s["generation_mode"].title(),
                s["status"].title(),
                float(Decimal(s["amount"])),
            ])
            ws_r.cell(row=ws_r.max_row, column=8).number_format = inr_fmt
        _autosize_excel_columns(ws_r)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def PAYMENT_METHOD_LABEL_SAFE(pm: str) -> str:
    return {
        "upi": "UPI",
        "cash": "Cash",
        "debit_card": "Debit Card",
        "credit_card": "Credit Card",
        "net_banking": "Net Banking",
        "bank_transfer": "Bank Transfer",
        "other": "Other",
    }.get(pm, pm)


class _NumberedPdfCanvas:
    pass


def export_pdf_bytes(dataset: dict[str, Any]) -> bytes:
    """Generate a polished multi-page Fintrace financial PDF via ReportLab Platypus."""
    reg_font, bold_font, has_rupee = _get_pdf_font_pair()
    currency = dataset["user"].get("currency", "INR")
    fmt_amt = lambda v: format_indian_currency(v, currency, use_rupee_symbol=has_rupee)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
        title=f"Fintrace - {dataset['report_title']}",
        author="Fintrace",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("FtTitle", parent=styles["Heading1"], fontName=bold_font, fontSize=17, textColor=colors.HexColor("#0F172A"), spaceAfter=4)
    subtitle_style = ParagraphStyle("FtSubtitle", parent=styles["Normal"], fontName=reg_font, fontSize=9.5, textColor=colors.HexColor("#475569"), spaceAfter=10)
    section_style = ParagraphStyle("FtSection", parent=styles["Heading2"], fontName=bold_font, fontSize=11.5, textColor=colors.HexColor("#0F766E"), spaceBefore=10, spaceAfter=6)
    cell_style = ParagraphStyle("FtCell", parent=styles["Normal"], fontName=reg_font, fontSize=8.5, leading=11, textColor=colors.HexColor("#0F172A"))
    cell_bold = ParagraphStyle("FtCellBold", parent=cell_style, fontName=bold_font)
    cell_right = ParagraphStyle("FtCellRight", parent=cell_style, alignment=2)

    story = []
    story.append(Paragraph("FINTRACE", ParagraphStyle("Brand", fontName=bold_font, fontSize=10, textColor=colors.HexColor("#0F766E"), spaceAfter=2)))
    story.append(Paragraph(dataset["report_title"], title_style))
    story.append(
        Paragraph(
            f"Prepared for: <b>{xml_escape(dataset['user']['name'])}</b> &nbsp;|&nbsp; "
            f"Period: <b>{dataset['period_start']}</b> to <b>{dataset['period_end']}</b> &nbsp;|&nbsp; "
            f"Generated: {dataset['generated_at'][:10]}",
            subtitle_style,
        )
    )

    summary = dataset["summary"]
    rtype = dataset["report_type"]

    # Summary Table
    story.append(Paragraph("Executive Summary", section_style))
    sum_rows = [[Paragraph("<b>Metric</b>", cell_bold), Paragraph("<b>Amount / Value</b>", cell_bold)]]
    if rtype in ("complete", "income"):
        sum_rows.append([Paragraph("Total Income", cell_style), Paragraph(fmt_amt(summary["total_income"]), cell_right)])
    if rtype in ("complete", "expense"):
        sum_rows.append([Paragraph("Total Expenses", cell_style), Paragraph(fmt_amt(summary["total_expenses"]), cell_right)])
    if rtype == "complete":
        sum_rows.append([Paragraph("Net Balance", cell_style), Paragraph(fmt_amt(summary["net_balance"]), cell_right)])
        sum_rows.append([Paragraph("Net Savings", cell_style), Paragraph(fmt_amt(summary["savings"]), cell_right)])
        sum_rows.append([Paragraph("Savings Rate", cell_style), Paragraph(f"{summary['savings_rate']}%", cell_right)])
    if rtype in ("complete", "expense", "income"):
        sum_rows.append([Paragraph("Transactions Included", cell_style), Paragraph(str(summary["transaction_count"]), cell_right)])
    if rtype == "expense":
        sum_rows.append([Paragraph("Average Expense", cell_style), Paragraph(fmt_amt(summary["average_expense"]), cell_right)])
    if rtype == "income":
        sum_rows.append([Paragraph("Average Income", cell_style), Paragraph(fmt_amt(summary["average_income"]), cell_right)])

    if rtype in ("complete", "budget") and dataset["budget_performance"].get("included"):
        bp = dataset["budget_performance"]
        sum_rows.append([Paragraph("Total Budget Allocated", cell_style), Paragraph(fmt_amt(bp["total_allocated"]), cell_right)])
        sum_rows.append([Paragraph("Budget Spent", cell_style), Paragraph(fmt_amt(bp["total_spent"]), cell_right)])
        sum_rows.append([Paragraph("Remaining Budget", cell_style), Paragraph(fmt_amt(bp["total_remaining"]), cell_right)])

    if rtype in ("complete", "recurring") and dataset["recurring"].get("included"):
        rs = dataset["recurring"].get("summary") or {}
        sum_rows.append([Paragraph("Active Recurring Schedules", cell_style), Paragraph(str(rs.get("active_count", 0)), cell_right)])
        sum_rows.append([Paragraph("Monthly Recurring Outflow", cell_style), Paragraph(fmt_amt(rs.get("monthly_recurring_expense", "0.00")), cell_right)])

    t_sum = Table(sum_rows, colWidths=[105 * mm, 73 * mm], repeatRows=1)
    t_sum.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(t_sum)

    # Bar chart visual if category data exists
    exp_cats = dataset.get("expense_breakdown", [])
    if rtype in ("complete", "expense") and exp_cats:
        top_cats = exp_cats[:6]
        drawing = Drawing(175 * mm, 56 * mm)
        drawing.add(String(0, 50 * mm, "Top Expense Categories", fontName=bold_font, fontSize=10, fillColor=colors.HexColor("#0F172A")))
        bc = VerticalBarChart()
        bc.x = 12 * mm
        bc.y = 8 * mm
        bc.width = 152 * mm
        bc.height = 36 * mm
        bc.data = [[float(Decimal(c["amount"])) for c in top_cats]]
        bc.categoryAxis.categoryNames = [c["name"][:12] for c in top_cats]
        bc.categoryAxis.labels.fontName = reg_font
        bc.categoryAxis.labels.fontSize = 7.5
        bc.valueAxis.labels.fontName = reg_font
        bc.valueAxis.labels.fontSize = 7.5
        bc.bars[0].fillColor = colors.HexColor("#0F766E")
        drawing.add(bc)
        story.append(Spacer(1, 6))
        story.append(drawing)

    # Category Breakdown table
    if rtype in ("complete", "expense") and exp_cats:
        story.append(Paragraph("Expense Category Breakdown", section_style))
        c_rows = [[Paragraph("<b>Category</b>", cell_bold), Paragraph("<b>Count</b>", cell_bold), Paragraph("<b>Share</b>", cell_bold), Paragraph("<b>Amount</b>", cell_bold)]]
        for c in exp_cats:
            c_rows.append([
                Paragraph(xml_escape(c["name"]), cell_style),
                Paragraph(str(c["transaction_count"]), cell_right),
                Paragraph(f"{c['percentage']}%", cell_right),
                Paragraph(fmt_amt(c["amount"]), cell_right),
            ])
        t_cat = Table(c_rows, colWidths=[82 * mm, 24 * mm, 28 * mm, 44 * mm], repeatRows=1)
        t_cat.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F766E")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(t_cat)

    # Budget Performance table
    if rtype in ("complete", "budget") and dataset["budget_performance"].get("included"):
        budgets = dataset["budget_performance"].get("budgets", [])
        story.append(Paragraph("Budget Performance", section_style))
        if not budgets:
            story.append(Paragraph("No budgets matched this reporting window.", cell_style))
        else:
            b_rows = [[Paragraph("<b>Scope</b>", cell_bold), Paragraph("<b>Allocated</b>", cell_bold), Paragraph("<b>Spent</b>", cell_bold), Paragraph("<b>Used</b>", cell_bold), Paragraph("<b>Status</b>", cell_bold)]]
            for b in budgets:
                b_rows.append([
                    Paragraph(xml_escape(b["scope_name"]), cell_style),
                    Paragraph(fmt_amt(b["amount"]), cell_right),
                    Paragraph(fmt_amt(b["spent_amount"]), cell_right),
                    Paragraph(f"{b['utilization_pct']}%", cell_right),
                    Paragraph(b["status"].title(), cell_style),
                ])
            t_b = Table(b_rows, colWidths=[56 * mm, 34 * mm, 34 * mm, 24 * mm, 30 * mm], repeatRows=1)
            t_b.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(t_b)

    # Recurring Schedules table
    if rtype in ("complete", "recurring") and dataset["recurring"].get("included"):
        schedules = dataset["recurring"].get("schedules", [])
        story.append(Paragraph("Recurring Schedules", section_style))
        if not schedules:
            story.append(Paragraph("No recurring schedules found.", cell_style))
        else:
            r_rows = [[Paragraph("<b>Title</b>", cell_bold), Paragraph("<b>Cadence</b>", cell_bold), Paragraph("<b>Next Due</b>", cell_bold), Paragraph("<b>Status</b>", cell_bold), Paragraph("<b>Amount</b>", cell_bold)]]
            for s in schedules:
                r_rows.append([
                    Paragraph(xml_escape(s["title"]), cell_style),
                    Paragraph(s["recurrence_frequency"].title(), cell_style),
                    Paragraph(s.get("next_due_date") or "—", cell_style),
                    Paragraph(s["status"].title(), cell_style),
                    Paragraph(fmt_amt(s["amount"]), cell_right),
                ])
            t_r = Table(r_rows, colWidths=[58 * mm, 32 * mm, 30 * mm, 24 * mm, 34 * mm], repeatRows=1)
            t_r.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(t_r)

    # Transactions Ledger Table (wrapping long descriptions cleanly & supporting multi-page splits)
    if rtype in ("complete", "expense", "income"):
        story.append(Paragraph("Transactions Ledger", section_style))
        txns = dataset.get("transactions", [])
        if not txns:
            story.append(Paragraph("No transactions match the selected date range and filters.", cell_style))
        else:
            tx_rows = [[
                Paragraph("<b>Date</b>", cell_bold),
                Paragraph("<b>Title & Description</b>", cell_bold),
                Paragraph("<b>Category</b>", cell_bold),
                Paragraph("<b>Method</b>", cell_bold),
                Paragraph("<b>Amount</b>", cell_bold),
            ]]
            for t in txns:
                desc_raw = t.get("description") or ""
                desc = f"<br/><font size='7.5' color='#64748B'>{xml_escape(desc_raw[:140])}</font>" if desc_raw else ""
                cat_name = xml_escape((t.get("category") or {}).get("name") or "Other")
                tx_rows.append([
                    Paragraph(t["transaction_date"], cell_style),
                    Paragraph(f"{xml_escape(t['title'])}{desc}", cell_style),
                    Paragraph(cat_name, cell_style),
                    Paragraph(f"{PAYMENT_METHOD_LABEL_SAFE(t['payment_method'])} ({t['transaction_channel']})", cell_style),
                    Paragraph(fmt_amt(t["amount"]), cell_right),
                ])
            t_tx = Table(tx_rows, colWidths=[24 * mm, 64 * mm, 30 * mm, 30 * mm, 30 * mm], repeatRows=1)
            t_tx.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(t_tx)

    def _draw_header_footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont(reg_font, 8)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(16 * mm, A4[1] - 12 * mm, f"Fintrace — {dataset['report_title']}")
        canvas.drawRightString(A4[0] - 16 * mm, A4[1] - 12 * mm, f"{dataset['period_start']} to {dataset['period_end']}")
        canvas.drawString(16 * mm, 10 * mm, "Confidential personal finance statement generated by Fintrace.")
        canvas.drawRightString(A4[0] - 16 * mm, 10 * mm, f"Page {doc_obj.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    return buf.getvalue()
