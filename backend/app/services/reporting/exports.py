from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime, timezone
from decimal import Decimal
from unicodedata import category
from uuid import UUID
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.drawing.image import Image as SpreadsheetImage
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    KeepTogether,
    Paragraph,
    PageBreak,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


_REPORT_TITLES = {
    "assessment": "Assessment",
    "attendance": "Attendance",
    "classes": "Class Monitoring",
    "delivery": "Delivery",
    "engagement": "Engagement",
    "evidence": "Session Evidence",
    "monthly_management": "Monthly Management",
    "para_teachers": "Para-Teacher Monitoring",
    "schools": "School Monitoring",
    "sessions": "Teaching Sessions",
    "students": "Student Monitoring",
    "tlm": "Teaching-Learning Materials",
}

_COLUMN_LABELS = {
    "aggregate_marks": "Marks",
    "assessment": "Assessment",
    "assessment_date": "Assessment date",
    "absent_record_count": "Absent records",
    "absent_students": "Absent students",
    "assessment_type": "Assessment type",
    "attendance_percentage": "Attendance (%)",
    "average_engagement": "Average engagement score",
    "average_baseline_percentage": "Baseline average (%)",
    "average_endline_percentage": "Endline average (%)",
    "average_percentage": "Average score (%)",
    "average_percentage_point_change": "Average change (pp)",
    "baseline_average_percentage": "Baseline average (%)",
    "class_level": "Class",
    "completion_percentage": "Session completion (%)",
    "created_at": "Evidence date",
    "duration_minutes": "Duration (minutes)",
    "eligible_record_count": "Eligible records",
    "is_absent": "Attendance status",
    "maximum_marks": "Maximum marks",
    "participation_percentage": "Participation (%)",
    "percentage": "Score (%)",
    "percentage_point_change": "Score change (pp)",
    "photo_attached": "Photo attached",
    "school_name": "School",
    "session_date": "Session date",
    "status": "Status",
    "student_name": "Student",
    "student_business_id": "Student code",
    "student_code": "Student code",
    "valid_submitted_results": "Students assessed",
    "school_code": "School code",
    "active_students": "Active students",
    "class_divisions": "Class divisions",
    "para_teachers": "Para-teachers",
    "total_sessions": "Total sessions",
    "planned_sessions": "Planned sessions",
    "upcoming_sessions": "Upcoming sessions",
    "in_progress_sessions": "In-progress sessions",
    "completed_sessions": "Completed sessions",
    "cancelled_sessions": "Cancelled sessions",
    "teaching_hours": "Teaching hours",
    "average_completed_duration_minutes": "Average completed duration (minutes)",
    "completed_duration_minutes": "Completed duration (minutes)",
    "scored_session_count": "Scored sessions",
    "session_count": "Sessions",
    "missing_engagement_count": "Missing engagement",
    "engagement_score_counts": "Engagement score counts",
    "engagement_distribution": "Engagement score distribution",
    "sessions_with_tlm": "Sessions with TLM",
    "missing_tlm_sessions": "Sessions missing TLM",
    "photo_status": "Photo status",
    "explicit_na_sessions": "TLM marked not applicable",
    "distinct_tlms_used": "Distinct TLMs used",
    "sessions_with_tlm_evidence": "Sessions with TLM evidence",
    "usage_coverage_percentage": "TLM usage coverage (%)",
    "recording_completeness_percentage": "TLM recording completeness (%)",
    "eligible_sessions": "Eligible sessions",
    "eligible_completed_sessions": "Eligible completed sessions",
    "sessions_with_evidence": "Sessions with evidence",
    "completeness_percentage": "Evidence completeness (%)",
    "classroom_observations": "Classroom observations",
    "classroom_reports_complete": "Classroom reports complete",
    "classroom_reports_pending": "Classroom reports pending",
    "stem_inspections": "STEM inspections",
    "stem_reports_complete": "STEM reports complete",
    "stem_reports_pending": "STEM reports pending",
    "assessment_name": "Assessment",
    "baseline_assessment": "Baseline assessment",
    "baseline_status": "Baseline status",
    "baseline_date": "Baseline date",
    "baseline_students_assessed": "Baseline students assessed",
    "baseline_average_percentage": "Baseline average (%)",
    "endline_assessment": "Endline assessment",
    "endline_status": "Endline status",
    "endline_date": "Endline date",
    "endline_students_assessed": "Endline students assessed",
    "endline_average_percentage": "Endline average (%)",
    "latest_assessment": "Latest assessment",
    "latest_assessment_type": "Latest assessment type",
    "latest_status": "Latest assessment status",
    "latest_date": "Latest assessment date",
    "latest_average_percentage": "Latest average (%)",
    "percentage_point_change": "Score change (pp)",
    "present_record_count": "Present records",
    "absent_record_count": "Absent records",
    "assessment_baseline_percentage": "Baseline score (%)",
    "assessment_endline_percentage": "Endline score (%)",
    "assessment_latest_percentage": "Latest score (%)",
    "assessment_status": "Assessment status",
    "average_marks": "Average marks",
    "attention_items": "Follow-up items",
    "definition": "Definition",
    "division": "Division",
    "error_rows": "Import errors",
    "imported_rows": "Import rows",
    "mapped_rows": "Mapped rows",
    "measure": "Metric",
    "missing_import_students": "Missing import students",
    "observation": "Analysis",
    "unmatched_student_rows": "Unmatched student rows",
    "unresolved_warning_rows": "Unresolved warnings",
    "warning_rows": "Import warnings",
    "value": "Value",
    "valid_results": "Valid results",
    "evidence_completeness_percentage": "Evidence completeness (%)",
    "stem_inspections": "STEM inspections",
}
for _score in range(1, 11):
    _COLUMN_LABELS[f"score_{_score}_sessions"] = f"Score {_score} sessions"

_INTERNAL_KEYS = {"id", "storage_key"}
_PUBLIC_ID_KEYS = {"student_business_id"}


def _stable_cell_value(value):
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return value


def _is_internal_key(key: str) -> bool:
    return key in _INTERNAL_KEYS or (
        key.endswith("_id") and key not in _PUBLIC_ID_KEYS
    )


def _public_value(value):
    if isinstance(value, dict):
        return {
            key: _public_value(item)
            for key, item in value.items()
            if not _is_internal_key(str(key))
        }
    if isinstance(value, (list, tuple)):
        return [_public_value(item) for item in value]
    return value


def _nested_value(row: dict, parent: str, key: str):
    nested = row.get(parent)
    return nested.get(key) if isinstance(nested, dict) else None


