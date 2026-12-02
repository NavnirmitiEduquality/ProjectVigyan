import os
from pathlib import Path

import pytest
from dotenv import dotenv_values
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

EXPECTED_DATABASE = "vigyan_test"
COMPOSE_DATABASE = "vigyan_compose"
COMPOSE_ENV = Path(__file__).resolve().parents[2] / ".env.compose"


def _configure_test_database():
    test_database_url = os.environ.get("TEST_DATABASE_URL")
    if not test_database_url:
        raise pytest.UsageError(
            "TEST_DATABASE_URL is required. "
            "Run scripts/run_backend_tests.py."
        )

    compose_env = dotenv_values(COMPOSE_ENV)
    test_url = make_url(test_database_url)
    expected_port = int(compose_env.get("POSTGRES_HOST_PORT") or "5433")

    if compose_env.get("POSTGRES_DB") != COMPOSE_DATABASE:
        raise pytest.UsageError(
            f".env.compose must identify {COMPOSE_DATABASE} as its "
            "application database."
        )

    if (
        test_url.database != EXPECTED_DATABASE
        or test_url.host not in {"127.0.0.1", "localhost"}
        or test_url.port != expected_port
        or test_url.username != compose_env.get("POSTGRES_USER")
        or not test_url.drivername.startswith("postgresql")
    ):
        raise pytest.UsageError(
            "TEST_DATABASE_URL must target the local Compose PostgreSQL "
            f"service at port {expected_port}, database {EXPECTED_DATABASE}."
        )

    os.environ["DATABASE_URL"] = test_database_url


_configure_test_database()

from app.database import SessionLocal, engine, get_db
from app.main import app


def pytest_sessionstart(session):
    with engine.connect() as connection:
        actual_database = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

    if actual_database != EXPECTED_DATABASE:
        raise pytest.UsageError(
            f"Connected to {actual_database}; expected {EXPECTED_DATABASE}."
        )


