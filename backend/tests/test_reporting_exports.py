import csv
import io
from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4

from openpyxl import load_workbook
from PIL import Image as PILImage
import pytest

from fastapi import HTTPException
from app.main import app
from app.services.reporting.exports import (
    build_report_summary,
    metadata,
    report_bytes,
)
from fastapi.testclient import TestClient
from tests.test_reporting_attendance import _headers
from tests.test_reporting_domains import domain_fixture
from app.models import (
    Assessment,
    Photo,
    SessionAttendance,
    SessionEvidence,
    TeachingSession,
    User,
)
from app.models.student import Student
from app.services.reporting.common import (
    ReportingFilters,
    production_session_query,
)
from app.routers.reporting import (
    _collect_export_pages,
    _assessment_score_distribution,
    _evidence_export_rows,
    _session_export_rows,
)

client = TestClient(app)


def _csv_data_rows(payload: bytes, column_name: str) -> list[dict[str, str]]:
    rows = list(csv.reader(io.StringIO(payload.decode("utf-8"))))
    expected_header = column_name.replace("_", " ").casefold()
    header_index = next(
        index
        for index, row in enumerate(rows)
        if any(header.casefold() == expected_header for header in row)
    )
    headers = rows[header_index]
    return [
        dict(zip(headers, row))
        for row in rows[header_index + 1 :]
        if row and not row[0].startswith("No records")
    ]


def _xlsx_data_rows(payload: bytes, column_name: str) -> list[dict]:
    sheet = load_workbook(io.BytesIO(payload)).active
    expected_header = column_name.replace("_", " ").casefold()
    header_row = next(
        row[0].row
        for row in sheet.iter_rows()
        if any(
            isinstance(cell.value, str)
            and cell.value.casefold() == expected_header
            for cell in row
        )
    )
    headers = [cell.value for cell in sheet[header_row]]
    return [
        dict(zip(headers, row))
        for row in sheet.iter_rows(
            min_row=header_row + 1,
            values_only=True,
        )
        if row and row[0] is not None
    ]


def test_csv_xlsx_pdf_exports_preserve_report_rows():
    rows = [{"attendance_percentage": 83.33, "eligible_record_count": 12}]
    report_metadata = metadata("attendance", "tester", {"school_id": None})
    csv_payload, _, _ = report_bytes("attendance", rows, report_metadata, "csv")
    xlsx_payload, _, _ = report_bytes("attendance", rows, report_metadata, "xlsx")
    pdf_payload, _, _ = report_bytes("attendance", rows, report_metadata, "pdf")
    assert b"Attendance" in csv_payload
    assert b"attendance_percentage" not in csv_payload
    workbook = load_workbook(io.BytesIO(xlsx_payload))
    assert workbook.active["A1"].value == "Project Vigyan"
    assert b"%PDF" == pdf_payload[:4]


def test_empty_exports_explain_that_the_selected_scope_has_no_records():
    report_metadata = metadata("assessment", "tester", {})
    csv_payload, _, _ = report_bytes(
        "assessment", [], report_metadata, "csv"
    )
    xlsx_payload, _, _ = report_bytes(
        "assessment", [], report_metadata, "xlsx"
    )
    pdf_payload, _, _ = report_bytes(
        "assessment", [], report_metadata, "pdf"
    )

    assert b"No records available for the selected scope" in csv_payload
    workbook = load_workbook(io.BytesIO(xlsx_payload))
    assert "No records available for the selected scope" in workbook["Data"]["A5"].value
    assert pdf_payload.startswith(b"%PDF")


