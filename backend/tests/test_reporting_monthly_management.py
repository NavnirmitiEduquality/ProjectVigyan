import io
from datetime import date

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.main import app
from app.models import Assessment
from tests.test_reporting_attendance import _headers
from tests.test_reporting_domains import domain_fixture


client = TestClient(app)


def test_monthly_report_includes_only_assessments_in_selected_month(
    domain_fixture,
):
    fixture = domain_fixture
    db = fixture["db"]
    baseline = fixture["assessments"][0]

    september = Assessment(
        academic_year_id=baseline.academic_year_id,
        school_id=baseline.school_id,
        assessment_type="MIDLINE",
        sequence_no=1,
        name="September Midline",
        assessment_date=date(2026, 9, 10),
        maximum_marks=25,
        status="SUBMITTED",
        data_origin="PRODUCTION",
    )
    december = Assessment(
        academic_year_id=baseline.academic_year_id,
        school_id=baseline.school_id,
        assessment_type="MIDLINE",
        sequence_no=2,
        name="December Midline",
        assessment_date=date(2026, 12, 10),
        maximum_marks=30,
        status="SUBMITTED",
        data_origin="PRODUCTION",
    )
    db.add_all([september, december])
    db.commit()

    try:
        response = client.get(
            "/api/v1/reporting/monthly-management",
            params={
                "year": 2026,
                "month": 9,
                "academic_year_id": str(baseline.academic_year_id),
            },
            headers=_headers(fixture["viewer_token"]),
        )

        assert response.status_code == 200, response.text
        body = response.json()
        assert body["period"]["start_date"] == "2026-09-01"
        assert body["period"]["end_date"] == "2026-09-30"
        assert [
            event["name"] for event in body["assessments"]["events"]
        ] == ["September Midline"]
        assert body["assessments"]["message"] is None
    finally:
        db.query(Assessment).filter(
            Assessment.id.in_([september.id, december.id])
        ).delete(synchronize_session=False)
        db.commit()


def test_monthly_report_returns_exact_message_when_no_assessment_events(
    domain_fixture,
):
    fixture = domain_fixture
    baseline = fixture["assessments"][0]

    response = client.get(
        "/api/v1/reporting/monthly-management",
        params={
            "year": 2026,
            "month": 7,
            "academic_year_id": str(baseline.academic_year_id),
        },
        headers=_headers(fixture["viewer_token"]),
    )

    assert response.status_code == 200, response.text
    assert response.json()["assessments"] == {
        "message": "No assessment event in selected period.",
        "events": [],
    }


def test_monthly_report_rejects_month_outside_academic_year(domain_fixture):
    fixture = domain_fixture
    baseline = fixture["assessments"][0]

    response = client.get(
        "/api/v1/reporting/monthly-management",
        params={
            "year": 2027,
            "month": 4,
            "academic_year_id": str(baseline.academic_year_id),
        },
        headers=_headers(fixture["viewer_token"]),
    )

    assert response.status_code == 422


def test_monthly_report_rejects_invalid_month(domain_fixture):
    fixture = domain_fixture
    baseline = fixture["assessments"][0]

    response = client.get(
        "/api/v1/reporting/monthly-management",
        params={
            "year": 2026,
            "month": 13,
            "academic_year_id": str(baseline.academic_year_id),
        },
        headers=_headers(fixture["viewer_token"]),
    )

    assert response.status_code == 422