def _monitoring_row(report_type: str, row: dict) -> dict:
    result = {}

    identity_keys = (
        "school_code", "school_name", "class_level", "division", "status",
        "para_teacher_code", "para_teacher_name",
        "active_students", "para_teachers", "student_code", "student_name",
    )
    for key in identity_keys:
        if row.get(key) is not None:
            result[key] = row[key]

    if report_type == "students":
        attendance = row.get("attendance") or {}
        for key in (
            "eligible_record_count", "present_record_count",
            "absent_record_count", "attendance_percentage",
        ):
            result[key] = attendance.get(key)
        assessment = row.get("assessment") or {}
        for assessment_type in ("baseline", "endline", "latest"):
            record = assessment.get(assessment_type) or {}
            result[f"assessment_{assessment_type}_percentage"] = record.get(
                "percentage"
            )
        result["percentage_point_change"] = assessment.get(
            "percentage_point_change"
        )
        return result

    if report_type == "para_teachers":
        for key in (
            "total_sessions", "planned_sessions", "upcoming_sessions",
            "in_progress_sessions", "completed_sessions", "cancelled_sessions",
            "completed_duration_minutes", "teaching_hours",
            "average_completed_duration_minutes", "completion_percentage",
        ):
            result[key] = row.get(key)
        parent_fields = {
            "engagement": (
                "average_engagement", "session_count", "scored_session_count",
                "missing_engagement_count",
            ),
            "tlm": (
                "eligible_sessions", "sessions_with_tlm", "explicit_na_sessions",
                "missing_tlm_sessions", "distinct_tlms_used",
                "sessions_with_tlm_evidence", "usage_coverage_percentage",
                "recording_completeness_percentage",
            ),
            "observations": (
                "classroom_observations", "classroom_reports_complete",
                "classroom_reports_pending", "stem_inspections",
                "stem_reports_complete", "stem_reports_pending",
            ),
        }
        for parent, keys in parent_fields.items():
            for key in keys:
                result[key] = _nested_value(row, parent, key)
        engagement = row.get("engagement") or {}
        distribution = engagement.get("distribution")
        if isinstance(distribution, dict):
            result["engagement_score_counts"] = _distribution_text(distribution)
        return result

    if report_type in {"schools", "classes"}:
        if report_type == "schools":
            result["active_students"] = row.get("active_students")
            result["class_divisions"] = row.get("class_divisions")
            result["para_teachers"] = row.get("para_teachers")

        for parent, keys in {
            "delivery": (
                "total_sessions", "planned_sessions", "upcoming_sessions",
                "in_progress_sessions", "completed_sessions", "cancelled_sessions",
                "completed_duration_minutes", "teaching_hours",
                "average_completed_duration_minutes", "completion_percentage",
            ),
            "attendance": (
                "eligible_record_count", "present_record_count",
                "absent_record_count", "attendance_percentage",
            ),
            "engagement": (
                "session_count", "scored_session_count",
                "missing_engagement_count", "average_engagement",
            ),
            "tlm": (
                "eligible_sessions", "sessions_with_tlm", "explicit_na_sessions",
                "missing_tlm_sessions", "distinct_tlms_used",
                "sessions_with_tlm_evidence", "usage_coverage_percentage",
                "recording_completeness_percentage",
            ),
            "evidence": (
                "eligible_completed_sessions", "sessions_with_evidence",
                "completeness_percentage",
            ),
            "observations": (
                "classroom_observations", "classroom_reports_complete",
                "classroom_reports_pending", "stem_inspections",
                "stem_reports_complete", "stem_reports_pending",
            ),
        }.items():
            for key in keys:
                result[key] = _nested_value(row, parent, key)

        engagement = row.get("engagement") or {}
        distribution = engagement.get("distribution")
        if isinstance(distribution, dict):
            result["engagement_score_counts"] = _distribution_text(distribution)

        assessment = row.get("assessment") or {}
        for phase in ("baseline", "endline", "latest"):
            record = assessment.get(phase) or {}
            if phase == "latest":
                result["latest_assessment"] = record.get("name")
                result["latest_assessment_type"] = record.get("assessment_type")
                result["latest_status"] = record.get("status")
                result["latest_date"] = record.get("assessment_date")
                result["latest_average_percentage"] = record.get(
                    "average_percentage"
                )
            else:
                result[f"{phase}_assessment"] = record.get("name")
                result[f"{phase}_status"] = record.get("status")
                result[f"{phase}_date"] = record.get("assessment_date")
                result[f"{phase}_students_assessed"] = record.get(
                    "valid_submitted_results", record.get("result_count")
                )
                result[f"{phase}_average_percentage"] = record.get(
                    "average_percentage"
                )

        attention = row.get("attention")
        if isinstance(attention, list):
            result["attention_items"] = "; ".join(
                _attention_text(item) for item in attention
            ) or "None"
        trend = row.get("delivery_trend")
        if isinstance(trend, list):
            result["delivery_trend"] = "; ".join(
                _trend_text(item) for item in trend if isinstance(item, dict)
            )
        return result

    return row


def _report_row(report_type: str, row: dict) -> dict:
    if report_type in {"schools", "classes", "students", "para_teachers"}:
        return _monitoring_row(report_type, row)
    if report_type == "engagement":
        result = {
            key: value
            for key, value in row.items()
            if not _is_internal_key(str(key))
            and not isinstance(value, (dict, list, tuple))
        }
        distribution = row.get("distribution")
        if isinstance(distribution, dict):
            for score in range(1, 11):
                result[f"score_{score}_sessions"] = distribution.get(
                    str(score), 0
                )
        return result
    return row


def _distribution_text(distribution: dict) -> str:
    return "; ".join(
        f"{score}: {count}"
        for score, count in sorted(
            distribution.items(), key=lambda item: int(item[0])
        )
        if count
    ) or "No scored sessions"


def _attention_text(item: dict) -> str:
    label = str(item.get("code", "Follow-up")).replace("_", " ").title()
    count = item.get("count")
    return f"{label} ({count})" if count is not None else label


def _trend_text(item: dict) -> str:
    month = item.get("month")
    if isinstance(month, datetime):
        month = month.strftime("%b %Y")
    elif month:
        month = str(month)[:7]
    return (
        f"{month}: {item.get('session_count', 0)} sessions, "
        f"{item.get('completed_sessions', 0)} completed"
    )


def _public_rows(
    rows: list[dict],
    report_type: str | None = None,
) -> tuple[list[str], list[dict]]:
    cleaned = []
    for row in rows:
        if report_type is not None:
            row = _report_row(report_type, row)
        clean_row = {}
        for key, value in row.items():
            if _is_internal_key(str(key)):
                continue
            if isinstance(value, (dict, list, tuple)):
                continue
            public_value = _public_value(value)
            if key == "status" or key.endswith("_status"):
                public_value = _display_value(public_value, "status")
            elif key == "is_absent":
                public_value = "Absent" if public_value else "Present"
            clean_row[key] = public_value
        if clean_row:
            cleaned.append(clean_row)
    columns = list(dict.fromkeys(key for row in cleaned for key in row))
    return columns, cleaned


def _column_label(column: str) -> str:
    if column in _COLUMN_LABELS:
        return _COLUMN_LABELS[column]
    return column.replace("_", " ").strip().title()


def _display_value(value, column: str | None = None) -> str:
    value = _stable_cell_value(value)
    if isinstance(value, bool):
        if column == "is_absent":
            return "Absent" if value else "Present"
        return "Yes" if value else "No"
    if isinstance(value, (datetime, date)):
        return value.strftime("%d %b %Y")
    if value is None:
        return "—"
    if column == "status":
        return {
            "DRAFT": "Draft",
            "READY_FOR_SUBMISSION": "In progress - ready for submission",
            "SUBMITTED": "Submitted",
        }.get(str(value), str(value).replace("_", " ").title())
    return str(value)