def test_exports_hide_internal_identifiers_and_format_absence():
    student_id = uuid4()
    school_id = uuid4()
    nested_assessment_id = uuid4()
    rows = [{
        "student_id": student_id,
        "student_business_id": "MOES7A001",
        "school_id": school_id,
        "aggregate_marks": 19,
        "is_absent": False,
        "details": {
            "assessment_id": nested_assessment_id,
            "valid_count": 1,
        },
    }]
    report_metadata = metadata(
        "assessment",
        "internal-user-code",
        {"assessment": "Baseline Written Assessment"},
    )

    csv_payload, _, _ = report_bytes(
        "assessment", rows, report_metadata, "csv"
    )
    xlsx_payload, _, _ = report_bytes(
        "assessment", rows, report_metadata, "xlsx"
    )
    workbook_text = "\n".join(
        str(cell.value)
        for sheet in load_workbook(io.BytesIO(xlsx_payload)).worksheets
        for line in sheet.iter_rows()
        for cell in line
        if cell.value is not None
    )

    assert str(student_id).encode() not in csv_payload
    assert str(school_id).encode() not in csv_payload
    assert str(nested_assessment_id).encode() not in csv_payload
    assert b"internal-user-code" not in csv_payload
    assert b"MOES7A001" in csv_payload
    assert b"Absent" not in csv_payload
    assert str(student_id) not in workbook_text
    assert str(school_id) not in workbook_text
    assert str(nested_assessment_id) not in workbook_text
    assert "MOES7A001" in workbook_text
    assert "Attendance status" in workbook_text
    assert "Present" in workbook_text


def test_assessment_score_distribution_uses_percentage_bands_and_skips_absent():
    distribution = _assessment_score_distribution([
        {"percentage": 39.99, "is_absent": False},
        {"percentage": 40, "is_absent": False},
        {"percentage": 60, "is_absent": False},
        {"percentage": 80, "is_absent": False},
        {"percentage": None, "is_absent": True},
    ])

    assert distribution == {
        "0-39%": 1,
        "40-59%": 1,
        "60-79%": 1,
        "80-100%": 1,
    }


def test_export_spreadsheets_and_pdfs_include_summary_sections_and_photos():
    image_buffer = io.BytesIO()
    PILImage.new("RGB", (40, 30), color="blue").save(image_buffer, format="JPEG")
    photos = [{
        "caption": "School One · Class 7 A · Session 01 Jun 2026",
        "image_bytes": image_buffer.getvalue(),
    }]
    summary = {
        "Students assessed": 2,
        "Average score (%)": 65.0,
        "score_distribution": {
            "0-39%": 0,
            "40-59%": 1,
            "60-79%": 1,
            "80-100%": 0,
        },
    }
    sections = [{
        "title": "Midline assessments",
        "rows": [{
            "assessment": "Midline 1",
            "status": "READY_FOR_SUBMISSION",
            "assessment_id": uuid4(),
        }],
    }]
    report_metadata = metadata("assessment", "internal-user", {})

    xlsx_payload, _, _ = report_bytes(
        "assessment",
        [{"school_name": "School One", "photo_attached": True}],
        report_metadata,
        "xlsx",
        summary=summary,
        sections=sections,
        photos=photos,
    )
    workbook = load_workbook(io.BytesIO(xlsx_payload))
    assert "Summary" in workbook.sheetnames
    assert "Midline assessments" in workbook.sheetnames
    assert len(workbook["Summary"]._charts) == 1
    assert len(workbook["Evidence photos"]._images) == 1
    midline_values = [
        cell.value
        for row in workbook["Midline assessments"].iter_rows()
        for cell in row
    ]
    assert "In progress - ready for submission" in midline_values
    assert str(sections[0]["rows"][0]["assessment_id"]) not in str(midline_values)

    pdf_payload, _, _ = report_bytes(
        "assessment",
        [{"school_name": "School One", "photo_attached": True}],
        report_metadata,
        "pdf",
        summary=summary,
        sections=sections,
        photos=photos,
    )
    assert pdf_payload.startswith(b"%PDF")


@pytest.mark.parametrize(
    "formula",
    ["=1+1", "+SUM(A1:A2)", "-1+1", "@SUM(A1:A2)", " \t=1+1", "\x00+CMD"],
)
def test_csv_export_neutralizes_formula_like_strings(formula):
    rows = [{"value": formula}, {"value": -12}]
    payload, _, _ = report_bytes(
        "delivery", rows, metadata("delivery", "tester", {}), "csv"
    )

    exported_rows = _csv_data_rows(payload, "Value")
    assert exported_rows[0]["Value"] == f"'{formula}"
    assert exported_rows[1]["Value"] == "-12"


