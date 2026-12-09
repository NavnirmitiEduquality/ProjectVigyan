"""Safely migrate only vigyan_test to the current Alembic revision."""

import argparse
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
EXPECTED_REVISION = "d9a68c2f741b"
TARGET_REVISION = "b1d5e3a8c902"


def build_database_url() -> URL:
    if not COMPOSE_ENV.is_file():
        raise RuntimeError(".env.compose was not found.")

    values = dotenv_values(COMPOSE_ENV)
    username = values.get("POSTGRES_USER")
    password = values.get("POSTGRES_PASSWORD")
    port = values.get("POSTGRES_HOST_PORT") or "5433"

    if not username or not password:
        raise RuntimeError(
            "POSTGRES_USER or POSTGRES_PASSWORD is missing."
        )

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

            version_table = connection.execute(
                text("SELECT to_regclass('public.alembic_version')")
            ).scalar_one()

            if version_table is None:
                raise RuntimeError("Alembic version table is missing.")

            revisions = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalars().all()

            if len(revisions) != 1:
                raise RuntimeError(
                    f"Expected exactly one Alembic revision; "
                    f"found {revisions}."
                )

            return revisions[0]

    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Safely migrate vigyan_test to the current Alembic head."
    )
    parser.add_argument(
        "--backup",
        required=True,
        help="Path to the verified vigyan_test backup.",
    )
    args = parser.parse_args()

    try:
        backup_path = (PROJECT_ROOT / args.backup).resolve()
        backup_dir = (PROJECT_ROOT / "backups").resolve()

        if backup_dir not in backup_path.parents:
            raise RuntimeError(
                "Backup must be located inside the project's backups directory."
            )

        if not backup_path.is_file() or backup_path.stat().st_size == 0:
            raise RuntimeError("Backup file is missing or empty.")

        print(f"Backup confirmed: {backup_path}")
        print(f"Backup size: {backup_path.stat().st_size:,} bytes")

        database_url = build_database_url()
        current_revision = verify_database(database_url)

        print(f"Verified database: {TEST_DATABASE}")
        print(f"Current revision: {current_revision}")
        print(f"Target revision: {TARGET_REVISION}")

        if current_revision != EXPECTED_REVISION:
            raise RuntimeError(
                f"Expected starting revision {EXPECTED_REVISION}; "
                f"found {current_revision}. Migration refused."
            )

        environment = os.environ.copy()
        environment["DATABASE_URL"] = database_url.render_as_string(
            hide_password=False
        )

        command = [
            sys.executable,
            "-m",
            "alembic",
            "upgrade",
            TARGET_REVISION,
        ]

        print("\nStarting migration on verified vigyan_test...")

        result = subprocess.run(
            command,
            cwd=BACKEND_DIR,
            env=environment,
            check=False,
        )

        if result.returncode != 0:
            print(
                "Alembic migration failed. Inspect the database state "
                "before attempting any retry.",
                file=sys.stderr,
            )
            return result.returncode

        final_revision = verify_database(database_url)
        print(f"\nFinal revision: {final_revision}")

        if final_revision != TARGET_REVISION:
            raise RuntimeError(
                "Migration command completed, but the final revision "
                "does not match the target."
            )

        print("Test database migration completed successfully.")
        return 0

    except Exception as error:
        print(
            f"Migration stopped: {error}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
