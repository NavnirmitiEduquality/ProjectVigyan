"""add planned activity types and observation links

Revision ID: d2e5a1b79c40
Revises: c2471ad9f602
Create Date: 2026-12-16
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d2e5a1b79c40"
down_revision: Union[str, Sequence[str], None] = "c2471ad9f602"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "session_plan_items",
        sa.Column("activity_type", sa.String(length=30), nullable=True),
    )
    op.add_column(
        "session_plan_items",
        sa.Column(
            "school_teacher_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_session_plan_item_school_teacher",
        "session_plan_items",
        "school_teachers",
        ["school_teacher_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_session_plan_items_school_teacher_id",
        "session_plan_items",
        ["school_teacher_id"],
    )
    op.create_check_constraint(
        "ck_session_plan_item_activity_type",
        "session_plan_items",
        "activity_type IS NULL OR activity_type IN "
        "('CLASSROOM', 'STEM_LAB', 'OBSERVATION')",
    )
    op.create_check_constraint(
        "ck_session_plan_item_observation_target",
        "session_plan_items",
        "(activity_type IS NULL AND school_teacher_id IS NULL) "
        "OR (activity_type = 'OBSERVATION' "
        "AND school_teacher_id IS NOT NULL) "
        "OR (activity_type IN ('CLASSROOM', 'STEM_LAB') "
        "AND school_teacher_id IS NULL)",
    )

    op.add_column(
        "classroom_observations",
        sa.Column(
            "session_plan_item_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_classroom_observation_session_plan_item",
        "classroom_observations",
        "session_plan_items",
        ["session_plan_item_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_classroom_observations_session_plan_item_id",
        "classroom_observations",
        ["session_plan_item_id"],
        unique=True,
    )
    op.create_check_constraint(
        "ck_observation_plan_item_school_teacher",
        "classroom_observations",
        "session_plan_item_id IS NULL OR school_teacher_id IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_observation_plan_item_school_teacher",
        "classroom_observations",
        type_="check",
    )
    op.drop_index(
        "ix_classroom_observations_session_plan_item_id",
        table_name="classroom_observations",
    )
    op.drop_constraint(
        "fk_classroom_observation_session_plan_item",
        "classroom_observations",
        type_="foreignkey",
    )
    op.drop_column("classroom_observations", "session_plan_item_id")

    op.drop_constraint(
        "ck_session_plan_item_observation_target",
        "session_plan_items",
        type_="check",
    )
    op.drop_constraint(
        "ck_session_plan_item_activity_type",
        "session_plan_items",
        type_="check",
    )
    op.drop_index(
        "ix_session_plan_items_school_teacher_id",
        table_name="session_plan_items",
    )
    op.drop_constraint(
        "fk_session_plan_item_school_teacher",
        "session_plan_items",
        type_="foreignkey",
    )
    op.drop_column("session_plan_items", "school_teacher_id")
    op.drop_column("session_plan_items", "activity_type")
