"""assign one Para-Teacher to each school

Revision ID: d9a68c2f741b
Revises: b47cca703022
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d9a68c2f741b"
down_revision: Union[str, Sequence[str], None] = "b47cca703022"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "schools",
        sa.Column("para_teacher_id", sa.Uuid(), nullable=True),
    )
    op.create_index(
        "ix_schools_para_teacher_id",
        "schools",
        ["para_teacher_id"],
    )
    op.create_foreign_key(
        "fk_schools_para_teacher_id_users",
        "schools",
        "users",
        ["para_teacher_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.execute(
        sa.text(
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT ua.school_id
                    FROM user_assignments ua
                    JOIN users u ON u.id = ua.user_id
                    JOIN user_roles ur
                      ON ur.user_id = u.id AND ur.is_active
                    JOIN roles r
                      ON r.id = ur.role_id AND r.code = 'PARA_TEACHER'
                    WHERE ua.scope_type = 'SCHOOL'
                      AND ua.is_active
                      AND ua.start_date <= CURRENT_DATE
                      AND (ua.end_date IS NULL OR ua.end_date >= CURRENT_DATE)
                      AND u.account_category = 'PARA_TEACHER'
                      AND u.data_origin <> 'TEST'
                    GROUP BY ua.school_id
                    HAVING COUNT(DISTINCT ua.user_id) > 1
                ) THEN
                    RAISE EXCEPTION
                        'Cannot migrate: a school has multiple active Para-Teachers; resolve assignments and retry.';
                END IF;
            END $$;
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE schools s
            SET para_teacher_id = candidates.user_id
            FROM (
                SELECT DISTINCT ON (ua.school_id)
                       ua.school_id, ua.user_id
                FROM user_assignments ua
                JOIN users u ON u.id = ua.user_id
                JOIN user_roles ur
                  ON ur.user_id = u.id AND ur.is_active
                JOIN roles r
                  ON r.id = ur.role_id AND r.code = 'PARA_TEACHER'
                WHERE ua.scope_type = 'SCHOOL'
                  AND ua.is_active
                  AND ua.start_date <= CURRENT_DATE
                  AND (ua.end_date IS NULL OR ua.end_date >= CURRENT_DATE)
                  AND u.account_category = 'PARA_TEACHER'
                  AND u.data_origin <> 'TEST'
                ORDER BY ua.school_id, ua.user_id
            ) candidates
            WHERE s.id = candidates.school_id
            """
        )
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_schools_para_teacher_id_users",
        "schools",
        type_="foreignkey",
    )
    op.drop_index("ix_schools_para_teacher_id", table_name="schools")
    op.drop_column("schools", "para_teacher_id")
