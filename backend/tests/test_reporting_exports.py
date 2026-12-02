import csv
import io
import json
from datetime import date
from uuid import uuid4

from openpyxl import load_workbook
import pytest

from fastapi import HTTPException
from app.main import app
from app.services.reporting.exports import metadata, report_bytes
from fastapi.testclient import TestClient
from tests.test_reporting_attendance import _headers
from tests.test_reporting_domains import domain_fixture
from app.models import SessionAttendance, SessionEvidence, TeachingSession, User
from app.models.student import Student
from app.services.reporting.common import (
    ReportingFilters,
    production_session_query,
)
from app.routers.reporting import (
    _collect_export_pages,
    _evidence_export_rows,
    _session_export_rows,
)

client = TestClient(app)


def _csv_data_rows(payload: bytes, column_name: str) -> list[dict[str, str]]:
    rows = list(csv.reader(io.StringIO(payload.decode("utf-8"))))
    header_index = next(
        index for index, row in enumerate(rows) if column_name in row
    )
    headers = rows[header_index]
    return [
        dict(zip(headers, row))
        for row in rows[header_index + 1 :]
        if row and row[0] != "No data"
    ]


def _xlsx_data_rows(payload: bytes, column_name: str) -> list[dict]:
    sheet = load_workbook(io.BytesIO(payload)).active
    header_row = next(
        row[0].row
        for row in sheet.iter_rows()
        if any(cell.value == column_name for cell in row)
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
    assert b"attendance_percentage" in csv_payload
    workbook = load_workbook(io.BytesIO(xlsx_payload))
    assert workbook.active["A1"].value == "Project Vigyan"
    assert b"%PDF" == pdf_payload[:4]


@pytest.mark.parametrize(
    "formula",
    ["=1+1", "+SUM(A1:A2)", "-1+1", "@SUM(A1:A2)", " \t=1+1", "\x00+CMD"],
)
def test_csv_export_neutralizes_formula_like_strings(formula):
    rows = [{"value": formula}, {"value": -12}]
    payload, _, _ = report_bytes(
        "delivery", rows, metadata("delivery", "tester", {}), "csv"
    )

    exported_rows = _csv_data_rows(payload, "value")
    assert exported_rows[0]["value"] == f"'{formula}"
    assert exported_rows[1]["value"] == "-12"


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
        if row[0].value == "value"
    )
    for row_number, formula in enumerate(formulas, start=header_row + 1):
        cell = sheet.cell(row=row_number, column=1)
        assert cell.value == formula
        assert cell.data_type == "s"

    numeric_cell = sheet.cell(row=header_row + len(formulas) + 1, column=1)
    assert numeric_cell.value == -12
    assert numeric_cell.data_type == "n"


def test_nested_export_values_are_stable_json_in_csv_and_xlsx():
    distribution = {"10": 3, "1": 2}
    observations = [{"status": "PENDING", "count": 1}]
    expected_distribution = json.dumps(
        distribution, sort_keys=True, ensure_ascii=False, default=str
    )
    expected_observations = json.dumps(
        observations, sort_keys=True, ensure_ascii=False, default=str
    )
    rows = [{"distribution": distribution, "observations": observations}]
    report_metadata = metadata("engagement", "tester", {})

    csv_payload, _, _ = report_bytes(
        "engagement", rows, report_metadata, "csv"
    )
    csv_row = _csv_data_rows(csv_payload, "distribution")[0]
    assert csv_row["distribution"] == expected_distribution
    assert csv_row["observations"] == expected_observations

    xlsx_payload, _, _ = report_bytes(
        "engagement", rows, report_metadata, "xlsx"
    )
    sheet = load_workbook(io.BytesIO(xlsx_payload)).active
    header_row = next(
        row[0].row
        for row in sheet.iter_rows()
        if row[0].value == "distribution"
    )
    assert sheet.cell(row=header_row + 1, column=1).value == expected_distribution
    assert sheet.cell(row=header_row + 1, column=2).value == expected_observations

    pdf_payload, _, _ = report_bytes(
        "engagement", rows, report_metadata, "pdf"
    )
    assert pdf_payload.startswith(b"%PDF")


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
        rows = _csv_data_rows(response.content, "distribution")
    elif file_format == "xlsx":
        rows = _xlsx_data_rows(response.content, "distribution")
    else:
        assert response.content.startswith(b"%PDF")
        return

    distribution = json.loads(rows[0]["distribution"])
    assert distribution["4"] == 1
    assert distribution["6"] == 1
    assert distribution["8"] == 1


@pytest.mark.parametrize("file_format", ["csv", "xlsx", "pdf"])
def test_school_monitoring_export_preserves_nested_fields(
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
        rows = _csv_data_rows(response.content, "observations")
    elif file_format == "xlsx":
        rows = _xlsx_data_rows(response.content, "observations")
    else:
        assert response.content.startswith(b"%PDF")
        return

    assert json.loads(rows[0]["observations"])["classroom_observations"] >= 0
    assert "eligible_completed_sessions" in json.loads(rows[0]["evidence"])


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
    exported_rows = _csv_data_rows(response.content, "student_id")
    exported_ids = {
        row["student_id"] for row in exported_rows
    }
    assert {str(student.id) for student in students} <= exported_ids
    if report_type == "students":
        assert isinstance(json.loads(exported_rows[0]["assessment"]), dict)
        assert isinstance(json.loads(exported_rows[0]["attendance"]), dict)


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
    assert b"teaching_hours" in response.content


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
            "academic_year_id": "year-123",
            "start_date": "2026-06-01",
            "end_date": "2026-06-30",
            "school_id": None,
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

    for label in (
        b"project_name",
        b"academic_year_id",
        b"report_type",
        b"reporting_period",
        b"generated_at",
        b"generated_by",
        b"applied_filters",
    ):
        assert label in csv_payload

    workbook = load_workbook(io.BytesIO(xlsx_payload))
    xlsx_metadata = "\n".join(
        str(cell.value)
        for row in workbook.active.iter_rows()
        for cell in row
        if cell.value is not None
    )
    for label in (
        "project_name",
        "academic_year_id",
        "report_type",
        "reporting_period",
        "generated_at",
        "generated_by",
        "applied_filters",
    ):
        assert label in xlsx_metadata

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
            "file_format": "csv",
        },
        headers=_headers(fixture["platform_owner_token"]),
    )

    assert response.status_code == 200
    content = response.content.decode("utf-8")

    assert "applied_filters" in content
    assert str(fixture["year"].id) in content
    assert str(fixture["school_one"].id) in content
    assert str(fixture["division_one"].id) in content
    assert str(para_teacher.id) in content
    assert "2026-06-01" in content
    assert "2026-06-30" in content
    assert "school" in content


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
        {"evidence_id", "session_id", "school_id", "created_at", "photo_id"}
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