def test_csv_export_neutralizes_formula_like_chart_categories():
    payload, _, _ = report_bytes(
        "delivery",
        [],
        metadata("delivery", "tester", {}),
        "csv",
        summary={
            "charts": [{
                "title": "Session status",
                "categories": ["=1+1"],
                "values": [1],
                "series_label": "Sessions",
            }],
        },
    )

    assert b"'=1+1,1" in payload


def test_xlsx_export_keeps_formula_like_values_as_text_and_numbers_numeric():
    formulas = ["=1+1", "+SUM(A1:A2)", "-1+1", "@SUM(A1:A2)", " \t=1+1"]
    rows = [{"value": value} for value in formulas] + [{"value": -12}]
    payload, _, _ = report_bytes(
        "delivery", rows, metadata("delivery", "tester", {}), "xlsx"
    )

    sheet = load_workbook(io.BytesIO(payload)).active
    header_row = next(
        row[0].row
        for row in sheet.iter_rows()
        if row[0].value == "Value"
    )
    for row_number, formula in enumerate(formulas, start=header_row + 1):
        cell = sheet.cell(row=row_number, column=1)
        assert cell.value == formula
        assert cell.data_type == "s"

    numeric_cell = sheet.cell(row=header_row + len(formulas) + 1, column=1)
    assert numeric_cell.value == -12
    assert numeric_cell.data_type == "n"


def test_engagement_distribution_is_flattened_in_csv_and_xlsx():
    distribution = {"10": 3, "1": 2}
    rows = [{
        "distribution": distribution,
        "session_count": 5,
        "scored_session_count": 5,
        "average_engagement": 4.4,
    }]
    report_metadata = metadata("engagement", "tester", {})

    csv_payload, _, _ = report_bytes(
        "engagement", rows, report_metadata, "csv"
    )
    csv_row = _csv_data_rows(csv_payload, "Score 1 sessions")[0]
    assert csv_row["Score 1 sessions"] == "2"
    assert csv_row["Score 10 sessions"] == "3"
    assert b'"{"' not in csv_payload

    xlsx_payload, _, _ = report_bytes(
        "engagement", rows, report_metadata, "xlsx"
    )
    sheet = load_workbook(io.BytesIO(xlsx_payload)).active
    header = next(
        row
        for row in sheet.iter_rows()
        if any(cell.value == "Score 1 sessions" for cell in row)
    )
    headers = [cell.value for cell in header]
    assert sheet.cell(
        row=header[0].row + 1,
        column=headers.index("Score 1 sessions") + 1,
    ).value == 2
    assert sheet.cell(
        row=header[0].row + 1,
        column=headers.index("Score 10 sessions") + 1,
    ).value == 3

    pdf_payload, _, _ = report_bytes(
        "engagement", rows, report_metadata, "pdf"
    )
    assert pdf_payload.startswith(b"%PDF")


def test_report_summaries_include_quantitative_metrics_and_charts():
    delivery = build_report_summary("delivery", [
        {
            "total_sessions": 4,
            "planned_sessions": 1,
            "in_progress_sessions": 1,
            "completed_sessions": 2,
            "cancelled_sessions": 0,
            "completed_duration_minutes": 180,
        },
    ])
    engagement = build_report_summary("engagement", [
        {
            "session_count": 5,
            "scored_session_count": 4,
            "missing_engagement_count": 1,
            "average_engagement": 6,
            "distribution": {"6": 4},
        },
        {
            "session_count": 3,
            "scored_session_count": 2,
            "missing_engagement_count": 1,
            "average_engagement": 8,
            "distribution": {"8": 2},
        },
    ])

    assert delivery["Completion rate (%)"] == 50
    assert delivery["Teaching hours"] == 3
    assert delivery["charts"][0]["categories"] == [
        "Planned", "In progress", "Completed", "Cancelled",
    ]
    assert engagement["Average engagement score"] == 6.67
    assert engagement["Sessions missing an engagement score"] == 2
    assert engagement["charts"][0]["values"][5] == 4
    assert engagement["charts"][0]["values"][7] == 2


