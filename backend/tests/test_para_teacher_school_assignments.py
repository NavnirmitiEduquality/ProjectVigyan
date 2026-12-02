from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import Role, School, User, UserRole
from tests.a2.test_user_management_api import make_api_user


@pytest.fixture
def client(reporting_db):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def authorized_api(client, reporting_db):
    user, token = make_api_user(reporting_db)
    return client, user, {"Authorization": f"Bearer {token}"}


def give_project_wide_access(db, user: User, role_code: str = "SYSTEM_ADMIN") -> None:
    role = db.query(Role).filter(Role.code == role_code).one()
    existing = (
        db.query(UserRole)
        .filter(UserRole.user_id == user.id, UserRole.role_id == role.id)
        .first()
    )
    if existing is None:
        db.add(UserRole(user_id=user.id, role_id=role.id, is_active=True))
    else:
        existing.is_active = True
    db.flush()


def create_para_teacher(db, suffix: str) -> User:
    role = db.query(Role).filter(Role.code == "PARA_TEACHER").one()
    teacher = User(
        user_code=f"PT{suffix[-8:].upper()}",
        account_category="PARA_TEACHER",
        full_name=f"Para Teacher {suffix[:6]}",
        email=f"{suffix}@example.com",
        password_hash="test-only-hash",
        status="ACTIVE",
        data_origin="TEST",
    )
    db.add(teacher)
    db.flush()
    db.add(UserRole(user_id=teacher.id, role_id=role.id, is_active=True))
    db.flush()
    return teacher


def create_school(db, suffix: str) -> School:
    school = School(
        school_code=f"S{suffix[:8].upper()}",
        school_name=f"Assignment School {suffix[:6]}",
        status="ACTIVE",
        data_origin="TEST",
    )
    db.add(school)
    db.flush()
    return school


def test_assign_para_teacher_school_and_prevent_second_teacher(
    authorized_api,
    reporting_db,
):
    client, actor, headers = authorized_api
    give_project_wide_access(reporting_db, actor)
    suffix = uuid4().hex
    first_teacher = create_para_teacher(reporting_db, suffix + "a")
    second_teacher = create_para_teacher(reporting_db, suffix + "b")
    school = create_school(reporting_db, suffix)

    assigned = client.post(
        f"/api/v1/users/para-teachers/{first_teacher.id}/school-assignments",
        headers=headers,
        json={"school_id": str(school.id)},
    )
    assert assigned.status_code == 201, assigned.text
    assert assigned.json()["teacher_id"] == str(first_teacher.id)
    assert assigned.json()["school_id"] == str(school.id)
    assert reporting_db.get(School, school.id).para_teacher_id == first_teacher.id

    conflict = client.post(
        f"/api/v1/users/para-teachers/{second_teacher.id}/school-assignments",
        headers=headers,
        json={"school_id": str(school.id)},
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "SCHOOL_ALREADY_ASSIGNED"
    assert first_teacher.full_name in conflict.json()["detail"]["message"]
    assert reporting_db.get(School, school.id).para_teacher_id == first_teacher.id

    listed = client.get(
        "/api/v1/users/para-teachers/school-assignments",
        headers=headers,
    )
    assert listed.status_code == 200
    assert any(item["school_id"] == str(school.id) for item in listed.json())


def test_unassign_para_teacher_school_and_allow_reassignment(
    authorized_api,
    reporting_db,
):
    client, actor, headers = authorized_api
    give_project_wide_access(reporting_db, actor)
    suffix = uuid4().hex
    first_teacher = create_para_teacher(reporting_db, suffix + "a")
    second_teacher = create_para_teacher(reporting_db, suffix + "b")
    school = create_school(reporting_db, suffix)
    reporting_db.flush()

    assigned = client.post(
        f"/api/v1/users/para-teachers/{first_teacher.id}/school-assignments",
        headers=headers,
        json={"school_id": str(school.id)},
    )
    assert assigned.status_code == 201, assigned.text

    unassigned = client.delete(
        f"/api/v1/users/para-teachers/{first_teacher.id}"
        f"/school-assignments/{school.id}",
        headers=headers,
    )
    assert unassigned.status_code == 204
    assert reporting_db.get(School, school.id).para_teacher_id is None

    reassigned = client.post(
        f"/api/v1/users/para-teachers/{second_teacher.id}/school-assignments",
        headers=headers,
        json={"school_id": str(school.id)},
    )
    assert reassigned.status_code == 201, reassigned.text
    assert reporting_db.get(School, school.id).para_teacher_id == second_teacher.id


def test_para_teacher_role_cannot_be_removed_while_school_assigned(
    authorized_api,
    reporting_db,
):
    client, actor, headers = authorized_api
    give_project_wide_access(reporting_db, actor, "PLATFORM_OWNER")
    suffix = uuid4().hex
    teacher = create_para_teacher(reporting_db, suffix)
    school = create_school(reporting_db, suffix)
    para_role = reporting_db.query(Role).filter(Role.code == "PARA_TEACHER").one()
    reporting_db.flush()

    assigned = client.post(
        f"/api/v1/users/para-teachers/{teacher.id}/school-assignments",
        headers=headers,
        json={"school_id": str(school.id)},
    )
    assert assigned.status_code == 201, assigned.text

    response = client.delete(
        f"/api/v1/users/{teacher.id}/roles/{para_role.id}",
        headers=headers,
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "PARA_TEACHER_STILL_ASSIGNED"


def test_assignment_rejects_non_para_teacher_users(
    authorized_api,
    reporting_db,
):
    client, actor, headers = authorized_api
    give_project_wide_access(reporting_db, actor)
    suffix = uuid4().hex
    user = User(
        user_code=f"DM{suffix[:8].upper()}",
        account_category="DATA_MANAGER",
        full_name="Data Manager",
        email=f"{suffix}@example.com",
        password_hash="test-only-hash",
        status="ACTIVE",
        data_origin="TEST",
    )
    school = create_school(reporting_db, suffix)
    reporting_db.add(user)
    reporting_db.flush()
    reporting_db.commit()

    response = client.post(
        f"/api/v1/users/para-teachers/{user.id}/school-assignments",
        headers=headers,
        json={"school_id": str(school.id)},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["message"] == (
        "Select an active user with the Para-Teacher role."
    )
    assert reporting_db.get(School, school.id).para_teacher_id is None
