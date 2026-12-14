from datetime import date
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.models import ClassroomObservation, STEMInspection
from app.models.user import UserAssignment
from app.routers import observations as router


def test_para_teacher_cannot_view_another_users_observation(monkeypatch):
    current_user = Mock()
    current_user.id = uuid4()

    record = Mock(spec=ClassroomObservation)
    record.observer_id = uuid4()
    record.school_id = uuid4()

    db = Mock()
    monkeypatch.setattr(
        router,
        "get_user_role_codes",
        lambda user, session: {"PARA_TEACHER"},
    )

    assert router._can_view_record(record, current_user, db) is False



def test_stem_coordinator_can_view_observation_across_schools(monkeypatch):
    current_user = Mock()
    current_user.id = uuid4()

    record = Mock(spec=ClassroomObservation)
    record.school_id = uuid4()

    db = Mock()
    monkeypatch.setattr(
        router,
        "get_user_role_codes",
        lambda user, session: {"STEM_COORDINATOR"},
    )
    monkeypatch.setattr(
        router,
        "get_authorized_school_ids",
        lambda user, session: None,
    )

    assert router._can_view_record(record, current_user, db) is True


def test_stem_coordinator_can_view_inspection_across_schools(monkeypatch):
    current_user = Mock()
    current_user.id = uuid4()

    record = Mock(spec=STEMInspection)
    record.school_id = uuid4()

    db = Mock()
    monkeypatch.setattr(
        router,
        "get_user_role_codes",
        lambda user, session: {"STEM_COORDINATOR"},
    )
    monkeypatch.setattr(
        router,
        "get_authorized_school_ids",
        lambda user, session: None,
    )

    assert router._can_view_record(record, current_user, db) is True


def test_user_cannot_submit_another_users_observation_report(monkeypatch):
    record_id = uuid4()
    current_user = Mock()
    current_user.id = uuid4()

    record = Mock(spec=ClassroomObservation)
    record.observer_id = uuid4()
    record.report = Mock()

    db = Mock()
    monkeypatch.setattr(
        router,
        "_report_context",
        lambda session, kind, requested_id: (record, record.report),
    )
    monkeypatch.setattr(
        router,
        "_can_view_record",
        lambda record, user, session: True,
    )

    with pytest.raises(HTTPException) as exc_info:
        router._submit_report(
            "observation",
            record_id,
            current_user,
            db,
            link="https://example.com/report",
            sharing_confirmed=True,
        )

    assert exc_info.value.status_code == 403
    assert "not authorized to submit" in exc_info.value.detail
    db.commit.assert_not_called()


def test_user_cannot_submit_another_users_inspection_report(monkeypatch):
    record_id = uuid4()
    current_user = Mock()
    current_user.id = uuid4()

    record = Mock(spec=STEMInspection)
    record.inspector_id = uuid4()
    record.report = Mock()

    db = Mock()
    monkeypatch.setattr(
        router,
        "_report_context",
        lambda session, kind, requested_id: (record, record.report),
    )
    monkeypatch.setattr(
        router,
        "_can_view_record",
        lambda record, user, session: True,
    )

    with pytest.raises(HTTPException) as exc_info:
        router._submit_report(
            "inspection",
            record_id,
            current_user,
            db,
            link="https://example.com/report",
            sharing_confirmed=True,
        )

    assert exc_info.value.status_code == 403
    assert "not authorized to submit" in exc_info.value.detail
    db.commit.assert_not_called()


def test_pending_notifications_excludes_completed_reports(monkeypatch):
    current_user = Mock()
    current_user.id = uuid4()

    record_id = uuid4()
    notification = Mock()
    notification.id = uuid4()
    notification.observation_id = record_id
    notification.inspection_id = None
    notification.message = "Report pending"
    notification.is_read = False

    record = Mock(spec=ClassroomObservation)
    record.report.status = "COMPLETE"

    db = Mock()
    db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [
        notification
    ]
    db.get.return_value = record

    monkeypatch.setattr(
        router,
        "_can_view_record",
        lambda record, user, session: True,
    )

    result = router.pending_notifications(current_user, db)

    assert result == []