def test_monthly_management_xlsx_export_contains_analysis_charts_and_scoped_sheets(
    domain_fixture,
):
    fixture = domain_fixture
    response = client.get(
        "/api/v1/reporting/monthly-management/export",
        params={
            "year": 2026,
            "month": 6,
            "academic_year_id": str(fixture["year"].id),
            "school_id": str(fixture["school_one"].id),
            "file_format": "xlsx",
        },
        headers=_headers(fixture["platform_owner_token"]),
    )

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert response.headers["content-disposition"].endswith(
        'filename="monthly-management-2026-06-report.xlsx"'
    )

    workbook = load_workbook(io.BytesIO(response.content))
    assert {
        "Summary",
        "Monthly overview",
        "School breakdown",
        "Assessment events",
        "Metric definitions",
    } <= set(workbook.sheetnames)
    assert len(workbook["Summary"]._charts) >= 3

    overview = workbook["Monthly overview"]
    overview_rows = list(overview.iter_rows(min_row=6, values_only=True))
    metrics = {row[0]: row[1] for row in overview_rows if row[0] is not None}
    analysis = [row[1] for row in overview_rows if row[0] == "Analysis"]
    assert metrics["Sessions completed"] == 4
    assert metrics["Total sessions"] == 6
    assert metrics["Assessment events"] == 1
    assert "Attendance (%)" in metrics
    assert any("4 of 6 sessions were completed" in item for item in analysis)

    school_sheet = workbook["School breakdown"]
    school_values = [
        cell.value
        for row in school_sheet.iter_rows()
        for cell in row
        if cell.value is not None
    ]
    assert fixture["school_one"].school_name in school_values
    assert fixture["school_two"].school_name not in school_values

    assessment_sheet = workbook["Assessment events"]
    assessment_values = [
        cell.value
        for row in assessment_sheet.iter_rows()
        for cell in row
        if cell.value is not None
    ]
    assert "Reporting Baseline" in assessment_values
    assert str(fixture["assessments"][0].id) not in str(assessment_values)
    assert str(fixture["school_one"].id) not in str(school_values)


def test_monthly_management_pdf_export_returns_a_pdf(domain_fixture):
    fixture = domain_fixture
    response = client.get(
        "/api/v1/reporting/monthly-management/export",
        params={
            "year": 2026,
            "month": 6,
            "academic_year_id": str(fixture["year"].id),
            "school_id": str(fixture["school_one"].id),
            "file_format": "pdf",
        },
        headers=_headers(fixture["platform_owner_token"]),
    )

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.headers["content-disposition"].endswith(
        'filename="monthly-management-2026-06-report.pdf"'
    )
    assert response.content.startswith(b"%PDF")


def test_monthly_management_export_requires_export_permission(domain_fixture):
    fixture = domain_fixture
    response = client.get(
        "/api/v1/reporting/monthly-management/export",
        params={
            "year": 2026,
            "month": 6,
            "academic_year_id": str(fixture["year"].id),
            "file_format": "xlsx",
        },
        headers=_headers(fixture["viewer_token"]),
    )

    assert response.status_code == 403


def test_monthly_management_export_cannot_cross_school_scope(domain_fixture):
    fixture = domain_fixture
    response = client.get(
        "/api/v1/reporting/monthly-management/export",
        params={
            "year": 2026,
            "month": 6,
            "academic_year_id": str(fixture["year"].id),
            "school_id": str(fixture["school_two"].id),
            "file_format": "xlsx",
        },
        headers=_headers(fixture["viewer_token"]),
    )

    assert response.status_code == 403


def test_monthly_management_xlsx_export_explains_empty_assessment_section(
    domain_fixture,
):
    fixture = domain_fixture
    response = client.get(
        "/api/v1/reporting/monthly-management/export",
        params={
            "year": 2026,
            "month": 7,
            "academic_year_id": str(fixture["year"].id),
            "school_id": str(fixture["school_one"].id),
            "file_format": "xlsx",
        },
        headers=_headers(fixture["platform_owner_token"]),
    )

    assert response.status_code == 200, response.text
    workbook = load_workbook(io.BytesIO(response.content))
    assert workbook["Assessment events"]["A1"].value == (
        "No records available for the selected scope"
    )


def test_monthly_management_export_rejects_csv_and_invalid_month(
    domain_fixture,
):
    fixture = domain_fixture
    headers = _headers(fixture["platform_owner_token"])
    base_params = {
        "year": 2026,
        "month": 6,
        "academic_year_id": str(fixture["year"].id),
    }
    unsupported_format = client.get(
        "/api/v1/reporting/monthly-management/export",
        params={**base_params, "file_format": "csv"},
        headers=headers,
    )
    invalid_month = client.get(
        "/api/v1/reporting/monthly-management/export",
        params={**base_params, "month": 13, "file_format": "xlsx"},
        headers=headers,
    )

    assert unsupported_format.status_code == 422
    assert invalid_month.status_code == 422
