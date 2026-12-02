from datetime import date, time, timedelta
import os
import uuid

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import (
    ClassDivision,
    Role,
    School,
    SessionPlanItem,
    SessionPlanWeek,
    TeachingSession,
    User,
    UserAssignment,
    UserRole,
)
from app.models.session_topic_progress import SessionTopicProgress
from app.models.topic import Topic
from app.services.auth_service import hash_password


load_dotenv()

DEMO_PASSWORD = os.getenv("DEMO_USER_PASSWORD")

if not DEMO_PASSWORD:
    raise RuntimeError(
        "DEMO_USER_PASSWORD must be configured in .env "
        "before running topic-progress API tests."
    )


client = TestClient(app)

TEACHER_EMAIL = None
OTHER_TEACHER_EMAIL = None


@pytest.fixture(scope="module", autouse=True)
def topic_progress_api_test_environment():
    """
    Create two isolated TEST schools and authenticated para-teachers.
    """
    global TEACHER_EMAIL, OTHER_TEACHER_EMAIL

    db = SessionLocal()
    suffix = uuid.uuid4().hex[:12]

    school_ids = []
    teacher_ids = []
    division_ids = []

    teacher_configs = {
        "TP001": {
            "email": f"tp001-{suffix}@test.vigyan.com",
            "school_code": f"TP1-{suffix}",
        },
        "TP002": {
            "email": f"tp002-{suffix}@test.vigyan.com",
            "school_code": f"TP2-{suffix}",
        },
    }

    try:
        teacher_role = (
            db.query(Role)
            .filter(Role.code == "PARA_TEACHER")
            .first()
        )

        assert teacher_role is not None, (
            "PARA_TEACHER role must be seeded."
        )

        for code, config in teacher_configs.items():
            school = School(
                school_code=config["school_code"],
                school_name=f"Topic Progress API {code} Test School",
                status="ACTIVE",
                data_origin="TEST",
            )
            db.add(school)
            db.flush()
            school_ids.append(school.id)

            division = ClassDivision(
                school_id=school.id,
                class_level=5,
                division="A",
                status="ACTIVE",
                data_origin="TEST",
            )
            db.add(division)
            db.flush()
            division_ids.append(division.id)

            teacher = User(
                user_code=f"API-{code}-{suffix}",
                account_category="PARA_TEACHER",
                full_name=f"Topic Progress API Test {code}",
                email=config["email"],
                password_hash=hash_password(DEMO_PASSWORD),
                status="ACTIVE",
                data_origin="TEST",
            )
            db.add(teacher)
            db.flush()
            teacher_ids.append(teacher.id)

            db.add_all([
                UserRole(
                    user_id=teacher.id,
                    role_id=teacher_role.id,
                    is_active=True,
                ),
                UserAssignment(
                    user_id=teacher.id,
                    scope_type="SCHOOL",
                    school_id=school.id,
                    start_date=date(2026, 1, 1),
                    end_date=None,
                    is_active=True,
                ),
            ])

        db.commit()

        TEACHER_EMAIL = teacher_configs["TP001"]["email"]
        OTHER_TEACHER_EMAIL = teacher_configs["TP002"]["email"]

        print(
            "\nCreated isolated TEST topic-progress API environment "
            f"({suffix})."
        )

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()

    yield

    _cleanup_topic_progress_api_state(teacher_ids)

    cleanup_db = SessionLocal()

    try:
        cleanup_db.query(UserAssignment).filter(
            UserAssignment.user_id.in_(teacher_ids)
        ).delete(synchronize_session=False)

        cleanup_db.query(UserRole).filter(
            UserRole.user_id.in_(teacher_ids)
        ).delete(synchronize_session=False)

        cleanup_db.query(ClassDivision).filter(
            ClassDivision.id.in_(division_ids)
        ).delete(synchronize_session=False)

        cleanup_db.query(User).filter(
            User.id.in_(teacher_ids)
        ).delete(synchronize_session=False)

        cleanup_db.query(School).filter(
            School.id.in_(school_ids)
        ).delete(synchronize_session=False)

        cleanup_db.commit()

        print(
            "\nRemoved isolated TEST topic-progress API environment."
        )

    except Exception:
        cleanup_db.rollback()
        raise

    finally:
        cleanup_db.close()


