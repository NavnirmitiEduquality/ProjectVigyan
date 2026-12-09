"""make assessments grade specific

Revision ID: c2471ad9f602
Revises: b1d5e3a8c902
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c2471ad9f602"
down_revision: Union[str, Sequence[str], None] = "b1d5e3a8c902"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "assessments",
        sa.Column("class_level", sa.SmallInteger(), nullable=True),
    )
    op.execute(
        """
        UPDATE assessments AS assessment
        SET class_level = scoped.class_level
        FROM (
            SELECT assessment_id, MIN(class_divisions.class_level) AS class_level
            FROM assessment_class_divisions
            JOIN class_divisions
              ON class_divisions.id = assessment_class_divisions.class_division_id
            GROUP BY assessment_id
            HAVING COUNT(DISTINCT class_divisions.class_level) = 1
        ) AS scoped
        WHERE assessment.id = scoped.assessment_id
        """
    )
    op.drop_constraint("uq_assessment_event", "assessments", type_="unique")
    op.create_check_constraint(
        "ck_assessment_class_level",
        "assessments",
        "class_level IS NULL OR class_level IN (5, 6, 7)",
    )
    op.create_unique_constraint(
        "uq_assessment_event",
        "assessments",
        [
            "academic_year_id",
            "school_id",
            "assessment_type",
            "sequence_no",
            "class_level",
        ],
    )


def downgrade() -> None:
    op.drop_constraint("uq_assessment_event", "assessments", type_="unique")
    op.create_unique_constraint(
        "uq_assessment_event",
        "assessments",
        [
            "academic_year_id",
            "school_id",
            "assessment_type",
            "sequence_no",
        ],
    )
    op.drop_constraint(
        "ck_assessment_class_level",
        "assessments",
        type_="check",
    )
    op.drop_column("assessments", "class_level")
