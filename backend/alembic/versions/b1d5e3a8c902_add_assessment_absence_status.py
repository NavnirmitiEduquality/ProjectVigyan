"""add assessment absence status

Revision ID: b1d5e3a8c902
Revises: d9a68c2f741b
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b1d5e3a8c902"
down_revision: Union[str, Sequence[str], None] = "d9a68c2f741b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "assessment_import_rows",
        sa.Column("is_absent", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "assessment_results",
        sa.Column("is_absent", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.alter_column(
        "assessment_results",
        "aggregate_marks",
        existing_type=sa.Numeric(12, 2),
        nullable=True,
    )
    op.create_check_constraint(
        "ck_assessment_result_absence_marks",
        "assessment_results",
        "(is_absent AND aggregate_marks IS NULL) OR "
        "(NOT is_absent AND aggregate_marks IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_assessment_result_absence_marks",
        "assessment_results",
        type_="check",
    )
    op.execute(
        "UPDATE assessment_results SET aggregate_marks = 0 "
        "WHERE is_absent = true"
    )
    op.alter_column(
        "assessment_results",
        "aggregate_marks",
        existing_type=sa.Numeric(12, 2),
        nullable=False,
    )
    op.drop_column("assessment_results", "is_absent")
    op.drop_column("assessment_import_rows", "is_absent")