def _cleanup_topic_progress_api_state(teacher_ids):
    db = SessionLocal()

    try:
        weeks = (
            db.query(SessionPlanWeek)
            .filter(
                SessionPlanWeek.para_teacher_id.in_(teacher_ids)
            )
            .all()
        )
        week_ids = [week.id for week in weeks]

        if not week_ids:
            return

        items = (
            db.query(SessionPlanItem)
            .filter(
                SessionPlanItem.session_plan_week_id.in_(week_ids)
            )
            .all()
        )
        item_ids = [item.id for item in items]

        if item_ids:
            sessions = (
                db.query(TeachingSession)
                .filter(
                    TeachingSession.session_plan_item_id.in_(item_ids)
                )
                .all()
            )
            session_ids = [session.id for session in sessions]

            if session_ids:
                db.query(SessionTopicProgress).filter(
                    SessionTopicProgress.teaching_session_id.in_(
                        session_ids
                    )
                ).delete(synchronize_session=False)

                db.query(TeachingSession).filter(
                    TeachingSession.id.in_(session_ids)
                ).delete(synchronize_session=False)

            db.query(SessionPlanItem).filter(
                SessionPlanItem.id.in_(item_ids)
            ).delete(synchronize_session=False)

        db.query(SessionPlanWeek).filter(
            SessionPlanWeek.id.in_(week_ids)
        ).delete(synchronize_session=False)

        db.query(Topic).filter(
            Topic.created_by.in_(teacher_ids)
        ).delete(synchronize_session=False)

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def login(email: str) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": DEMO_PASSWORD,
        },
    )

    assert response.status_code == 200, response.text

    return response.json()["session_token"]


@pytest.fixture(scope="module")
def teacher_token():
    return login(TEACHER_EMAIL)


@pytest.fixture(scope="module")
def other_teacher_token():
    return login(OTHER_TEACHER_EMAIL)


def create_teaching_session(
    *,
    teacher_email=None,
    session_status="IN_PROGRESS",
):
    """
    Create a planned teaching session for one of the isolated teachers.
    """
    if teacher_email is None:
        teacher_email = TEACHER_EMAIL

    db = SessionLocal()

    try:
        teacher = (
            db.query(User)
            .filter(User.email == teacher_email)
            .first()
        )
        assert teacher is not None

        assignment = (
            db.query(UserAssignment)
            .filter(
                UserAssignment.user_id == teacher.id,
                UserAssignment.is_active.is_(True),
            )
            .first()
        )
        assert assignment is not None

        division = (
            db.query(ClassDivision)
            .filter(
                ClassDivision.school_id == assignment.school_id
            )
            .first()
        )
        assert division is not None

        topic = Topic(
            class_division_id=division.id,
            name=f"API Topic {uuid.uuid4().hex[:8]}",
            created_by=teacher.id,
            is_active=True,
            data_origin="TEST",
        )
        db.add(topic)
        db.flush()

        latest_week = (
            db.query(SessionPlanWeek)
            .filter(
                SessionPlanWeek.para_teacher_id == teacher.id
            )
            .order_by(SessionPlanWeek.week_start_date.desc())
            .first()
        )

        week_start = (
            latest_week.week_start_date + timedelta(days=7)
            if latest_week
            else date(2026, 10, 5)
        )

        week = SessionPlanWeek(
            para_teacher_id=teacher.id,
            week_start_date=week_start,
            week_end_date=week_start + timedelta(days=6),
            data_origin="TEST",
        )
        db.add(week)
        db.flush()

        plan_item = SessionPlanItem(
            session_plan_week_id=week.id,
            class_division_id=division.id,
            topic_id=topic.id,
            planned_date=week_start,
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
            session_date=week_start,
            planned_start_time=time(10, 0),
            planned_end_time=time(10, 45),
            status=session_status,
            data_origin="TEST",
        )
        db.add(teaching_session)
        db.commit()

        return teaching_session.id

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def progress_url(session_id):
    return f"/api/v1/sessions/{session_id}/topic-progress"


def test_topics_cannot_be_created_across_schools(other_teacher_token):
    session_id = create_teaching_session()
    class_division_id = get_session_class_division_id(session_id)

    response = client.post(
        "/api/v1/session-plans/topics",
        headers=auth_headers(other_teacher_token),
        json={
            "class_division_id": class_division_id,
            "name": "Unauthorized topic",
        },
    )

    assert response.status_code == 403


def test_topic_progress_details_requires_authentication():
    response = client.get(progress_url(uuid.uuid4()))
    assert response.status_code in (401, 403)


