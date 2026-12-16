from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.session_plan_item import SessionPlanItem


WEEKLY_ACTIVITY_MINIMUMS = {
    "CLASSROOM": 6,
    "STEM_LAB": 6,
    "OBSERVATION": 3,
}
WEEKLY_TEACHING_MINIMUMS = {
    "CLASSROOM": 6,
    "STEM_LAB": 6,
}
WEEKLY_ACTIVITY_LABELS = {
    "CLASSROOM": "Classroom",
    "STEM_LAB": "STEM lab",
    "OBSERVATION": "Observation",
}


def weekly_activity_counts(
    db: Session,
    week_id: UUID,
) -> dict[str, int]:
    rows = (
        db.query(
            SessionPlanItem.activity_type,
            func.count(SessionPlanItem.id),
        )
        .filter(SessionPlanItem.session_plan_week_id == week_id)
        .group_by(SessionPlanItem.activity_type)
        .all()
    )
    counts = {activity_type: count for activity_type, count in rows}
    return {
        activity_type: counts.get(activity_type, 0)
        for activity_type in WEEKLY_ACTIVITY_MINIMUMS
    }


def weekly_activity_minimums_met(counts: dict[str, int]) -> bool:
    return all(
        counts[activity_type] >= minimum
        for activity_type, minimum in WEEKLY_ACTIVITY_MINIMUMS.items()
    )


def weekly_teaching_minimums_met(counts: dict[str, int]) -> bool:
    return all(
        counts[activity_type] >= minimum
        for activity_type, minimum in WEEKLY_TEACHING_MINIMUMS.items()
    )