@pytest.fixture(scope="session", autouse=True)
def deterministic_reference_data():
    from datetime import date

    from dotenv import load_dotenv

    from app.models import (
        ClassDivision,
        Role,
        School,
        Student,
        User,
        UserAssignment,
        UserRole,
    )
    from app.services.auth_service import hash_password
    from scripts.seed_roles_permissions import seed_roles
    from scripts.seed_tlm import seed_tlm

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    password = os.getenv("DEMO_USER_PASSWORD")
    if not password:
        raise pytest.UsageError(
            "DEMO_USER_PASSWORD must be set for authenticated API tests."
        )

    seed_roles()
    seed_tlm()

    school_specs = {
        "PVS": (
            "Pragati Vidya School",
            ((5, "A"), (6, "C"), (7, "B")),
        ),
        "NLS": (
            "Navnirmiti Learning School",
            ((5, "B"), (6, "A"), (7, "C")),
        ),
        "SHY": ("Sahyadri", ((5, "C"), (6, "B"), (7, "A"))),
        "UECL": (
            "Udaan Education Centre for Learning",
            ((5, "A"), (6, "C"), (7, "B")),
        ),
    }
    accounts = [
        ("DM001", "dm001@demo.vigyan.com", "Data Manager", "DATA_MANAGER", None, "DEMO"),
        ("MGMT001", "management@demo.vigyan.com", "Management", "MANAGEMENT", None, "DEMO"),
        ("STEM001", "stem@demo.vigyan.com", "STEM Coordinator", "STEM_COORDINATOR", None, "DEMO"),
        ("PT001", "pt001@demo.vigyan.com", "Para Teacher 1", "PARA_TEACHER", "PVS", "DEMO"),
        ("PT002", "pt002@demo.vigyan.com", "Para Teacher 2", "PARA_TEACHER", "NLS", "DEMO"),
        ("PT003", "pt003@demo.vigyan.com", "Para Teacher 3", "PARA_TEACHER", "SHY", "DEMO"),
        ("PT004", "pt004@demo.vigyan.com", "Para Teacher 4", "PARA_TEACHER", "UECL", "DEMO"),
        ("PTQA001", "vigyan.dashboard.qa@example.com", "QA Para Teacher", "PARA_TEACHER", "PVS", "TEST"),
        ("PTQA002", "pt-session-plan-8e9eef107f38@test.vigyan.com", "QA Para Teacher 2", "PARA_TEACHER", "NLS", "TEST"),
        ("DMQA001", "vigyan.datamanger.qa@example.com", "QA Data Manager", "DATA_MANAGER", None, "TEST"),
    ]

    db = SessionLocal()
    try:
        roles = {role.code: role for role in db.query(Role).all()}
        previous_owner_fixture = (
            db.query(User)
            .filter(
                User.user_code == "OWNER001",
                User.email == "infotech@navnirmitieduquality.org",
                User.data_origin == "DEMO",
            )
            .first()
        )
        if previous_owner_fixture is not None:
            db.delete(previous_owner_fixture)
            db.flush()

        schools = {}
        for code, (name, divisions) in school_specs.items():
            school = db.query(School).filter(School.school_code == code).first()
            if school is None:
                school = School(
                    school_code=code,
                    school_name=name,
                    status="ACTIVE",
                    data_origin="DEMO",
                )
                db.add(school)
                db.flush()
            elif school.data_origin != "DEMO":
                raise pytest.UsageError(
                    f"Test fixture school {code} has an unexpected origin."
                )
            schools[code] = school

            for class_level, division_name in divisions:
                division = (
                    db.query(ClassDivision)
                    .filter(
                        ClassDivision.school_id == school.id,
                        ClassDivision.class_level == class_level,
                        ClassDivision.division == division_name,
                    )
                    .first()
                )
                if division is None:
                    db.add(
                        ClassDivision(
                            school_id=school.id,
                            class_level=class_level,
                            division=division_name,
                            status="ACTIVE",
                            data_origin="DEMO",
                        )
                    )

        db.flush()
        divisions_by_school = {
            code: {
                (division.class_level, division.division): division
                for division in db.query(ClassDivision)
                .filter(ClassDivision.school_id == school.id)
                .all()
            }
            for code, school in schools.items()
        }

        expected_student_counts = {
            "PVS": 255,
            "NLS": 76,
            "SHY": 194,
            "UECL": 55,
        }
        for code, count in expected_student_counts.items():
            class_division = divisions_by_school[code][
                school_specs[code][1][0]
            ]
            for roll_no in range(1, count + 1):
                student_code = f"{code}{roll_no:04d}"
                student = (
                    db.query(Student)
                    .filter(Student.student_code == student_code)
                    .first()
                )
                if student is None:
                    db.add(
                        Student(
                            student_code=student_code,
                            full_name=f"Test Student {code} {roll_no:03d}",
                            gender="Female" if roll_no % 2 else "Male",
                            roll_no=roll_no,
                            class_division_id=class_division.id,
                            status="ACTIVE",
                            data_origin="DEMO",
                        )
                    )
                elif (
                    student.data_origin != "DEMO"
                    or student.class_division_id != class_division.id
                    or student.roll_no != roll_no
                ):
                    raise pytest.UsageError(
                        f"Test fixture student {student_code} is inconsistent."
                    )

        password_hash = hash_password(password)
        for user_code, email, name, role_code, school_code, origin in accounts:
            user = db.query(User).filter(User.email == email).first()
            if user is None:
                user = User(
                    user_code=user_code,
                    account_category=role_code,
                    full_name=name,
                    email=email,
                    password_hash=password_hash,
                    status="ACTIVE",
                    data_origin=origin,
                )
                db.add(user)
                db.flush()
            elif user.account_category != role_code or user.data_origin != origin:
                raise pytest.UsageError(
                    f"Test fixture account {email} is inconsistent."
                )

            role = roles[role_code]
            user_role = (
                db.query(UserRole)
                .filter(
                    UserRole.user_id == user.id,
                    UserRole.role_id == role.id,
                )
                .first()
            )
            if user_role is None:
                db.add(UserRole(user_id=user.id, role_id=role.id, is_active=True))

            scope_type = "SCHOOL" if school_code else "PROJECT"
            school_id = schools[school_code].id if school_code else None
            assignment = (
                db.query(UserAssignment)
                .filter(
                    UserAssignment.user_id == user.id,
                    UserAssignment.scope_type == scope_type,
                    UserAssignment.school_id == school_id,
                )
                .first()
            )
            if assignment is None:
                db.add(
                    UserAssignment(
                        user_id=user.id,
                        scope_type=scope_type,
                        school_id=school_id,
                        start_date=date(2020, 1, 1),
                        is_active=True,
                    )
                )

        db.commit()
        yield
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@pytest.fixture(autouse=True)
def rollback_test_writes(request):
    if request.node.get_closest_marker("database_commits"):
        yield
        return

    connection = engine.connect()
    transaction = connection.begin()
    original_sessionmaker_options = dict(SessionLocal.kw)
    SessionLocal.configure(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield
    finally:
        SessionLocal.kw.clear()
        SessionLocal.kw.update(original_sessionmaker_options)
        if transaction.is_active:
            transaction.rollback()
        connection.close()


@pytest.fixture
def reporting_db():
    """
    Keep all reporting-test database activity inside one outer transaction.

    Session commits and rollbacks use savepoints. The outer transaction
    is always rolled back when the fixture finishes.
    """
    connection = engine.connect()
    outer_transaction = connection.begin()

    db = Session(
        bind=connection,
        autoflush=False,
        autocommit=False,
        join_transaction_mode="create_savepoint",
    )

    missing = object()
    previous_override = app.dependency_overrides.get(get_db, missing)

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        yield db
    finally:
        if previous_override is missing:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override

        db.close()

        if outer_transaction.is_active:
            outer_transaction.rollback()

        connection.close()


from tests.test_reporting_attendance import reporting_fixture

__all__ = ["reporting_fixture", "reporting_db"]