def _metadata_rows(report_metadata: dict) -> list[tuple[str, object]]:
    return [
        ("Project", report_metadata.get("project_name", "Project Vigyan")),
        ("Report", report_metadata.get("report_title")),
        ("Reporting period", report_metadata.get("reporting_period")),
        ("Academic year", report_metadata.get("academic_year")),
        ("School", report_metadata.get("school")),
        ("Class / division", report_metadata.get("class_division")),
        ("Para-Teacher", report_metadata.get("para_teacher")),
        ("Grouped by", report_metadata.get("group_by")),
        ("Date range", report_metadata.get("date_range")),
        ("Generated", report_metadata.get("generated_at")),
    ]


def _summary_items(summary: dict | None) -> list[tuple[str, object]]:
    if not summary:
        return []
    return [
        (
            str(label),
            _display_value(value, "status")
            if "status" in str(label).lower()
            else value,
        )
        for label, value in summary.items()
        if label not in {"score_distribution", "charts"}
    ]


def _number(row: dict, key: str, parent: str | None = None) -> float | None:
    value = _nested_value(row, parent, key) if parent else row.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return None
    return float(value)


def _total(rows: list[dict], key: str, parent: str | None = None) -> float:
    return sum(
        value
        for row in rows
        if (value := _number(row, key, parent)) is not None
    )


def _percentage(numerator: float, denominator: float) -> float | None:
    return round(numerator / denominator * 100, 2) if denominator else None


def _chart(
    title: str,
    categories: list[str],
    values: list[float],
    series_label: str,
) -> dict | None:
    if not categories or len(categories) != len(values) or not any(values):
        return None
    return {
        "title": title,
        "categories": categories,
        "values": values,
        "series_label": series_label,
    }


def _entity_chart(
    rows: list[dict],
    report_type: str,
    *,
    title: str,
    value_key: str,
    parent: str | None = None,
) -> dict | None:
    labels = []
    values = []
    for row in rows:
        value = _number(row, value_key, parent)
        if value is None:
            continue
        if report_type == "schools":
            label = row.get("school_code") or row.get("school_name")
        elif report_type == "para_teachers":
            label = row.get("para_teacher_code") or row.get("para_teacher_name")
        else:
            label = " ".join(
                str(part)
                for part in (
                    row.get("school_code"),
                    f"Class {row['class_level']}" if row.get("class_level") is not None else None,
                    row.get("division"),
                )
                if part not in (None, "")
            )
        if label:
            labels.append(str(label))
            values.append(value)
    ranked = sorted(zip(labels, values), key=lambda item: (-item[1], item[0]))[:12]
    return _chart(
        title,
        [label for label, _value in ranked],
        [value for _label, value in ranked],
        value_key.replace("_", " ").title(),
    )


def build_report_summary(report_type: str, rows: list[dict]) -> dict:
    """Create concise, report-specific totals and chart data from report rows."""
    summary: dict = {"Records included": len(rows)}
    charts = []

    if report_type in {"delivery", "sessions"}:
        status_fields = (
            ("Planned", "planned_sessions", "PLANNED"),
            ("In progress", "in_progress_sessions", "IN_PROGRESS"),
            ("Completed", "completed_sessions", "COMPLETED"),
            ("Cancelled", "cancelled_sessions", "CANCELLED"),
        )
        if any("status" in row for row in rows):
            status_counts = {
                label: sum(row.get("status") == status for row in rows)
                for label, _key, status in status_fields
            }
        else:
            status_counts = {
                label: _total(rows, key)
                for label, key, _status in status_fields
            }
        total_sessions = sum(status_counts.values())
        completed = status_counts["Completed"]
        duration = _total(rows, "duration_minutes")
        if not duration:
            duration = _total(rows, "completed_duration_minutes")
        summary.update({
            "Total sessions": int(total_sessions),
            "Completed sessions": int(completed),
            "Completion rate (%)": _percentage(completed, total_sessions),
            "Teaching hours": round(duration / 60, 2),
        })
        if any(status_counts.values()):
            summary["Interpretation"] = (
                f"{int(completed)} of {int(total_sessions)} sessions are completed"
                + (
                    f"; {int(status_counts['In progress'])} are currently in progress."
                    if status_counts["In progress"]
                    else "."
                )
            )
        chart = _chart(
            "Session status",
            list(status_counts),
            list(status_counts.values()),
            "Sessions",
        )
        if chart:
            charts.append(chart)

    elif report_type == "attendance":
        eligible = _total(rows, "eligible_record_count")
        present = _total(rows, "present_record_count")
        absent = _total(rows, "absent_record_count")
        summary.update({
            "Eligible attendance records": int(eligible),
            "Present records": int(present),
            "Absent records": int(absent),
            "Attendance (%)": _percentage(present, eligible),
        })
        if eligible:
            summary["Interpretation"] = (
                f"{_percentage(present, eligible)}% attendance across "
                f"{int(eligible)} eligible records."
            )
        chart = _chart(
            "Attendance records",
            ["Present", "Absent"],
            [present, absent],
            "Records",
        )
        if chart:
            charts.append(chart)

    elif report_type == "engagement":
        sessions = _total(rows, "session_count")
        scored = _total(rows, "scored_session_count")
        missing = _total(rows, "missing_engagement_count")
        score_sum = 0.0
        for row in rows:
            average = _number(row, "average_engagement")
            count = _number(row, "scored_session_count") or 0
            if average is not None:
                score_sum += average * count
        summary.update({
            "Sessions": int(sessions),
            "Scored sessions": int(scored),
            "Sessions missing an engagement score": int(missing),
            "Average engagement score": (
                round(score_sum / scored, 2)
                if scored
                else None
            ),
        })
        if scored:
            summary["Interpretation"] = (
                f"Engagement was scored for {int(scored)} of "
                f"{int(sessions)} sessions."
            )
        distribution = {
            str(score): _total(rows, f"score_{score}_sessions")
            for score in range(1, 11)
        }
        if not any(distribution.values()):
            for row in rows:
                row_distribution = row.get("distribution")
                if isinstance(row_distribution, dict):
                    for score in distribution:
                        distribution[score] += float(
                            row_distribution.get(score, 0) or 0
                        )
        chart = _chart(
            "Engagement score distribution",
            list(distribution),
            list(distribution.values()),
            "Sessions",
        )
        if chart:
            charts.append(chart)

    elif report_type == "tlm":
        eligible = _total(rows, "eligible_sessions")
        used = _total(rows, "sessions_with_tlm")
        not_applicable = _total(rows, "explicit_na_sessions")
        missing = _total(rows, "missing_tlm_sessions")
        summary.update({
            "Eligible sessions": int(eligible),
            "Sessions with TLM recorded": int(used),
            "TLM marked not applicable": int(not_applicable),
            "Sessions missing TLM records": int(missing),
            "TLM usage coverage (%)": _percentage(used, eligible),
            "Recording completeness (%)": _percentage(
                used + not_applicable,
                eligible,
            ),
        })
        if eligible:
            summary["Interpretation"] = (
                f"TLM use was recorded for {int(used)} of "
                f"{int(eligible)} eligible sessions."
            )
        chart = _chart(
            "TLM recording",
            ["TLM recorded", "Not applicable", "Missing record"],
            [used, not_applicable, missing],
            "Sessions",
        )
        if chart:
            charts.append(chart)

    elif report_type == "evidence":
        attached = sum(row.get("photo_attached") is True for row in rows)
        unavailable = sum(row.get("photo_status") == "Unavailable" for row in rows)
        summary.update({
            "Evidence records": len(rows),
            "Photos attached": attached,
            "Photos unavailable": unavailable,
        })
        if rows:
            summary["Interpretation"] = (
                f"{attached} of {len(rows)} evidence records have an attached photo."
            )
        chart = _chart(
            "Evidence photo availability",
            ["Attached", "Unavailable", "Not attached"],
            [
                attached,
                unavailable,
                max(len(rows) - attached - unavailable, 0),
            ],
            "Evidence records",
        )
        if chart:
            charts.append(chart)

    elif report_type in {"schools", "classes", "para_teachers"}:
        entity_label = {
            "schools": "Schools",
            "classes": "Class divisions",
            "para_teachers": "Para-teacher assignments",
        }[report_type]
        completed = _total(rows, "completed_sessions", "delivery")
        total = _total(rows, "total_sessions", "delivery")
        eligible = _total(rows, "eligible_record_count", "attendance")
        present = _total(rows, "present_record_count", "attendance")
        summary[entity_label] = len(rows)
        if report_type in {"schools", "classes"}:
            summary["Active students"] = int(_total(rows, "active_students"))
        summary.update({
            "Completed sessions": int(completed),
            "Session completion (%)": _percentage(completed, total),
            "Attendance (%)": _percentage(present, eligible),
            "Evidence completeness (%)": _percentage(
                _total(rows, "sessions_with_evidence", "evidence"),
                _total(rows, "eligible_completed_sessions", "evidence"),
            ),
        })
        chart = _entity_chart(
            rows,
            report_type,
            title="Completed sessions by school" if report_type == "schools"
            else "Completed sessions by class" if report_type == "classes"
            else "Completed sessions by para-teacher",
            value_key="completed_sessions",
            parent="delivery",
        )
        if chart:
            charts.append(chart)
        if report_type == "para_teachers":
            secondary_chart = _entity_chart(
                rows,
                report_type,
                title="Average engagement by para-teacher",
                value_key="average_engagement",
                parent="engagement",
            )
        else:
            secondary_chart = _entity_chart(
                rows,
                report_type,
                title="Attendance rate by reporting unit",
                value_key="attendance_percentage",
                parent="attendance",
            )
        if secondary_chart:
            charts.append(secondary_chart)
        if completed or total:
            summary["Interpretation"] = (
                f"{int(completed)} of {int(total)} reported sessions are completed "
                f"across {len(rows)} reporting units."
            )

    elif report_type == "students":
        eligible = _total(rows, "eligible_record_count")
        present = _total(rows, "present_record_count")
        score_values = [
            value for row in rows
            if (value := _number(row, "assessment_latest_percentage")) is not None
        ]
        summary.update({
            "Students": len(rows),
            "Attendance (%)": _percentage(present, eligible),
            "Students with a latest assessment score": len(score_values),
            "Average latest assessment score (%)": (
                round(sum(score_values) / len(score_values), 2)
                if score_values else None
            ),
        })
        score_bands = {
            "0-39%": 0,
            "40-59%": 0,
            "60-79%": 0,
            "80-100%": 0,
        }
        for score in score_values:
            band = (
                "0-39%" if score < 40 else
                "40-59%" if score < 60 else
                "60-79%" if score < 80 else
                "80-100%"
            )
            score_bands[band] += 1
        chart = _chart(
            "Latest assessment score distribution",
            list(score_bands),
            list(score_bands.values()),
            "Students",
        )
        if chart:
            charts.append(chart)
        if eligible:
            summary["Interpretation"] = (
                f"Attendance reflects {int(eligible)} eligible student-session "
                "records; assessment averages include students with a recorded "
                "latest score only."
            )

    if charts:
        summary["charts"] = charts
    return summary


