from datetime import date, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_current_user
from app.main import app
from app.models import (
    ClassDivision,
    Permission,
    Role,
    RolePermission,
    School,
    SchoolTeacher,
    SchoolTeacherSubject,
    User,
    UserAssignment,
    UserRole,
)


@pytest.fixture
def client(reporting_db):
    with TestClient(app) as test_client:
        yield test_client


def _role(db, code: str) -> Role:
    role = db.query(Role).filter(Role.code == code).first()
    if role is None:
        role = Role(name=code.replace("_", " ").title(), code=code)
        db.add(role)
        db.flush()
    return role


def _user(
    db,
    *,
    name: str,
    role_code: str,
    permission_code: str | None = None,
    status: str = "ACTIVE",
) -> User:
    suffix = uuid4().hex
    user = User(
        user_code=f"LOOKUP-{suffix[:12]}",
        account_category=role_code,
        full_name=name,
        email=f"{suffix}@example.test",
        password_hash="test-hash",
        status=status,
        data_origin="TEST",
    )
    db.add(user)
    db.flush()

    role = _role(db, role_code)
    db.add(UserRole(user_id=user.id, role_id=role.id, is_active=True))

    if permission_code:
        permission = (
            db.query(Permission)
            .filter(Permission.code == permission_code)
            .first()
        )
        if permission is None:
            permission = Permission(
                name=permission_code,
                code=permission_code,
                module="test",
            )
            db.add(permission)
            db.flush()
        if not db.query(RolePermission).filter_by(
            role_id=role.id,
            permission_id=permission.id,
        ).first():
            db.add(RolePermission(role_id=role.id, permission_id=permission.id))

    db.flush()
    return user


def _school(db, name: str, *, status: str = "ACTIVE") -> School:
    suffix = uuid4().hex[:8]
    school = School(
        school_code=f"LOOK-{suffix}",
        school_name=name,
        status=status,
        data_origin="TEST",
    )
    db.add(school)
    db.flush()
    return school


def _assignment(
    db,
    user: User,
    school: School,
    *,
    active: bool = True,
    start_date: date | None = None,
    end_date: date | None = None,
) -> None:
    db.add(
        UserAssignment(
            user_id=user.id,
            scope_type="SCHOOL",
            school_id=school.id,
            start_date=start_date or date.today(),
            end_date=end_date,
            is_active=active,
        )
    )
    db.flush()


def _authenticate(monkeypatch, user: User) -> None:
    monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: user)


def test_observation_target_lookup_returns_assigned_active_teachers(
    client,
    reporting_db,
    monkeypatch,
):
    db = reporting_db
    school = _school(db, "Assigned School")
    other_school = _school(db, "Other School")
    caller = _user(
        db,
        name="Para Caller",
        role_code="PARA_TEACHER",
        permission_code="classroom_observation.create",
    )
    _assignment(db, caller, school)

    active_para = _user(
        db,
        name="Active Para",
        role_code="PARA_TEACHER",
    )
    _assignment(db, active_para, school)

    cross_school_para = _user(
        db,
        name="Other School Para",
        role_code="PARA_TEACHER",
    )
    _assignment(db, cross_school_para, other_school)

    inactive_para = _user(
        db,
        name="Disabled Para",
        role_code="PARA_TEACHER",
        status="DISABLED",
    )
    _assignment(db, inactive_para, school)

    unassigned_para = _user(
        db,
        name="Unassigned Para",
        role_code="PARA_TEACHER",
    )

    school_teacher = SchoolTeacher(
        full_name="Active School Teacher",
        school_id=school.id,
        status="ACTIVE",
        data_origin="TEST",
    )
    other_school_teacher = SchoolTeacher(
        full_name="Other School Teacher",
        school_id=other_school.id,
        status="ACTIVE",
        data_origin="TEST",
    )
    inactive_school_teacher = SchoolTeacher(
        full_name="Inactive School Teacher",
        school_id=school.id,
        status="INACTIVE",
        data_origin="TEST",
    )
    db.add_all([school_teacher, other_school_teacher, inactive_school_teacher])
    db.flush()
    db.add_all([
        SchoolTeacherSubject(
            school_teacher_id=school_teacher.id,
            subject="SCIENCE",
            is_active=True,
        ),
        SchoolTeacherSubject(
            school_teacher_id=school_teacher.id,
            subject="EVS",
            is_active=False,
        ),
        SchoolTeacherSubject(
            school_teacher_id=other_school_teacher.id,
            subject="SCIENCE",
            is_active=True,
        ),
        SchoolTeacherSubject(
            school_teacher_id=inactive_school_teacher.id,
            subject="EVS",
            is_active=True,
        ),
    ])
    db.flush()
    _authenticate(monkeypatch, caller)

    response = client.get("/api/v1/observations/eligible-targets")

    assert response.status_code == 200, response.text
    targets = response.json()
    assert {(item["teacher_type"], item["full_name"]) for item in targets} == {
        ("PARA_TEACHER", "Active Para"),
        ("SCHOOL_TEACHER", "Active School Teacher"),
    }
    assert all(item["school_id"] == str(school.id) for item in targets)
    assert all(
        set(item) == {
            "teacher_type",
            "id",
            "full_name",
            "school_id",
            "school_name",
            "subjects",
        }
        for item in targets
    )
    school_target = next(
        item for item in targets if item["teacher_type"] == "SCHOOL_TEACHER"
    )
    assert school_target["subjects"] == ["SCIENCE"]


