"""Run the full backend suite against the verified vigyan_test database."""

import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import URL, create_engine, text


BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
COMPOSE_ENV = PROJECT_ROOT / ".env.compose"
APPLICATION_DATABASE = "vigyan_compose"
TEST_DATABASE = "vigyan_test"
REQUIRED_REVISION = "d9a68c2f741b"


def build_database_url() -> URL:
    if not COMPOSE_ENV.is_file():
        raise RuntimeError(".env.compose was not found.")

    values = dotenv_values(COMPOSE_ENV)
    if values.get("POSTGRES_DB") != APPLICATION_DATABASE:
        raise RuntimeError(
            f".env.compose must identify {APPLICATION_DATABASE}."
        )

    username = values.get("POSTGRES_USER")
    password = values.get("POSTGRES_PASSWORD")
    port = values.get("POSTGRES_HOST_PORT") or "5433"
    if not username or not password:
        raise RuntimeError("Compose PostgreSQL credentials are missing.")

    return URL.create(
        drivername="postgresql+psycopg",
        username=username,
        password=password,
        host="127.0.0.1",
        port=int(port),
        database=TEST_DATABASE,
    )


def verify_database(database_url: URL) -> tuple[str, str, int]:
    admin_url = database_url.set(database="postgres")
    admin_engine = create_engine(admin_url, pool_pre_ping=True)
    try:
        with admin_engine.connect() as connection:
            admin_database = connection.execute(
                text("SELECT current_database()")
            ).scalar_one()
            if admin_database != "postgres":
                raise RuntimeError(
                    f"Connected to {admin_database}, not the maintenance DB."
                )

            databases = connection.execute(
                text(
                    "SELECT datname, oid FROM pg_database "
                    "WHERE datname IN (:application, :test)"
                ),
                {
                    "application": APPLICATION_DATABASE,
                    "test": TEST_DATABASE,
                },
            ).all()
            database_ids = {name: oid for name, oid in databases}
            if set(database_ids) != {APPLICATION_DATABASE, TEST_DATABASE}:
                raise RuntimeError(
                    "Both Compose and test databases must exist."
                )
            if database_ids[APPLICATION_DATABASE] == database_ids[TEST_DATABASE]:
                raise RuntimeError("Application and test database IDs match.")
    finally:
        admin_engine.dispose()

    test_engine = create_engine(database_url, pool_pre_ping=True)
    try:
        with test_engine.connect() as connection:
            identity = connection.execute(
                text(
                    "SELECT current_database(), "
                    "inet_server_addr()::text, inet_server_port()"
                )
            ).one()
            if identity[0] != TEST_DATABASE:
                raise RuntimeError(
                    f"Connected to {identity[0]}, not {TEST_DATABASE}."
                )

            version_table = connection.execute(
                text("SELECT to_regclass('public.alembic_version')")
            ).scalar_one()
            if version_table is None:
                raise RuntimeError("Test database migration state is missing.")

            revisions = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalars().all()
            if revisions != [REQUIRED_REVISION]:
                raise RuntimeError(
                    "Test database must have exactly the current migration "
                    f"revision {REQUIRED_REVISION}; found {revisions}."
                )
            return identity[0], identity[1], identity[2]
    finally:
        test_engine.dispose()


def main() -> int:
    try:
        database_url = build_database_url()
        name, server_address, server_port = verify_database(database_url)
    except Exception as error:
        print(
            f"Test database verification failed: "
            f"{type(error).__name__}: {error}",
            file=sys.stderr,
        )
        return 2

    environment = os.environ.copy()
    test_url = database_url.render_as_string(hide_password=False)
    environment["DATABASE_URL"] = test_url
    environment["TEST_DATABASE_URL"] = test_url

    print(
        f"Verified {name} via 127.0.0.1:{database_url.port}; "
        f"PostgreSQL server {server_address}:{server_port}. "
        f"{APPLICATION_DATABASE} is a separate database."
    )
    command = [
        str(BACKEND_DIR / "venv" / "bin" / "pytest"),
        "-v",
        *sys.argv[1:],
    ]
    return subprocess.run(
        command,
        cwd=BACKEND_DIR,
        env=environment,
        check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