def build_monthly_management_export(report: dict) -> tuple[dict, list[dict], list[dict]]:
    attendance = report.get("attendance") or {}
    delivery_items = report.get("delivery", {}).get("items", [])
    engagement_items = report.get("engagement", {}).get("items", [])
    tlm_items = report.get("tlm", {}).get("items", [])
    school_items = report.get("schools", {}).get("items", [])
    assessment_events = report.get("assessments", {}).get("events", [])
    evidence = report.get("evidence") or {}

    total_sessions = _total(delivery_items, "total_sessions")
    completed_sessions = _total(delivery_items, "completed_sessions")
    planned_sessions = _total(delivery_items, "planned_sessions")
    in_progress_sessions = _total(delivery_items, "in_progress_sessions")
    cancelled_sessions = _total(delivery_items, "cancelled_sessions")
    eligible_attendance = _number(attendance, "eligible_record_count") or 0
    present_attendance = _number(attendance, "present_record_count") or 0
    absent_attendance = _number(attendance, "absent_record_count") or 0
    attendance_percentage = _number(attendance, "attendance_percentage")
    scored_sessions = _total(engagement_items, "scored_session_count")
    engagement_score_sum = 0.0
    engagement_scored_with_average = 0.0
    for item in engagement_items:
        average = _number(item, "average_engagement")
        count = _number(item, "scored_session_count") or 0
        if average is not None:
            engagement_score_sum += average * count
            engagement_scored_with_average += count
    average_engagement = (
        round(engagement_score_sum / engagement_scored_with_average, 2)
        if engagement_scored_with_average
        else None
    )
    missing_engagement = _total(
        engagement_items,
        "missing_engagement_count",
    )
    eligible_tlm = _total(tlm_items, "eligible_sessions")
    recorded_tlm = _total(tlm_items, "sessions_with_tlm")
    explicit_na_tlm = _total(tlm_items, "explicit_na_sessions")
    missing_tlm = _total(tlm_items, "missing_tlm_sessions")
    eligible_evidence = _number(evidence, "eligible_completed_sessions") or 0
    sessions_with_evidence = _number(evidence, "sessions_with_evidence") or 0
    evidence_missing = max(eligible_evidence - sessions_with_evidence, 0)
    evidence_coverage = _percentage(sessions_with_evidence, eligible_evidence)
    tlm_completeness = _percentage(
        recorded_tlm + explicit_na_tlm,
        eligible_tlm,
    )

    valid_assessments = _total(
        assessment_events,
        "valid_submitted_results",
    )
    assessment_score_sum = 0.0
    assessment_results_with_average = 0.0
    for item in assessment_events:
        average = _number(item, "average_percentage")
        count = _number(item, "valid_submitted_results") or 0
        if average is not None:
            assessment_score_sum += average * count
            assessment_results_with_average += count
    average_assessment_score = (
        round(assessment_score_sum / assessment_results_with_average, 2)
        if assessment_results_with_average
        else None
    )
    submitted_assessments = sum(
        str(item.get("status", "")).upper() == "SUBMITTED"
        for item in assessment_events
    )
    in_progress_assessments = sum(
        str(item.get("status", "")).upper()
        in {"DRAFT", "READY_FOR_SUBMISSION"}
        for item in assessment_events
    )
    import_warnings = _total(assessment_events, "warning_rows")
    import_errors = _total(assessment_events, "error_rows")
    unresolved_warnings = _total(
        assessment_events,
        "unresolved_warning_rows",
    )
    missing_import_students = _total(
        assessment_events,
        "missing_import_students",
    )
    unmatched_student_rows = _total(
        assessment_events,
        "unmatched_student_rows",
    )

    summary = {
        "Reporting month": datetime(
            report.get("period", {}).get("year"),
            report.get("period", {}).get("month"),
            1,
        ).strftime("%B %Y"),
        "Attendance (%)": attendance_percentage,
        "Eligible attendance records": int(eligible_attendance),
        "Present records": int(present_attendance),
        "Absent records": int(absent_attendance),
        "Sessions completed": int(completed_sessions),
        "Total sessions": int(total_sessions),
        "Session completion (%)": _percentage(
            completed_sessions,
            total_sessions,
        ),
        "Planned sessions": int(planned_sessions),
        "In-progress sessions": int(in_progress_sessions),
        "Cancelled sessions": int(cancelled_sessions),
        "Teaching hours": round(
            _total(delivery_items, "teaching_hours"),
            2,
        ),
        "Average engagement score": average_engagement,
        "Scored engagement sessions": int(scored_sessions),
        "Sessions missing engagement scores": int(missing_engagement),
        "TLM recording completeness (%)": tlm_completeness,
        "Sessions with TLM recorded": int(recorded_tlm),
        "TLM marked not applicable": int(explicit_na_tlm),
        "Sessions missing TLM records": int(missing_tlm),
        "Evidence completeness (%)": evidence_coverage,
        "Sessions with evidence": int(sessions_with_evidence),
        "Eligible completed sessions": int(eligible_evidence),
        "Completed sessions missing evidence": int(evidence_missing),
        "Assessment events": len(assessment_events),
        "Submitted assessments": int(submitted_assessments),
        "Assessments in progress": int(in_progress_assessments),
        "Students with valid assessment results": int(valid_assessments),
        "Average assessment score (%)": average_assessment_score,
        "Assessment import warnings": int(import_warnings),
        "Assessment import errors": int(import_errors),
        "Unresolved import warnings": int(unresolved_warnings),
        "Missing import students": int(missing_import_students),
        "Unmatched student rows": int(unmatched_student_rows),
        "Schools included": len(school_items),
    }

    observations = []
    if eligible_attendance and attendance_percentage is not None:
        observations.append(
            f"Attendance was {attendance_percentage}% across "
            f"{int(eligible_attendance)} eligible attendance records; "
            f"{int(absent_attendance)} records were absent."
        )
    elif eligible_attendance:
        observations.append(
            f"Attendance percentage was unavailable for "
            f"{int(eligible_attendance)} eligible attendance records."
        )
    else:
        observations.append(
            "Attendance could not be calculated because there were no "
            "eligible attendance records."
        )
    if total_sessions:
        observations.append(
            f"{int(completed_sessions)} of {int(total_sessions)} sessions "
            f"were completed; {int(planned_sessions)} were planned, "
            f"{int(in_progress_sessions)} were in progress, and "
            f"{int(cancelled_sessions)} were cancelled."
        )
    else:
        observations.append("No sessions were recorded for the selected month.")
    if scored_sessions:
        observations.append(
            f"Average engagement was {average_engagement} across "
            f"{int(scored_sessions)} scored sessions; "
            f"{int(missing_engagement)} session scores were not recorded."
        )
    else:
        observations.append("No engagement scores were recorded.")
    if eligible_tlm:
        observations.append(
            f"TLM records were complete for {tlm_completeness}% of "
            f"{int(eligible_tlm)} eligible sessions; "
            f"{int(missing_tlm)} sessions have no TLM record."
        )
    else:
        observations.append(
            "TLM completeness is unavailable because there were no eligible "
            "sessions."
        )
    if eligible_evidence:
        observations.append(
            f"Evidence is available for {int(sessions_with_evidence)} of "
            f"{int(eligible_evidence)} eligible completed sessions "
            f"({evidence_coverage}%); {int(evidence_missing)} lack evidence."
        )
    else:
        observations.append(
            "Evidence completeness is unavailable because there were no "
            "eligible completed sessions."
        )
    if assessment_events:
        observations.append(
            f"{submitted_assessments} of {len(assessment_events)} assessment "
            f"events were submitted and {in_progress_assessments} remain in "
            "progress. Imports include "
            f"{int(import_warnings)} warnings and {int(import_errors)} errors; "
            f"{int(unresolved_warnings)} warnings remain unresolved."
        )
    else:
        observations.append(
            "No assessment events were recorded in the selected month."
        )
    summary["Observations"] = "\n".join(observations)

    charts = []
    session_status_chart = _chart(
        "Session status",
        ["Planned", "In progress", "Completed", "Cancelled"],
        [
            planned_sessions,
            in_progress_sessions,
            completed_sessions,
            cancelled_sessions,
        ],
        "Sessions",
    )
    if session_status_chart:
        charts.append(session_status_chart)
    attendance_chart = _chart(
        "Attendance records",
        ["Present", "Absent"],
        [present_attendance, absent_attendance],
        "Records",
    )
    if attendance_chart:
        charts.append(attendance_chart)

    engagement_distribution = {str(score): 0.0 for score in range(1, 11)}
    for item in engagement_items:
        distribution = item.get("distribution")
        if isinstance(distribution, dict):
            for score in engagement_distribution:
                engagement_distribution[score] += float(
                    distribution.get(score, 0) or 0
                )
    engagement_chart = _chart(
        "Engagement score distribution",
        list(engagement_distribution),
        list(engagement_distribution.values()),
        "Sessions",
    )
    if engagement_chart:
        charts.append(engagement_chart)

    tlm_chart = _chart(
        "TLM recording",
        ["TLM recorded", "Not applicable", "Missing record"],
        [recorded_tlm, explicit_na_tlm, missing_tlm],
        "Sessions",
    )
    if tlm_chart:
        charts.append(tlm_chart)

    school_labels = []
    school_completion = []
    school_attendance = []
    school_evidence = []
    for item in school_items:
        school_label = item.get("school_code") or item.get("school_name")
        if not school_label:
            continue
        delivery = item.get("delivery") or {}
        school_attendance_data = item.get("attendance") or {}
        school_evidence_data = item.get("evidence") or {}
        completion = _number(delivery, "completion_percentage")
        if completion is None:
            completion = _percentage(
                _number(delivery, "completed_sessions") or 0,
                _number(delivery, "total_sessions") or 0,
            )
        school_attendance_value = _number(
            school_attendance_data,
            "attendance_percentage",
        )
        school_evidence_value = _number(
            school_evidence_data,
            "completeness_percentage",
        )
        school_labels.append(str(school_label))
        school_completion.append(completion)
        school_attendance.append(school_attendance_value)
        school_evidence.append(school_evidence_value)
    for title, values, label in (
        ("School session completion", school_completion, "Completion (%)"),
        ("School attendance", school_attendance, "Attendance (%)"),
        ("School evidence completeness", school_evidence, "Completeness (%)"),
    ):
        chart_points = [
            (name, value)
            for name, value in zip(school_labels, values)
            if value is not None
        ]
        chart_points.sort(key=lambda point: (-point[1], point[0]))
        if chart_points:
            chart = _chart(
                title,
                [point[0] for point in chart_points[:12]],
                [point[1] for point in chart_points[:12]],
                label,
            )
            if chart:
                charts.append(chart)

    assessment_points = [
        (str(item.get("name") or item.get("assessment_type") or "Assessment"),
         _number(item, "average_percentage"))
        for item in assessment_events
    ]
    assessment_points = [
        point for point in assessment_points if point[1] is not None
    ]
    if assessment_points:
        chart = _chart(
            "Assessment event average score",
            [point[0] for point in assessment_points],
            [point[1] for point in assessment_points],
            "Average score (%)",
        )
        if chart:
            charts.append(chart)
    summary["charts"] = charts

    overview_rows = [
        {"measure": label, "value": value}
        for label, value in summary.items()
        if label not in {"charts", "Observations"}
    ]
    overview_rows.extend(
        {"measure": "Analysis", "value": observation}
        for observation in observations
    )

    schools_by_id = {
        item.get("school_id"): item
        for item in school_items
        if item.get("school_id") is not None
    }
    school_rows = []
    for item in school_items:
        delivery = item.get("delivery") or {}
        school_attendance_data = item.get("attendance") or {}
        school_evidence_data = item.get("evidence") or {}
        observations_data = item.get("observations") or {}
        school_rows.append({
            "school_code": item.get("school_code"),
            "school_name": item.get("school_name"),
            "active_students": item.get("active_students"),
            "class_divisions": item.get("class_divisions"),
            "total_sessions": delivery.get("total_sessions"),
            "completed_sessions": delivery.get("completed_sessions"),
            "completion_percentage": delivery.get("completion_percentage"),
            "attendance_percentage": school_attendance_data.get(
                "attendance_percentage"
            ),
            "present_record_count": school_attendance_data.get(
                "present_record_count"
            ),
            "eligible_record_count": school_attendance_data.get(
                "eligible_record_count"
            ),
            "sessions_with_evidence": school_evidence_data.get(
                "sessions_with_evidence"
            ),
            "eligible_completed_sessions": school_evidence_data.get(
                "eligible_completed_sessions"
            ),
            "evidence_completeness_percentage": school_evidence_data.get(
                "completeness_percentage"
            ),
            "classroom_observations": observations_data.get(
                "classroom_observations"
            ),
            "classroom_reports_pending": observations_data.get(
                "classroom_reports_pending"
            ),
            "classroom_reports_complete": observations_data.get(
                "classroom_reports_complete"
            ),
            "stem_inspections": observations_data.get("stem_inspections"),
            "stem_reports_pending": observations_data.get("stem_reports_pending"),
            "stem_reports_complete": observations_data.get("stem_reports_complete"),
        })

    assessment_rows = []
    for item in assessment_events:
        school = schools_by_id.get(item.get("school_id")) or {}
        assessment_rows.append({
            "assessment": item.get("name"),
            "school_code": school.get("school_code"),
            "school_name": school.get("school_name"),
            "class_level": item.get("class_level"),
            "assessment_date": item.get("assessment_date"),
            "assessment_type": item.get("assessment_type"),
            "status": item.get("status"),
            "valid_results": item.get("valid_submitted_results"),
            "absent_students": item.get("absent_students"),
            "average_marks": item.get("average_marks"),
            "maximum_marks": item.get("maximum_marks"),
            "average_percentage": item.get("average_percentage"),
            "participation_percentage": item.get("participation_percentage"),
            "imported_rows": item.get("imported_rows"),
            "mapped_rows": item.get("mapped_rows"),
            "warning_rows": item.get("warning_rows"),
            "error_rows": item.get("error_rows"),
            "unresolved_warning_rows": item.get("unresolved_warning_rows"),
            "missing_import_students": item.get("missing_import_students"),
            "unmatched_student_rows": item.get("unmatched_student_rows"),
        })

    definitions = [
        {
            "measure": "Attendance (%)",
            "definition": "Present attendance records divided by eligible attendance records. Unavailable when no records are eligible.",
        },
        {
            "measure": "Session completion (%)",
            "definition": "Completed sessions divided by all sessions in the selected period. Planned, in-progress, and cancelled sessions remain visible separately.",
        },
        {
            "measure": "Average engagement score",
            "definition": "Average across sessions with a recorded score only. Missing scores are not treated as zero.",
        },
        {
            "measure": "TLM recording completeness (%)",
            "definition": "Sessions with TLM recorded or explicitly marked not applicable divided by eligible sessions.",
        },
        {
            "measure": "Evidence completeness (%)",
            "definition": "Eligible completed sessions with session evidence divided by all eligible completed sessions.",
        },
        {
            "measure": "Average assessment score (%)",
            "definition": "Valid submitted results weighted by the number of results in each assessment. This is not a matched-student learning gain.",
        },
    ]
    sections = [
        {"title": "School breakdown", "rows": school_rows},
        {"title": "Assessment events", "rows": assessment_rows},
        {"title": "Metric definitions", "rows": definitions},
    ]
    return summary, overview_rows, sections