@pytest.mark.parametrize(
    ("path", "permission_code"),
    [
        (
            "/api/v1/observations/eligible-targets",
            "classroom_observation.create",
        ),
        (
            "/api/v1/inspections/eligible-para-teachers",
            "stem_inspection.create",
        ),
    ],
)
def test_target_lookup_rejects_role_without_required_permission(
    path,
    permission_code,
    client,
    reporting_db,
    monkeypatch,
):
    user = _user(
        reporting_db,
        name="Management User",
        role_code="MANAGEMENT",
    )
    _authenticate(monkeypatch, user)

    response = client.get(path)

    assert response.status_code == 403
    assert permission_code not in response.text


@pytest.mark.parametrize(
    ("target_type", "path"),
    [
        ("para", "/api/v1/observations/para-teacher"),
        ("school", "/api/v1/observations/school-teacher"),
    ],
)
def test_observation_create_rejects_target_in_another_school(
    target_type,
    path,
    client,
    reporting_db,
    monkeypatch,
):
    db = reporting_db
    assigned_school = _school(db, "Observer School")
    target_school = _school(db, "Target School")
    observer = _user(
        db,
        name="Assigned Para Teacher",
        role_code="PARA_TEACHER",
        permission_code="classroom_observation.create",
    )
    _assignment(db, observer, assigned_school)

    division = ClassDivision(
        school_id=target_school.id,
        class_level=5,
        division="A",
        status="ACTIVE",
        data_origin="TEST",
    )
    db.add(division)
    db.flush()

    if target_type == "para":
        target = _user(
            db,
            name="Foreign Para Teacher",
            role_code="PARA_TEACHER",
        )
        _assignment(db, target, target_school)
        target_field = "target_teacher_id"
    else:
        target = SchoolTeacher(
            full_name="Foreign School Teacher",
            school_id=target_school.id,
            status="ACTIVE",
            data_origin="TEST",
        )
        db.add(target)
        db.flush()
        db.add(
            SchoolTeacherSubject(
                school_teacher_id=target.id,
                subject="SCIENCE",
                is_active=True,
            )
        )
        db.flush()
        target_field = "school_teacher_id"

    _authenticate(monkeypatch, observer)
    form = {
        target_field: str(target.id),
        "class_level": "5",
        "class_division_id": str(division.id),
        "topic": "Matter",
        "captured_at": "2026-01-01T10:00:00+00:00",
        "latitude": "19.076",
        "longitude": "72.8777",
    }
    if target_type == "school":
        form["subject"] = "SCIENCE"

    response = client.post(
        path,
        data=form,
        files={"photo": ("evidence.jpg", b"not processed", "image/jpeg")},
    )

    assert response.status_code == 403


def test_inspection_target_lookup_scopes_to_active_inspector_assignments(
    client,
    reporting_db,
    monkeypatch,
):
    db = reporting_db
    assigned_school = _school(db, "Inspection School")
    other_school = _school(db, "Other Inspection School")
    inactive_school = _school(db, "Inactive School", status="INACTIVE")
    inspector = _user(
        db,
        name="STEM Coordinator",
        role_code="STEM_COORDINATOR",
        permission_code="stem_inspection.create",
    )
    _assignment(db, inspector, assigned_school)

    assigned_para = _user(
        db,
        name="Assigned Para",
        role_code="PARA_TEACHER",
    )
    _assignment(db, assigned_para, assigned_school)

    other_para = _user(db, name="Other Para", role_code="PARA_TEACHER")
    _assignment(db, other_para, other_school)

    inactive_para = _user(db, name="Inactive Para", role_code="PARA_TEACHER")
    _assignment(
        db,
        inactive_para,
        assigned_school,
        active=False,
    )

    expired_para = _user(db, name="Expired Para", role_code="PARA_TEACHER")
    _assignment(
        db,
        expired_para,
        assigned_school,
        start_date=date.today() - timedelta(days=10),
        end_date=date.today() - timedelta(days=1),
    )

    inactive_school_para = _user(
        db,
        name="Inactive School Para",
        role_code="PARA_TEACHER",
    )
    _assignment(db, inactive_school_para, inactive_school)

    _authenticate(monkeypatch, inspector)

    response = client.get("/api/v1/inspections/eligible-para-teachers")

    assert response.status_code == 200, response.text
    targets = response.json()
    assert [item["full_name"] for item in targets] == ["Assigned Para"]
    assert targets[0]["school_id"] == str(assigned_school.id)
    assert set(targets[0]) == {
        "id",
        "full_name",
        "school_id",
        "school_name",
    }