def test_report_summary_does_not_invent_rates_without_denominators():
    summary = build_report_summary("attendance", [{
        "eligible_record_count": 0,
        "present_record_count": 0,
        "absent_record_count": 0,
    }])

    assert summary["Attendance (%)"] is None
    assert "charts" not in summary


@pytest.mark.parametrize("file_format", ["csv", "xlsx", "pdf"])
def test_delivery_exports_include_summary_and_visualization_data(file_format):
    rows = [{
        "total_sessions": 3,
        "planned_sessions": 1,
        "in_progress_sessions": 0,
        "completed_sessions": 2,
        "cancelled_sessions": 0,
        "completed_duration_minutes": 120,
    }]
    report_metadata = metadata("delivery", "tester", {})
    summary = build_report_summary("delivery", rows)
    payload, _, _ = report_bytes(
        "delivery",
        rows,
        report_metadata,
        file_format,
        summary=summary,
    )

    if file_format == "csv":
        assert b"Report summary" in payload
        assert b"Completion rate (%)" in payload
        assert b"Session status" in payload
    elif file_format == "xlsx":
        workbook = load_workbook(io.BytesIO(payload))
        assert any(
            cell.value == "Records included"
            for row in workbook["Summary"].iter_rows()
            for cell in row
        )
        assert len(workbook["Summary"]._charts) == 1
    else:
        assert payload.startswith(b"%PDF")


@pytest.mark.parametrize("file_format", ["csv", "xlsx", "pdf"])
def test_engagement_export_preserves_distribution(domain_fixture, file_format):
    fixture = domain_fixture
    response = client.get(
        "/api/v1/reporting/exports/engagement",
        params={
            "school_id": str(fixture["school_one"].id),
            "start_date": "2026-06-01",
            "end_date": "2026-06-06",
            "file_format": file_format,
        },
        headers=_headers(fixture["platform_owner_token"]),
    )

    assert response.status_code == 200
    if file_format == "csv":
        rows = _csv_data_rows(response.content, "Score 4 sessions")
    elif file_format == "xlsx":
        rows = _xlsx_data_rows(response.content, "Score 4 sessions")
    else:
        assert response.content.startswith(b"%PDF")
        return

    assert int(rows[0]["Score 4 sessions"]) == 1
    assert int(rows[0]["Score 6 sessions"]) == 1
    assert int(rows[0]["Score 8 sessions"]) == 1


@pytest.mark.parametrize("file_format", ["csv", "xlsx", "pdf"])
def test_school_monitoring_export_flattens_nested_fields(
    domain_fixture, file_format
):
    fixture = domain_fixture
    response = client.get(
        "/api/v1/reporting/exports/schools",
        params={
            "school_id": str(fixture["school_one"].id),
            "file_format": file_format,
        },
        headers=_headers(fixture["platform_owner_token"]),
    )

    assert response.status_code == 200
    if file_format == "csv":
        rows = _csv_data_rows(response.content, "Classroom observations")
    elif file_format == "xlsx":
        rows = _xlsx_data_rows(response.content, "Classroom observations")
    else:
        assert response.content.startswith(b"%PDF")
        return

    assert int(rows[0]["Classroom observations"]) >= 0
    assert int(rows[0]["Eligible completed sessions"]) >= 0
    assert b'"delivery":' not in response.content


@pytest.mark.parametrize(
    ("page_results", "expected_status"),
    [
        ([([], 1)], 409),
        (
            [([{"id": index} for index in range(100)], 101), ([{"id": 100}], 102)],
            409,
        ),
        ([([{"id": 1}], -1)], 500),
    ],
)
def test_export_page_collection_rejects_incomplete_or_inconsistent_results(
    page_results, expected_status
):
    def fetch_page(offset, limit):
        return page_results.pop(0)

    with pytest.raises(HTTPException) as exc_info:
        _collect_export_pages(fetch_page)

    assert exc_info.value.status_code == expected_status