def _clean_section_rows(rows: list[dict]) -> tuple[list[str], list[dict]]:
    return _public_rows(rows)


def _summary_chart_specs(summary: dict | None) -> list[dict]:
    if not summary:
        return []
    charts = [
        chart
        for chart in summary.get("charts", [])
        if isinstance(chart, dict)
        and chart.get("categories")
        and chart.get("values")
    ]
    distribution = summary.get("score_distribution")
    if isinstance(distribution, dict) and distribution:
        charts.insert(0, {
            "title": "Assessment score distribution",
            "categories": list(distribution),
            "values": list(distribution.values()),
            "series_label": "Students",
        })
    return charts


def _csv_cell_value(value):
    value = _stable_cell_value(value)
    if isinstance(value, str):
        if isinstance(value, (dict, list)):
            value = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
        if _is_formula_like(value):
            return f"'{value}"
    return value


def _is_formula_like(value: str) -> bool:
    candidate = value
    while candidate and (
        candidate[0].isspace()
        or category(candidate[0]).startswith("C")
    ):
        candidate = candidate[1:]
    return candidate.startswith(("=", "+", "-", "@"))


def _append_xlsx_row(sheet, values) -> None:
    sheet.append([_stable_cell_value(value) for value in values])
    for cell in sheet[sheet.max_row]:
        if isinstance(cell.value, str) and _is_formula_like(cell.value):
            cell.data_type = "s"


