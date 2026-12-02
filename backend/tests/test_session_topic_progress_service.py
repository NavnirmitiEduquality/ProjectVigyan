from datetime import date, time
from uuid import uuid4

import pytest

from app.database import SessionLocal
from app.models import (
    SessionPlanItem,
    SessionPlanWeek,
    TeachingSession,
)
from app.services.session_plan.service import SessionPlanService
from app.services.session_topic_progress_service import (
    SessionTopicProgressNotEligibleError,
    SessionTopicProgressService,
    SessionTopicProgressTopicError,
)
from app.models.session_topic_progress import SessionTopicProgress

from tests.test_session_plan_service import (
    create_para_teacher,
    create_topic,
    get_demo_class_divisions,
    monday,
)


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def create_planned_teaching_session(
    db,
    *,
    topic_active=True,
    session_status="IN_PROGRESS",
):
    divisions = get_demo_class_divisions(db, 1)
    division = divisions[0]

    teacher = create_para_teacher(
        db,
        school_id=division.school_id,
    )

    topic = create_topic(
        db,
        class_division_id=division.id,
        created_by=teacher,
        is_active=topic_active,
    )

    week = SessionPlanWeek(
        para_teacher_id=teacher.id,
        week_start_date=monday(),
        week_end_date=date(2026, 9, 27),
        data_origin="TEST",
    )
    db.add(week)
    db.flush()

    plan_item = SessionPlanItem(
        session_plan_week_id=week.id,
        class_division_id=division.id,
        topic_id=topic.id,
        planned_date=monday(),
        planned_start_time=time(10, 0),
        planned_end_time=time(10, 45),
        sequence_no=1,
        data_origin="TEST",
    )
    db.add(plan_item)
    db.flush()

    teaching_session = TeachingSession(
        session_plan_item_id=plan_item.id,
        class_division_id=division.id,
        para_teacher_id=teacher.id,
        session_date=monday(),
        planned_start_time=time(10, 0),
        planned_end_time=time(10, 45),
        status=session_status,
        data_origin="TEST",
    )
    db.add(teaching_session)
    db.flush()

    return teaching_session, topic, teacher


def test_record_progress_creates_record_from_planned_session(db):
    service = SessionTopicProgressService()

    teaching_session, topic, teacher = (
        create_planned_teaching_session(db)
    )

    progress = service.record_progress(
        db,
        teaching_session_id=teaching_session.id,
        progress_status="IN_PROGRESS",
        progress_notes="Continue next session.",
    )

    assert progress.teaching_session_id == teaching_session.id
    assert progress.topic_id == topic.id
    assert progress.para_teacher_id == teacher.id
    assert progress.progress_status == "IN_PROGRESS"
    assert progress.progress_notes == "Continue next session."
    assert progress.data_origin == "TEST"


def test_record_progress_updates_existing_record(db):
    service = SessionTopicProgressService()

    teaching_session, topic, teacher = (
        create_planned_teaching_session(db)
    )

    first = service.record_progress(
        db,
        teaching_session_id=teaching_session.id,
        progress_status="IN_PROGRESS",
        progress_notes="First update",
    )

    second = service.record_progress(
        db,
        teaching_session_id=teaching_session.id,
        progress_status="COMPLETED",
        progress_notes="Topic completed",
    )

    assert second.id == first.id
    assert second.topic_id == topic.id
    assert second.para_teacher_id == teacher.id
    assert second.progress_status == "COMPLETED"
    assert second.progress_notes == "Topic completed"

    assert (
        db.query(SessionTopicProgress)
        .filter(
            SessionTopicProgress.teaching_session_id
            == teaching_session.id
        )
        .count()
        == 1
    )


def test_record_progress_rejects_inactive_topic_without_existing_progress(db):
    service = SessionTopicProgressService()

    teaching_session, _, _ = create_planned_teaching_session(
        db,
        topic_active=False,
    )

    with pytest.raises(SessionTopicProgressTopicError):
        service.record_progress(
            db,
            teaching_session_id=teaching_session.id,
            progress_status="IN_PROGRESS",
        )


def test_record_progress_allows_existing_progress_after_topic_deactivation(db):
    service = SessionTopicProgressService()

    teaching_session, topic, _ = (
        create_planned_teaching_session(db)
    )

    first = service.record_progress(
        db,
        teaching_session_id=teaching_session.id,
        progress_status="IN_PROGRESS",
    )

    topic.is_active = False
    db.flush()

    second = service.record_progress(
        db,
        teaching_session_id=teaching_session.id,
        progress_status="COMPLETED",
        progress_notes="Completed after deactivation.",
    )

    assert second.id == first.id
    assert second.progress_status == "COMPLETED"
    assert second.topic_id == topic.id


@pytest.mark.parametrize(
    "session_status",
    ["PLANNED", "COMPLETED", "CANCELLED"],
)
def test_record_progress_rejects_session_not_in_progress(
    db,
    session_status,
):
    service = SessionTopicProgressService()

    teaching_session, _, _ = create_planned_teaching_session(
        db,
        session_status=session_status,
    )

    with pytest.raises(SessionTopicProgressNotEligibleError):
        service.record_progress(
            db,
            teaching_session_id=teaching_session.id,
            progress_status="IN_PROGRESS",
        )
