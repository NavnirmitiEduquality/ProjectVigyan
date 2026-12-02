from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from unicodedata import category
from uuid import UUID
from xml.sax.saxutils import escape

from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _stable_cell_value(value):
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return value


def _is_formula_like(value: str) -> bool:
    candidate = value
    while candidate and (
        candidate[0].isspace()
        or category(candidate[0]).startswith("C")
    ):
        candidate = candidate[1:]
    return candidate.startswith(("=", "+", "-", "@"))


def _csv_cell_value(value):
    value = _stable_cell_value(value)
    if isinstance(value, str) and _is_formula_like(value):
        return f"'{value}"
    return value


def _append_xlsx_row(sheet, values) -> None:
    sheet.append([_stable_cell_value(value) for value in values])
    for cell in sheet[sheet.max_row]:
        if isinstance(cell.value, str) and _is_formula_like(cell.value):
            cell.data_type = "s"


def _display_value(value) -> str:
    value = _stable_cell_value(value)
    return str(value)


def _metadata_rows(report_metadata: dict) -> list[tuple[str, object]]:
    return [
        ("project_name", report_metadata.get("project_name", "Project Vigyan")),
        ("academic_year_id", report_metadata.get("academic_year_id")),
        ("report_type", report_metadata.get("report_type")),
        ("reporting_period", report_metadata.get("reporting_period")),
        ("generated_at", report_metadata.get("generated_at")),
        ("generated_by", report_metadata.get("generated_by")),
        ("applied_filters", report_metadata.get("applied_filters", {})),
    ]


def csv_bytes(report_type: str, rows: list[dict], metadata: dict) -> bytes:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Project Vigyan"])
    for key, value in _metadata_rows(metadata):
        writer.writerow([
            key,
            _csv_cell_value(value),
        ])
    writer.writerow([])
    if not rows:
        writer.writerow(["No data"])
        return output.getvalue().encode("utf-8")
    columns = list(rows[0])
    writer.writerow([_csv_cell_value(column) for column in columns])
    for row in rows:
        writer.writerow([_csv_cell_value(row.get(column)) for column in columns])
    return output.getvalue().encode("utf-8")


def metadata(
    report_type: str,
    generated_by: str,
    filters: dict,
) -> dict:
    return {
        "project_name": "Project Vigyan",
        "academic_year_id": filters.get("academic_year_id"),
        "report_type": report_type,
        "reporting_period": (
            filters.get("reporting_period") or filters.get("assessment")
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generated_by": generated_by,
        "applied_filters": filters,
    }


def xlsx_bytes(report_type: str, rows: list[dict], report_metadata: dict) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = report_type[:31]
    _append_xlsx_row(sheet, ["Project Vigyan"])
    for key, value in _metadata_rows(report_metadata):
        _append_xlsx_row(sheet, [key, value])
    sheet.append([])
    columns = list(rows[0]) if rows else ["No data"]
    _append_xlsx_row(sheet, columns)
    for row in rows:
        _append_xlsx_row(sheet, [row.get(column) for column in columns])
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def pdf_bytes(
    report_type: str,
    rows: list[dict],
    report_metadata: dict,
) -> bytes:
    output = io.BytesIO()
    document = SimpleDocTemplate(output, pagesize=landscape(A4))
    styles = getSampleStyleSheet()
    story = [
        Paragraph("Project Vigyan", styles["Title"]),
        Paragraph(f"{report_type.title()} Report", styles["Heading2"]),
    ]
    for key, value in _metadata_rows(report_metadata):
        display_value = json.dumps(value, sort_keys=True, default=str)
        story.append(
            Paragraph(
                escape(f"{key}: {display_value}"),
                styles["BodyText"],
            )
        )
    story.append(Spacer(1, 12))
    cell_style = ParagraphStyle(
        "ReportCell",
        parent=styles["BodyText"],
        fontSize=6,
        leading=7,
    )
    header_style = ParagraphStyle(
        "ReportHeader",
        parent=cell_style,
        fontName="Helvetica-Bold",
    )
    if rows:
        columns = list(rows[0])
        table_rows = [[
            Paragraph(escape(str(column)), header_style)
            for column in columns
        ]] + [
            [
                Paragraph(escape(_display_value(row.get(column, ""))), cell_style)
                for column in columns
            ]
            for row in rows
        ]
        column_widths = [document.width / len(columns)] * len(columns)
    else:
        table_rows = [[Paragraph("No data", cell_style)]]
        column_widths = [document.width]
    table = Table(
        table_rows,
        colWidths=column_widths,
        repeatRows=1,
        splitInRow=1,
    )
    table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ])
    )
    story.append(table)
    document.build(story)
    return output.getvalue()


def report_bytes(
    report_type: str,
    rows: list[dict],
    report_metadata: dict,
    file_format: str,
) -> tuple[bytes, str, str]:
    if file_format == "csv":
        return csv_bytes(report_type, rows, report_metadata), "text/csv", "csv"
    if file_format == "xlsx":
        return (
            xlsx_bytes(report_type, rows, report_metadata),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "xlsx",
        )
    if file_format == "pdf":
        return pdf_bytes(report_type, rows, report_metadata), "application/pdf", "pdf"
    raise ValueError("Unsupported export format.")