def _style_xlsx_sheet(sheet, header_row: int | None = None) -> None:
    sheet.freeze_panes = f"A{(header_row or 1) + 1}"
    if header_row is not None:
        for cell in sheet[header_row]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="245A73")
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        if sheet.max_column:
            sheet.auto_filter.ref = (
                f"A{header_row}:{sheet.cell(header_row, sheet.max_column).coordinate}"
            )
    for column_cells in sheet.columns:
        column_letter = column_cells[0].column_letter
        width = max(
            (len(str(cell.value)) for cell in column_cells if cell.value is not None),
            default=10,
        )
        sheet.column_dimensions[column_letter].width = min(max(width + 2, 12), 42)


def _metadata_date_range(report_metadata: dict) -> str | None:
    filters = report_metadata.get("applied_filters") or {}
    start = filters.get("start_date")
    end = filters.get("end_date")
    if start and end:
        return f"{start} to {end}"
    return start or end


def metadata(
    report_type: str,
    generated_by: str,
    filters: dict,
) -> dict:
    del generated_by
    report_title = _REPORT_TITLES.get(
        report_type,
        report_type.replace("_", " ").title(),
    )
    return {
        "project_name": "Project Vigyan",
        "report_type": report_type,
        "report_title": f"{report_title} Report",
        "reporting_period": (
            filters.get("reporting_period")
            or filters.get("assessment")
            or "Selected reporting scope"
        ),
        "academic_year": filters.get("academic_year"),
        "school": filters.get("school"),
        "class_division": filters.get("class_division"),
        "para_teacher": filters.get("para_teacher"),
        "group_by": filters.get("group_by"),
        "date_range": _metadata_date_range({"applied_filters": filters}),
        "generated_at": datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC"),
        "applied_filters": filters,
    }


