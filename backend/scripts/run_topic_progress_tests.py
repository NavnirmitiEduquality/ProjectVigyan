"""Safely run Topic Progress tests against vigyan_test."""

import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import URL, create_engine, text


BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
COMPOSE_ENV = PROJECT_ROOT / ".env.compose"

TEST_DATABASE = "vigyan_test"
REQUIRED_REVISION = "b1d5e3a8c902"

TEST_FILES = [
    "tests/test_session_plan_service.py",
    "tests/test_session_topic_progress_service.py",
    "tests/test_session_topic_progress_api.py",
]


def build_database_url() -> URL:
    if not COMPOSE_ENV.is_file():
        raise RuntimeError(".env.compose was not found.")

    values = dotenv_values(COMPOSE_ENV)
    username = values.get("POSTGRES_USER")
    password = values.get("POSTGRES_PASSWORD")
    port = values.get("POSTGRES_HOST_PORT") or "5433"

    if not username or not password:
        raise RuntimeError("PostgreSQL credentials are missing.")

    return URL.create(
        drivername="postgresql+psycopg",
        username=username,
        password=password,
        host="127.0.0.1",
        port=int(port),
        database=TEST_DATABASE,
    )


def verify_database(database_url: URL) -> str:
    engine = create_engine(database_url, pool_pre_ping=True)

    try:
        with engine.connect() as connection:
            database_name = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()

            if database_name != TEST_DATABASE:
                raise RuntimeError(
                    f"Connected to {database_name}; "
                    f"expected {TEST_DATABASE}."
                )

            revisions = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalars().all()

            if len(revisions) != 1:
                raise RuntimeError(
                    f"Expected one Alembic revision; found {revisions}."
                )

            return revisions[0]

    finally:
        engine.dispose()


def main() -> int:
    try:
        database_url = build_database_url()
        revision = verify_database(database_url)

        print(f"Verified database: {TEST_DATABASE}")
        print(f"Current revision: {revision}")
        print(f"Required revision: {REQUIRED_REVISION}")

        if revision != REQUIRED_REVISION:
            raise RuntimeError("Schema revision mismatch. Tests refused.")

        environment = os.environ.copy()
        url_string = database_url.render_as_string(
            hide_password=False
        )
        environment["DATABASE_URL"] = url_string
        environment["TEST_DATABASE_URL"] = url_string

        command = [
            sys.executable,
            "-m",
            "pytest",
            *TEST_FILES,
            "-q",
        ]

        print("\nRunning Topic Progress service and API tests...")

        result = subprocess.run(
            command,
            cwd=BACKEND_DIR,
            env=environment,
            check=False,
        )

        return result.returncode

    except Exception as error:
        print(f"Topic Progress test runner stopped: {error}",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