@pytest.mark.parametrize(
    ("report_type", "group_by"),
    [("attendance", "student"), ("students", "project")],
)
def test_student_exports_include_rows_beyond_default_page(
    domain_fixture, report_type, group_by
):
    fixture = domain_fixture
    db = fixture["db"]
    division = fixture["division_one"]
    session = TeachingSession(
        class_division_id=division.id,
        para_teacher_id=fixture["para_teacher"].id,
        session_date=date(2026, 6, 20),
        status="COMPLETED",
        data_origin="PRODUCTION",
    )
    students = [
        Student(
            student_code=f"RP-EXPORT-{division.id.hex[:8]}-{index}",
            full_name=f"Export Student {index}",
            gender="OTHER",
            roll_no=100 + index,
            class_division_id=division.id,
            status="ACTIVE",
            data_origin="PRODUCTION",
        )
        for index in range(105)
    ]
    db.add_all([session, *students])
    db.flush()
    db.add_all(
        [
            SessionAttendance(
                teaching_session_id=session.id,
                student_id=student.id,
                status="PRESENT",
                data_origin="PRODUCTION",
            )
            for student in students
        ]
    )
    db.flush()

    response = client.get(
        f"/api/v1/reporting/exports/{report_type}",
        params={
            "school_id": str(fixture["school_one"].id),
            "class_division_id": str(division.id),
            "group_by": group_by,
            "file_format": "csv",
        },
        headers=_headers(fixture["platform_owner_token"]),
    )

    assert response.status_code == 200
    exported_rows = _csv_data_rows(response.content, "Student code")
    exported_codes = {
        row["Student code"] for row in exported_rows
    }
    assert {student.student_code for student in students} <= exported_codes
    assert all(str(student.id) not in response.text for student in students)
    if report_type == "students":
        assert "Baseline score (%)" in response.text
        assert "Attendance (%)" in response.text
        assert '"assessment":' not in response.text
        assert '"attendance":' not in response.text


def test_export_cannot_cross_school_scope(domain_fixture):
    response = client.get(
        "/api/v1/reporting/exports/sessions",
        params={"school_id": str(domain_fixture["school_two"].id)},
        headers=_headers(domain_fixture["viewer_token"]),
    )
    assert response.status_code == 403


def test_http_csv_export(domain_fixture):
    response = client.get(
        "/api/v1/reporting/exports/delivery",
        params={"file_format": "csv"},
        headers=_headers(domain_fixture["platform_owner_token"]),
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"].endswith(
        'filename="delivery-report.csv"'
    )
    assert b"Teaching hours" in response.content