def csv_bytes(
    report_type: str,
    rows: list[dict],
    report_metadata: dict,
    summary: dict | None = None,
) -> bytes:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([report_metadata.get("project_name", "Project Vigyan")])
    writer.writerow([report_metadata.get("report_title", "Report")])
    for label, value in _metadata_rows(report_metadata)[2:]:
        if value is not None:
            writer.writerow([label, _csv_cell_value(value)])
    if summary:
        writer.writerow([])
        writer.writerow(["Report summary"])
        for label, value in _summary_items(summary):
            writer.writerow([label, _csv_cell_value(value)])
        for chart in _summary_chart_specs(summary):
            writer.writerow([])
            writer.writerow([_csv_cell_value(chart.get("title", "Chart"))])
            writer.writerow([
                "Category",
                _csv_cell_value(chart.get("series_label", "Value")),
            ])
            writer.writerows(
                (_csv_cell_value(category), _csv_cell_value(value))
                for category, value in zip(
                    chart["categories"],
                    chart["values"],
                )
            )
    writer.writerow([])
    writer.writerow(["Report details"])
    columns, public_rows = _public_rows(rows, report_type)
    if not public_rows:
        writer.writerow(["No records available for the selected scope"])
    else:
        writer.writerow([_column_label(column) for column in columns])
        for row in public_rows:
            writer.writerow([
                _csv_cell_value(row.get(column))
                for column in columns
            ])
    return output.getvalue().encode("utf-8")


def xlsx_bytes(
    report_type: str,
    rows: list[dict],
    report_metadata: dict,
    summary: dict | None = None,
    sections: list[dict] | None = None,
    photos: list[dict] | None = None,
) -> bytes:
    workbook = Workbook()
    data_sheet = workbook.active
    data_sheet.title = (
        "Monthly overview"
        if report_type == "monthly_management"
        else "Data"
    )
    _append_xlsx_row(data_sheet, [report_metadata.get("project_name", "Project Vigyan")])
    _append_xlsx_row(data_sheet, [report_metadata.get("report_title")])
    _append_xlsx_row(data_sheet, [report_metadata.get("reporting_period")])
    data_sheet.append([])

    columns, public_rows = _public_rows(rows, report_type)
    if public_rows:
        header_row = data_sheet.max_row + 1
        _append_xlsx_row(data_sheet, [_column_label(column) for column in columns])
        for row in public_rows:
            _append_xlsx_row(data_sheet, [row.get(column) for column in columns])
        _style_xlsx_sheet(data_sheet, header_row)
        for column_index, column in enumerate(columns, start=1):
            if "percentage" in column or column.endswith("_rate"):
                for row_index in range(header_row + 1, data_sheet.max_row + 1):
                    data_sheet.cell(row_index, column_index).number_format = '0.00"%"'
    else:
        data_sheet.append(["No records available for the selected scope"])
        _style_xlsx_sheet(data_sheet)

    summary_sheet = workbook.create_sheet("Summary")
    _append_xlsx_row(summary_sheet, [report_metadata.get("project_name", "Project Vigyan")])
    _append_xlsx_row(summary_sheet, [report_metadata.get("report_title")])
    for label, value in _metadata_rows(report_metadata)[2:]:
        if value is not None:
            _append_xlsx_row(summary_sheet, [label, value])
    for label, value in _summary_items(summary):
        _append_xlsx_row(summary_sheet, [label, value])
    for chart_index, chart_data in enumerate(_summary_chart_specs(summary)):
        chart_header_row = summary_sheet.max_row + 2
        _append_xlsx_row(
            summary_sheet,
            ["Category", chart_data.get("series_label", "Value")],
        )
        for label, value in zip(
            chart_data["categories"],
            chart_data["values"],
        ):
            _append_xlsx_row(summary_sheet, [label, value])
        chart = BarChart()
        chart.type = "col"
        chart.style = 10
        chart.title = chart_data.get("title", "Report chart")
        chart.y_axis.title = chart_data.get("series_label", "Value")
        chart.x_axis.title = "Category"
        chart.add_data(
            Reference(
                summary_sheet,
                min_col=2,
                min_row=chart_header_row,
                max_row=summary_sheet.max_row,
            ),
            titles_from_data=True,
        )
        chart.set_categories(
            Reference(
                summary_sheet,
                min_col=1,
                min_row=chart_header_row + 1,
                max_row=summary_sheet.max_row,
            )
        )
        summary_sheet.add_chart(chart, f"D{2 + chart_index * 16}")
    _style_xlsx_sheet(summary_sheet)

    for section in sections or []:
        section_rows = section.get("rows", [])
        section_columns, public_section_rows = _clean_section_rows(section_rows)
        if not public_section_rows and report_type != "monthly_management":
            continue
        sheet = workbook.create_sheet(section.get("title", "Details")[:31])
        if not public_section_rows:
            _append_xlsx_row(
                sheet,
                ["No records available for the selected scope"],
            )
            _style_xlsx_sheet(sheet)
            continue
        header_row = 1
        _append_xlsx_row(sheet, [_column_label(column) for column in section_columns])
        for row in public_section_rows:
            _append_xlsx_row(sheet, [row.get(column) for column in section_columns])
        _style_xlsx_sheet(sheet, header_row)

    if photos:
        photo_sheet = workbook.create_sheet("Evidence photos")
        photo_sheet.column_dimensions["A"].width = 68
        photo_sheet.column_dimensions["B"].width = 42
        _append_xlsx_row(photo_sheet, ["Evidence", "Photo"])
        _style_xlsx_sheet(photo_sheet, 1)
        for row_index, photo in enumerate(photos, start=2):
            _append_xlsx_row(photo_sheet, [photo.get("caption", "Session evidence")])
            image = SpreadsheetImage(io.BytesIO(photo["image_bytes"]))
            scale = min(320 / image.width, 200 / image.height, 1)
            image.width *= scale
            image.height *= scale
            photo_sheet.add_image(image, f"B{row_index}")
            photo_sheet.row_dimensions[row_index].height = max(120, image.height * 0.75)

    workbook.active = 0
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def _summary_flowables(summary: dict | None, styles, width: float) -> list:
    if not summary:
        return []
    items = _summary_items(summary)
    if not items:
        return []
    table_rows = []
    for index in range(0, len(items), 2):
        left = items[index]
        right = items[index + 1] if index + 1 < len(items) else ("", "")
        left_value = escape(_display_value(
            left[1],
            "status" if "status" in left[0].lower() else None,
        )).replace("\n", "<br/>")
        right_value = escape(_display_value(
            right[1],
            "status" if "status" in right[0].lower() else None,
        )).replace("\n", "<br/>")
        table_rows.append([
            Paragraph(
                f"<b>{escape(left[0])}</b><br/>{left_value}",
                styles["BodyText"],
            ),
            Paragraph(
                f"<b>{escape(right[0])}</b><br/>{right_value}",
                styles["BodyText"],
            ),
        ])
    table = Table(table_rows, colWidths=[width / 2, width / 2])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F2F6F8")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D4E0E5")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    result = [table]
    for chart_data in _summary_chart_specs(summary):
        chart = VerticalBarChart()
        chart.x = 20
        chart.y = 10
        chart.height = 110
        chart.width = 300
        chart.data = [chart_data["values"]]
        chart.categoryAxis.categoryNames = chart_data["categories"]
        chart.categoryAxis.labels.boxAnchor = "ne"
        chart.categoryAxis.labels.angle = 25
        chart.valueAxis.valueMin = 0
        chart.valueAxis.valueMax = max(max(chart.data[0]), 1)
        chart.valueAxis.valueStep = max(round(chart.valueAxis.valueMax / 5), 1)
        chart.bars[0].fillColor = colors.HexColor("#2583A6")
        drawing = Drawing(340, 140)
        drawing.add(chart)
        result.extend([
            Spacer(1, 8),
            Paragraph(
                escape(chart_data.get("title", "Report chart")),
                styles["Heading3"],
            ),
            drawing,
        ])
    return result