def test_topic_progress_details_returns_planned_topic(teacher_token):
    session_id = create_teaching_session()

    response = client.get(
        progress_url(session_id),
        headers=auth_headers(teacher_token),
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["topic_id"]
    assert body["topic_name"].startswith("API Topic ")
    assert body["progress_status"] is None


def test_topic_progress_details_rejects_cross_school_access(other_teacher_token):
    session_id = create_teaching_session()

    response = client.get(
        progress_url(session_id),
        headers=auth_headers(other_teacher_token),
    )

    assert response.status_code == 403


def test_topic_progress_details_returns_saved_progress(teacher_token):
    session_id = create_teaching_session()
    update_response = client.patch(
        progress_url(session_id),
        headers=auth_headers(teacher_token),
        json={
            "progress_status": "COMPLETED",
            "progress_notes": "Topic completed.",
        },
    )
    assert update_response.status_code == 200, update_response.text

    response = client.get(
        progress_url(session_id),
        headers=auth_headers(teacher_token),
    )

    assert response.status_code == 200, response.text
    assert response.json()["progress_status"] == "COMPLETED"
    assert response.json()["progress_notes"] == "Topic completed."


def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


def get_session_class_division_id(session_id):
    db = SessionLocal()
    try:
        teaching_session = db.get(TeachingSession, session_id)
        assert teaching_session is not None
        return str(teaching_session.class_division_id)
    finally:
        db.close()


def test_topics_can_be_created_and_listed_for_class(teacher_token):
    session_id = create_teaching_session()
    class_division_id = get_session_class_division_id(session_id)

    create_response = client.post(
        "/api/v1/session-plans/topics",
        headers=auth_headers(teacher_token),
        json={
            "class_division_id": class_division_id,
            "name": "Fractions",
            "description": "Fractions and equivalent values",
        },
    )
    assert create_response.status_code == 201, create_response.text
    topic = create_response.json()

    list_response = client.get(
        "/api/v1/session-plans/topics",
        params={"class_division_id": class_division_id},
        headers=auth_headers(teacher_token),
    )

    assert list_response.status_code == 200, list_response.text
    assert topic in list_response.json()


def test_topics_cannot_be_listed_across_schools(other_teacher_token):
    session_id = create_teaching_session()
    class_division_id = get_session_class_division_id(session_id)

    response = client.get(
        "/api/v1/session-plans/topics",
        params={"class_division_id": class_division_id},
        headers=auth_headers(other_teacher_token),
    )

    assert response.status_code == 403


def test_topic_progress_requires_authentication():
    response = client.patch(
        progress_url(uuid.uuid4()),
        json={"progress_status": "IN_PROGRESS"},
    )

    assert response.status_code in (401, 403)


def test_topic_progress_creates_record(teacher_token):
    session_id = create_teaching_session()

    response = client.patch(
        progress_url(session_id),
        headers=auth_headers(teacher_token),
        json={
            "progress_status": "IN_PROGRESS",
            "progress_notes": "Continue in the next session.",
        },
    )

    assert response.status_code == 200, response.text

    body = response.json()
    assert body["teaching_session_id"] == str(session_id)
    assert body["progress_status"] == "IN_PROGRESS"
    assert body["progress_notes"] == "Continue in the next session."
    assert body["data_origin"] == "TEST"


def test_topic_progress_updates_existing_record(teacher_token):
    session_id = create_teaching_session()

    first_response = client.patch(
        progress_url(session_id),
        headers=auth_headers(teacher_token),
        json={
            "progress_status": "IN_PROGRESS",
            "progress_notes": "Initial update",
        },
    )
    assert first_response.status_code == 200, first_response.text

    first_body = first_response.json()

    second_response = client.patch(
        progress_url(session_id),
        headers=auth_headers(teacher_token),
        json={
            "progress_status": "COMPLETED",
            "progress_notes": "Topic completed.",
        },
    )
    assert second_response.status_code == 200, second_response.text

    second_body = second_response.json()

    assert second_body["id"] == first_body["id"]
    assert second_body["progress_status"] == "COMPLETED"
    assert second_body["progress_notes"] == "Topic completed."


def test_topic_progress_returns_404_for_missing_session(teacher_token):
    response = client.patch(
        progress_url(uuid.uuid4()),
        headers=auth_headers(teacher_token),
        json={"progress_status": "IN_PROGRESS"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Teaching session not found."


def test_topic_progress_rejects_ineligible_session(teacher_token):
    session_id = create_teaching_session(
        session_status="COMPLETED",
    )

    response = client.patch(
        progress_url(session_id),
        headers=auth_headers(teacher_token),
        json={"progress_status": "IN_PROGRESS"},
    )

    assert response.status_code == 409
    assert (
        response.json()["detail"]
        == "Topic progress can only be recorded for an in-progress session."
    )


def test_topic_progress_rejects_invalid_status(teacher_token):
    session_id = create_teaching_session()

    response = client.patch(
        progress_url(session_id),
        headers=auth_headers(teacher_token),
        json={"progress_status": "NOT_STARTED"},
    )

    assert response.status_code == 422


def test_topic_progress_rejects_oversized_notes(teacher_token):
    session_id = create_teaching_session()

    response = client.patch(
        progress_url(session_id),
        headers=auth_headers(teacher_token),
        json={
            "progress_status": "IN_PROGRESS",
            "progress_notes": "x" * 2001,
        },
    )

    assert response.status_code == 422


def test_topic_progress_rejects_cross_school_access(other_teacher_token):
    session_id = create_teaching_session()

    response = client.patch(
        progress_url(session_id),
        headers=auth_headers(other_teacher_token),
        json={"progress_status": "IN_PROGRESS"},
    )

    assert response.status_code == 403