def test_http_xlsx_export(domain_fixture):
    response = client.get(
        "/api/v1/reporting/exports/delivery",
        params={"file_format": "xlsx"},
        headers=_headers(domain_fixture["platform_owner_token"]),
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert response.headers["content-disposition"].endswith(
        'filename="delivery-report.xlsx"'
    )

    workbook = load_workbook(io.BytesIO(response.content))
    assert workbook.active["A1"].value == "Project Vigyan"


def test_http_pdf_export(domain_fixture):
    response = client.get(
        "/api/v1/reporting/exports/delivery",
        params={"file_format": "pdf"},
        headers=_headers(domain_fixture["platform_owner_token"]),
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.headers["content-disposition"].endswith(
        'filename="delivery-report.pdf"'
    )
    assert response.content.startswith(b"%PDF")

def test_export_requires_authentication():
    response = client.get("/api/v1/reporting/exports/delivery")
    assert response.status_code == 401


def test_export_requires_report_export_permission(domain_fixture):
    response = client.get(
        "/api/v1/reporting/exports/delivery",
        headers=_headers(domain_fixture["no_permission_token"]),
    )
    assert response.status_code == 403


def test_report_view_permission_does_not_grant_export(domain_fixture):
    headers = _headers(domain_fixture["viewer_token"])
    report_response = client.get(
        "/api/v1/reporting/attendance",
        headers=headers,
    )
    export_response = client.get(
        "/api/v1/reporting/exports/delivery",
        headers=headers,
    )

    assert report_response.status_code == 200
    assert export_response.status_code == 403


def test_export_rejects_unsupported_format(domain_fixture):
    response = client.get(
        "/api/v1/reporting/exports/delivery",
        params={"file_format": "json"},
        headers=_headers(domain_fixture["platform_owner_token"]),
    )
    assert response.status_code == 422


def test_export_metadata_is_consistent_across_formats():
    rows = [{"example_value": 10}]
    report_metadata = metadata(
        "delivery",
        "tester",
        {
            "academic_year": "2026-2027",
            "start_date": "2026-06-01",
            "end_date": "2026-06-30",
            "school": "North School",
        },
    )

    csv_payload, _, _ = report_bytes(
        "delivery", rows, report_metadata, "csv"
    )
    xlsx_payload, _, _ = report_bytes(
        "delivery", rows, report_metadata, "xlsx"
    )
    pdf_payload, _, _ = report_bytes(
        "delivery", rows, report_metadata, "pdf"
    )

    assert b"Example Value" in csv_payload

    workbook = load_workbook(io.BytesIO(xlsx_payload))
    xlsx_metadata = "\n".join(
        str(cell.value)
        for sheet in workbook.worksheets
        for row in sheet.iter_rows()
        for cell in row
        if cell.value is not None
    )
    for label in (
        "Project Vigyan",
        "Academic year",
        "2026-2027",
        "North School",
        "Generated",
    ):
        assert label in xlsx_metadata

    assert "academic_year_id" not in xlsx_metadata
    assert "generated_by" not in xlsx_metadata
    assert "applied_filters" not in xlsx_metadata
    assert b"academic_year_id" not in csv_payload
    assert pdf_payload.startswith(b"%PDF")


def test_export_metadata_preserves_applied_filters(domain_fixture):
    fixture = domain_fixture

    para_teacher = (
        fixture["db"]
        .query(User)
        .filter(User.user_code.like("RP-PT-%"))
        .one()
    )

    response = client.get(
        "/api/v1/reporting/exports/sessions",
        params={
            "academic_year_id": str(fixture["year"].id),
            "start_date": "2026-06-01",
            "end_date": "2026-06-30",
            "school_id": str(fixture["school_one"].id),
            "class_division_id": str(fixture["division_one"].id),
            "para_teacher_id": str(para_teacher.id),
            "group_by": "school",
            "file_format": "xlsx",
        },
        headers=_headers(fixture["platform_owner_token"]),
    )

    assert response.status_code == 200
    workbook = load_workbook(io.BytesIO(response.content))
    content = "\n".join(
        str(cell.value)
        for sheet in workbook.worksheets
        for row in sheet.iter_rows()
        for cell in row
        if cell.value is not None
    )

    assert "Academic year" in content
    assert fixture["year"].name in content
    assert fixture["school_one"].school_name in content
    assert (
        f"Class {fixture['division_one'].class_level} "
        f"{fixture['division_one'].division}"
    ) in content
    assert para_teacher.full_name in content
    assert "2026-06-01" in content
    assert "2026-06-30" in content
    assert str(fixture["year"].id) not in content
    assert str(fixture["school_one"].id) not in content
    assert str(fixture["division_one"].id) not in content
    assert str(para_teacher.id) not in content
    assert "applied_filters" not in content


@pytest.mark.parametrize("file_format", ["pdf", "xlsx"])
def test_assessment_export_includes_in_progress_midline_without_internal_ids(
    domain_fixture, file_format
):
    fixture = domain_fixture
    baseline = fixture["assessments"][0]
    midline = Assessment(
        academic_year_id=baseline.academic_year_id,
        school_id=baseline.school_id,
        assessment_type="MIDLINE",
        sequence_no=1,
        class_level=baseline.class_level,
        name="Export Midline 1",
        maximum_marks=20,
        status="READY_FOR_SUBMISSION",
        data_origin="PRODUCTION",
    )
    fixture["db"].add(midline)
    fixture["db"].flush()

    response = client.get(
        "/api/v1/reporting/exports/assessment",
        params={
            "assessment_id": str(baseline.id),
            "file_format": file_format,
        },
        headers=_headers(fixture["platform_owner_token"]),
    )

    assert response.status_code == 200
    if file_format == "pdf":
        assert response.content.startswith(b"%PDF")
        return

    workbook = load_workbook(io.BytesIO(response.content))
    midline_sheet = next(
        sheet
        for sheet in workbook.worksheets
        if sheet.title.startswith("Midline assessments")
    )
    values = [
        cell.value
        for row in midline_sheet.iter_rows()
        for cell in row
    ]
    assert "Midline 1 · Export Midline 1" in values
    assert "In progress - ready for submission" in values
    assert str(midline.id) not in str(values)
    assert str(baseline.id) not in str(values)


@pytest.mark.parametrize("file_format", ["pdf", "xlsx"])
def test_evidence_exports_attach_filtered_session_photos(
    domain_fixture, monkeypatch, file_format
):
    fixture = domain_fixture
    session = fixture["sessions"][0]
    photo = Photo(
        photo_category="SESSION_EVIDENCE",
        storage_key="reporting-evidence-export.jpg",
        original_filename="evidence.jpg",
        content_type="image/jpeg",
        file_size_bytes=100,
        width=40,
        height=30,
        captured_at=datetime(2026, 6, 1),
        latitude=Decimal("19.076000"),
        longitude=Decimal("72.877700"),
        data_origin="PRODUCTION",
    )
    fixture["db"].add(photo)
    fixture["db"].flush()
    fixture["db"].add(SessionEvidence(
        teaching_session_id=session.id,
        photo_id=photo.id,
        data_origin="PRODUCTION",
    ))
    fixture["db"].flush()

    image_buffer = io.BytesIO()
    PILImage.new("RGB", (40, 30), color="green").save(
        image_buffer,
        format="JPEG",
    )

    class MemoryPhotoService:
        def read_photo(self, storage_key: str) -> bytes:
            assert storage_key == photo.storage_key
            return image_buffer.getvalue()

    monkeypatch.setattr(
        "app.routers.reporting.create_photo_service",
        lambda: MemoryPhotoService(),
    )
    response = client.get(
        "/api/v1/reporting/exports/evidence",
        params={
            "school_id": str(fixture["school_one"].id),
            "start_date": "2026-06-01",
            "end_date": "2026-06-01",
            "file_format": file_format,
        },
        headers=_headers(fixture["platform_owner_token"]),
    )

    assert response.status_code == 200
    if file_format == "pdf":
        assert response.content.startswith(b"%PDF")
    else:
        workbook = load_workbook(io.BytesIO(response.content))
        assert len(workbook["Evidence photos"]._images) == 1
        photo_sheet_values = [
            cell.value
            for row in workbook["Evidence photos"].iter_rows()
            for cell in row
            if cell.value is not None
        ]
        assert any("School" in str(value) for value in photo_sheet_values)
        assert str(photo.id) not in str(photo_sheet_values)


def test_missing_evidence_photo_is_marked_without_failing_the_export(
    domain_fixture, monkeypatch
):
    fixture = domain_fixture
    session = fixture["sessions"][0]
    photo = Photo(
        photo_category="SESSION_EVIDENCE",
        storage_key="reporting-missing-evidence.jpg",
        original_filename="missing.jpg",
        content_type="image/jpeg",
        file_size_bytes=100,
        width=40,
        height=30,
        captured_at=datetime(2026, 6, 1),
        latitude=Decimal("19.076000"),
        longitude=Decimal("72.877700"),
        data_origin="PRODUCTION",
    )
    fixture["db"].add(photo)
    fixture["db"].flush()
    fixture["db"].add(SessionEvidence(
        teaching_session_id=session.id,
        photo_id=photo.id,
        data_origin="PRODUCTION",
    ))
    fixture["db"].flush()

    class MissingPhotoService:
        def read_photo(self, storage_key: str) -> bytes:
            raise FileNotFoundError("stored photo is missing")

    monkeypatch.setattr(
        "app.routers.reporting.create_photo_service",
        lambda: MissingPhotoService(),
    )
    response = client.get(
        "/api/v1/reporting/exports/evidence",
        params={
            "school_id": str(fixture["school_one"].id),
            "start_date": "2026-06-01",
            "end_date": "2026-06-01",
            "file_format": "xlsx",
        },
        headers=_headers(fixture["platform_owner_token"]),
    )

    assert response.status_code == 200
    workbook = load_workbook(io.BytesIO(response.content))
    data_sheet = workbook["Data"]
    headers = [cell.value for cell in data_sheet[5]]
    photo_status_column = headers.index("Photo status") + 1
    assert data_sheet.cell(row=6, column=photo_status_column).value == "Unavailable"
    summary_values = [
        cell.value
        for row in workbook["Summary"].iter_rows()
        for cell in row
    ]
    assert "Unavailable photo files" in summary_values
    assert 1 in summary_values


def test_session_export_applies_date_and_academic_year_filters(domain_fixture):
    fixture = domain_fixture
    db = fixture["db"]

    filters = ReportingFilters(
        authorized_school_ids=None,
        academic_year_id=fixture["year"].id,
        start_date=date(2026, 6, 2),
        end_date=date(2026, 6, 4),
    )

    rows = _session_export_rows(db, filters)

    assert rows
    assert all(
        date(2026, 6, 2)
        <= row["session_date"]
        <= date(2026, 6, 4)
        for row in rows
    )
    assert all(row["status"] == "COMPLETED" for row in rows)


def test_evidence_export_matches_filtered_production_sessions(domain_fixture):
    fixture = domain_fixture
    db = fixture["db"]

    filters = ReportingFilters(
        authorized_school_ids=None,
        academic_year_id=fixture["year"].id,
        start_date=__import__("datetime").date(2026, 6, 1),
        end_date=__import__("datetime").date(2026, 6, 3),
        school_id=fixture["school_one"].id,
        class_division_id=fixture["division_one"].id,
    )

    session_rows = _session_export_rows(db, filters)
    evidence_rows = _evidence_export_rows(db, filters)
    filtered_session_ids = {row["session_id"] for row in session_rows}

    assert all(
        row["session_id"] in filtered_session_ids for row in evidence_rows
    )

    production_session_ids = {
        session.id
        for session in production_session_query(db).all()
    }
    assert all(
        row["session_id"] in production_session_ids for row in evidence_rows
    )
    assert all(
        row["school_id"] == fixture["school_one"].id for row in evidence_rows
    )
    assert all(
        {
            "evidence_id",
            "session_id",
            "school_id",
            "school_name",
            "class_level",
            "division",
            "session_date",
            "session_status",
            "created_at",
            "photo_id",
            "photo_attached",
            "photo_status",
        }
        == set(row.keys())
        for row in evidence_rows
    )

def test_pdf_export_escapes_special_characters_in_metadata():
    rows = []
    report_metadata = metadata(
        "delivery",
        "School A & B <North>",
        {"school_name": "School A & B <North>"},
    )

    payload, media_type, extension = report_bytes(
        "delivery", rows, report_metadata, "pdf"
    )

    assert payload.startswith(b"%PDF")
    assert media_type == "application/pdf"
    assert extension == "pdf"


def test_export_rejects_invalid_date_range_and_unknown_academic_year(
    domain_fixture,
):
    headers = _headers(domain_fixture["platform_owner_token"])
    invalid_range = client.get(
        "/api/v1/reporting/exports/sessions",
        params={
            "start_date": "2026-06-02",
            "end_date": "2026-06-01",
        },
        headers=headers,
    )
    unknown_year = client.get(
        "/api/v1/reporting/exports/sessions",
        params={"academic_year_id": str(uuid4())},
        headers=headers,
    )

    assert invalid_range.status_code == 422
    assert invalid_range.json()["detail"] == (
        "start_date must be on or before end_date."
    )
    assert unknown_year.status_code == 404
    assert unknown_year.json()["detail"] == "Academic year not found."


def test_assessment_export_reports_missing_and_unknown_assessments(
    domain_fixture,
):
    headers = _headers(domain_fixture["platform_owner_token"])
    missing_id = client.get(
        "/api/v1/reporting/exports/assessment",
        headers=headers,
    )
    unknown_id = client.get(
        "/api/v1/reporting/exports/assessment",
        params={"assessment_id": str(uuid4())},
        headers=headers,
    )

    assert missing_id.status_code == 422
    assert missing_id.json()["detail"] == "assessment_id is required."
    assert unknown_id.status_code == 404
    assert unknown_id.json()["detail"] == "Assessment not found."