def _table_flowables(
    rows: list[dict],
    styles,
    *,
    width: float,
    empty_message: str,
    report_type: str | None = None,
) -> list[Table]:
    columns, public_rows = _public_rows(rows, report_type)
    if not public_rows:
        return [Table([[Paragraph(escape(empty_message), styles["BodyText"])]])]
    column_groups = [
        columns[index:index + 8]
        for index in range(0, len(columns), 8)
    ]
    cell_style = ParagraphStyle(
        "ReportCell",
        parent=styles["BodyText"],
        fontSize=8,
        leading=10,
        wordWrap="CJK",
    )
    header_style = ParagraphStyle(
        "ReportHeader",
        parent=cell_style,
        fontName="Helvetica-Bold",
        textColor=colors.white,
    )
    tables = []
    for group in column_groups:
        table_rows = [[
            Paragraph(escape(_column_label(column)), header_style)
            for column in group
        ]]
        for row in public_rows:
            table_rows.append([
                Paragraph(
                    escape(_display_value(row.get(column), column)),
                    cell_style,
                )
                for column in group
            ])
        table = Table(
            table_rows,
            colWidths=[width / len(group)] * len(group),
            repeatRows=1,
            splitInRow=1,
        )
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#245A73")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6F8")]),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D4E0E5")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        tables.append(table)
    return tables


def pdf_bytes(
    report_type: str,
    rows: list[dict],
    report_metadata: dict,
    summary: dict | None = None,
    sections: list[dict] | None = None,
    photos: list[dict] | None = None,
) -> bytes:
    output = io.BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )
    styles = getSampleStyleSheet()
    styles["Title"].textColor = colors.HexColor("#183F52")
    story = [
        Paragraph(escape(report_metadata.get("project_name", "Project Vigyan")), styles["Title"]),
        Paragraph(escape(report_metadata.get("report_title", "Report")), styles["Heading2"]),
    ]
    meta = [
        (label, value)
        for label, value in _metadata_rows(report_metadata)[2:]
        if value not in (None, "")
    ]
    if meta:
        story.append(Paragraph(
            escape("  ·  ".join(f"{label}: {_display_value(value)}" for label, value in meta)),
            styles["BodyText"],
        ))
    story.extend([
        Spacer(1, 10),
        *_summary_flowables(summary, styles, document.width),
    ])
    story.extend([
        Spacer(1, 10),
        Paragraph(
            "Monthly overview"
            if report_type == "monthly_management"
            else "Report details",
            styles["Heading3"],
        ),
    ])
    for index, table in enumerate(_table_flowables(
        rows,
        styles,
        width=document.width,
        empty_message="No records available for the selected scope.",
        report_type=report_type,
    )):
        if index:
            story.append(Paragraph("Additional report fields", styles["Heading3"]))
        story.append(table)

    for section in sections or []:
        title = section.get("title", "Report details")
        story.extend([
            PageBreak(),
            Paragraph(escape(title), styles["Heading2"]),
        ])
        for index, table in enumerate(_table_flowables(
            section.get("rows", []),
            styles,
            width=document.width,
            empty_message="No records available for this section.",
        )):
            if index:
                story.append(Paragraph("Additional section fields", styles["Heading3"]))
            story.append(table)

    if photos:
        story.extend([
            PageBreak(),
            Paragraph("Session evidence photos", styles["Heading2"]),
            Paragraph(
                f"{len(photos)} evidence photo(s) are attached to this report.",
                styles["BodyText"],
            ),
            Spacer(1, 8),
        ])
        for photo in photos:
            image = Image(io.BytesIO(photo["image_bytes"]))
            scale = min(document.width / image.imageWidth, 120 * mm / image.imageHeight, 1)
            image.drawWidth = image.imageWidth * scale
            image.drawHeight = image.imageHeight * scale
            story.append(KeepTogether([
                Paragraph(escape(photo.get("caption", "Session evidence")), styles["BodyText"]),
                Spacer(1, 4),
                image,
                Spacer(1, 12),
            ]))
    document.build(story)
    return output.getvalue()


def report_bytes(
    report_type: str,
    rows: list[dict],
    report_metadata: dict,
    file_format: str,
    *,
    summary: dict | None = None,
    sections: list[dict] | None = None,
    photos: list[dict] | None = None,
) -> tuple[bytes, str, str]:
    if file_format == "csv":
        return (
            csv_bytes(report_type, rows, report_metadata, summary),
            "text/csv",
            "csv",
        )
    if file_format == "xlsx":
        return (
            xlsx_bytes(report_type, rows, report_metadata, summary, sections, photos),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "xlsx",
        )
    if file_format == "pdf":
        return (
            pdf_bytes(report_type, rows, report_metadata, summary, sections, photos),
            "application/pdf",
            "pdf",
        )
    raise ValueError("Unsupported export format.")