def test_pending_notifications_excludes_unauthorized_records(monkeypatch):
    current_user = Mock()
    current_user.id = uuid4()

    record_id = uuid4()
    notification = Mock()
    notification.id = uuid4()
    notification.observation_id = record_id
    notification.inspection_id = None
    notification.message = "Report pending"
    notification.is_read = False

    record = Mock(spec=ClassroomObservation)
    record.report.status = "PENDING"

    db = Mock()
    db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [
        notification
    ]
    db.get.return_value = record

    monkeypatch.setattr(
        router,
        "_can_view_record",
        lambda record, user, session: False,
    )

    result = router.pending_notifications(current_user, db)

    assert result == []


def test_planning_notifications_returns_only_query_results_for_current_user(
    monkeypatch,
):
    from datetime import date, datetime, timezone

    current_user = Mock()
    current_user.id = uuid4()

    notification = Mock()
    notification.id = uuid4()
    notification.notification_type = "WEEKLY_PLANNING_NONCOMPLIANCE"
    notification.para_teacher_id = uuid4()
    notification.session_plan_item_id = None
    notification.week_start_date = date(2026, 10, 19)
    notification.message = "Weekly planning shortfall"
    notification.is_read = False
    notification.created_at = datetime.now(timezone.utc)

    db = Mock()
    db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [
        notification
    ]

    result = router.planning_notifications(current_user, db)

    assert len(result) == 1
    assert result[0] == {
        "id": notification.id,
        "notification_type": notification.notification_type,
        "para_teacher_id": notification.para_teacher_id,
        "session_plan_item_id": None,
        "week_start_date": date(2026, 10, 19),
        "message": "Weekly planning shortfall",
        "is_read": False,
        "created_at": notification.created_at,
    }

    db.query.assert_called_once_with(router.PlanningNotification)
    filtered_query = db.query.return_value.filter.return_value
    filtered_query.order_by.assert_called_once()
    assert filtered_query.order_by.call_count == 1


def test_planning_notifications_returns_empty_list_when_none_exist():
    current_user = Mock()
    current_user.id = uuid4()

    db = Mock()
    db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []

    assert router.planning_notifications(current_user, db) == []


@pytest.mark.parametrize(
    ("kind", "model_cls", "expected_category"),
    [
        ("observation", ClassroomObservation, "CLASSROOM_OBSERVATION"),
        ("inspection", STEMInspection, "STEM_INSPECTION"),
    ],
)
def test_photo_response_streams_authorized_jpeg(
    monkeypatch, kind, model_cls, expected_category
):
    record_id = uuid4()
    photo_id = uuid4()
    current_user = Mock()
    current_user.id = uuid4()

    record = Mock(spec=model_cls)
    record.photo_id = photo_id
    photo = Mock()
    photo.photo_category = expected_category
    photo.content_type = "image/jpeg"
    photo.storage_key = "sample-key.jpg"

    db = Mock()
    db.get.side_effect = lambda model, key: (
        record if model is model_cls and key == record_id else photo
    )
    monkeypatch.setattr(router, "_can_view_record", lambda rec, user, session: True)

    service = Mock()
    service.photo_service.read_photo.return_value = b"\xff\xd8\xffjpeg"
    monkeypatch.setattr(router, "_service", lambda: service)

    response = router._photo_response(kind, record_id, current_user, db)

    assert response.status_code == 200
    assert response.media_type == "image/jpeg"
    assert response.body == b"\xff\xd8\xffjpeg"
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    service.photo_service.read_photo.assert_called_once_with("sample-key.jpg")


def test_photo_response_rejects_unauthorized_viewer(monkeypatch):
    record_id = uuid4()
    current_user = Mock()
    record = Mock(spec=ClassroomObservation)
    db = Mock()
    db.get.return_value = record
    monkeypatch.setattr(router, "_can_view_record", lambda rec, user, session: False)

    with pytest.raises(HTTPException) as exc_info:
        router._photo_response("observation", record_id, current_user, db)

    assert exc_info.value.status_code == 404


def test_photo_response_rejects_wrong_photo_category(monkeypatch):
    record_id = uuid4()
    photo_id = uuid4()
    current_user = Mock()
    record = Mock(spec=STEMInspection)
    record.photo_id = photo_id
    photo = Mock()
    photo.photo_category = "SESSION_EVIDENCE"
    photo.content_type = "image/jpeg"

    db = Mock()
    db.get.side_effect = lambda model, key: (
        record if model is STEMInspection else photo
    )
    monkeypatch.setattr(router, "_can_view_record", lambda rec, user, session: True)

    with pytest.raises(HTTPException) as exc_info:
        router._photo_response("inspection", record_id, current_user, db)

    assert exc_info.value.status_code == 404
