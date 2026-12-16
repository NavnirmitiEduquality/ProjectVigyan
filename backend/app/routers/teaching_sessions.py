from datetime import date, time, datetime, timezone
from typing import Literal
from uuid import UUID
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
    field_validator,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies import (
    get_authorized_school_ids,
    require_permission,
    require_school_access,
)
from app.models import (
    ClassDivision,
    SessionAttendance,
    SessionEngagement,
    SessionEvidence,
    SessionPlanItem,
    SessionTLM,
    Student,
    TeachingSession,
    User,
)
from app.models.session_topic_progress import SessionTopicProgress
from app.services.session_topic_progress_service import (
    SessionTopicProgressError,
    SessionTopicProgressSessionNotFoundError,
    SessionTopicProgressNotEligibleError,
    SessionTopicProgressTopicError,
    session_topic_progress_service,
)

router = APIRouter(
    prefix="/api/v1/sessions",
    tags=["Teaching Sessions"],
)

class TeachingSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    class_division_id: UUID
    para_teacher_id: UUID
    session_plan_item_id: UUID | None
    activity_type: str | None
    session_date: date
    planned_start_time: time | None
    planned_end_time: time | None
    actual_start_time: datetime | None
    actual_end_time: datetime | None
    duration_minutes: int | None
    status: str
    remarks: str | None
    feedback_submitted: bool
    submitted_at: datetime | None
    data_origin: str


class TeachingSessionCreate(BaseModel):
    class_division_id: UUID
    session_date: date

    planned_start_time: time | None = None
    planned_end_time: time | None = None

    remarks: str | None = Field(
        default=None,
        max_length=2000,
    )

    @field_validator("remarks")
    @classmethod
    def validate_remarks(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        value = value.strip()

        return value or None

    @model_validator(mode="after")
    def validate_planned_time_pair(self):
        start_time = self.planned_start_time
        end_time = self.planned_end_time

        if start_time is None and end_time is not None:
            raise ValueError(
                "planned_start_time is required when "
                "planned_end_time is provided."
            )

        if start_time is not None and end_time is None:
            raise ValueError(
                "planned_end_time is required when "
                "planned_start_time is provided."
            )

        if (
            start_time is not None
            and end_time is not None
            and end_time <= start_time
        ):
            raise ValueError(
                "planned_end_time must be later than "
                "planned_start_time."
            )

        return self

class TeachingSessionFeedback(BaseModel):
    remarks: str | None = Field(
        default=None,
        max_length=2000,
    )

    @field_validator("remarks")
    @classmethod
    def validate_remarks(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        value = value.strip()

        return value or None

class TeachingSessionTopicProgress(BaseModel):
    progress_status: Literal["IN_PROGRESS", "COMPLETED"]
    progress_notes: str | None = Field(
        default=None,
        max_length=2000,
    )

    @field_validator("progress_notes")
    @classmethod
    def validate_progress_notes(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        value = value.strip()
        return value or None

class SessionTopicProgressResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    teaching_session_id: UUID
    topic_id: UUID
    para_teacher_id: UUID
    progress_status: str
    progress_notes: str | None
    recorded_at: datetime
    data_origin: str
    created_at: datetime
    updated_at: datetime

@router.get(
    "",
    response_model=list[TeachingSessionResponse],
)
def list_teaching_sessions(
    status_filter: str | None = None,
    session_date: date | None = None,
    class_division_id: UUID | None = None,
    activity_type_filter: Literal["CLASSROOM", "STEM_LAB"] | None = None,
    current_user: User = Depends(
        require_permission("session.view")
    ),
    db: Session = Depends(get_db),
):
    """
    List teaching sessions within the current user's
    authorized data scope.

    Project-wide users can see sessions across all schools.
    School-scoped users can see sessions only for their
    authorized schools.
    """

    authorized_school_ids = get_authorized_school_ids(
        current_user,
        db,
    )

    query = (
        db.query(TeachingSession)
        .options(joinedload(TeachingSession.session_plan_item))
        .join(
            ClassDivision,
            TeachingSession.class_division_id
            == ClassDivision.id,
        )
    )

    # Apply school-level authorization.
    if authorized_school_ids is not None:
        if not authorized_school_ids:
            return []

        query = query.filter(
            ClassDivision.school_id.in_(
                authorized_school_ids
            )
        )

    # Optional filters.
    if status_filter is not None:
        query = query.filter(
            TeachingSession.status == status_filter
        )

    if session_date is not None:
        query = query.filter(
            TeachingSession.session_date == session_date
        )

    if class_division_id is not None:
        query = query.filter(
            TeachingSession.class_division_id
            == class_division_id
        )

    if activity_type_filter is not None:
        query = query.join(
            SessionPlanItem,
            TeachingSession.session_plan_item_id
            == SessionPlanItem.id,
        ).filter(
            SessionPlanItem.activity_type == activity_type_filter
        )

    return (
        query
        .order_by(
            TeachingSession.session_date.desc(),
            TeachingSession.created_at.desc(),
        )
        .all()
    )


@router.get(
    "/{session_id}",
    response_model=TeachingSessionResponse,
)
def get_teaching_session(
    session_id: UUID,
    current_user: User = Depends(
        require_permission("session.view")
    ),
    db: Session = Depends(get_db),
):
    """
    Get a single teaching session within the current
    user's authorized data scope.
    """

    teaching_session = (
        db.query(TeachingSession)
        .options(joinedload(TeachingSession.session_plan_item))
        .join(
            ClassDivision,
            TeachingSession.class_division_id
            == ClassDivision.id,
        )
        .filter(
            TeachingSession.id == session_id
        )
        .first()
    )

    if not teaching_session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teaching session not found.",
        )

    require_school_access(
        teaching_session.class_division.school_id,
        current_user,
        db,
    )

    return teaching_session


@router.post(
    "/{session_id}/start",
    response_model=TeachingSessionResponse,
)
def start_teaching_session(
    session_id: UUID,
    current_user: User = Depends(
        require_permission("session.update")
    ),
    db: Session = Depends(get_db),
):
    """
    Start a planned teaching session.

    The transition is server-controlled:
    PLANNED -> IN_PROGRESS
    """

    teaching_session = (
        db.query(TeachingSession)
        .join(
            ClassDivision,
            TeachingSession.class_division_id
            == ClassDivision.id,
        )
        .filter(
            TeachingSession.id == session_id
        )
        .first()
    )

    if not teaching_session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teaching session not found.",
        )

    require_school_access(
        teaching_session.class_division.school_id,
        current_user,
        db,
    )

    if teaching_session.status != "PLANNED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Only planned teaching sessions "
                "can be started."
            ),
        )

    teaching_session.status = "IN_PROGRESS"
    teaching_session.actual_start_time = datetime.now(timezone.utc)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unable to start teaching session.",
        )

    db.refresh(teaching_session)

    return teaching_session

class SessionTopicProgressDetailResponse(BaseModel):
    topic_id: UUID | None
    topic_name: str | None
    progress_status: str | None
    progress_notes: str | None


@router.get(
    "/{session_id}/topic-progress",
    response_model=SessionTopicProgressDetailResponse,
)
def get_teaching_session_topic_progress(
    session_id: UUID,
    current_user: User = Depends(require_permission("session.view")),
    db: Session = Depends(get_db),
):
    teaching_session = (
        db.query(TeachingSession)
        .options(
            joinedload(TeachingSession.session_plan_item).joinedload(
                SessionPlanItem.topic,
            ),
            joinedload(TeachingSession.topic_progress),
        )
        .join(
            ClassDivision,
            TeachingSession.class_division_id == ClassDivision.id,
        )
        .filter(TeachingSession.id == session_id)
        .first()
    )

    if teaching_session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teaching session not found.",
        )

    require_school_access(
        teaching_session.class_division.school_id,
        current_user,
        db,
    )

    plan_item = teaching_session.session_plan_item
    topic = plan_item.topic if plan_item is not None else None
    progress = teaching_session.topic_progress

    return SessionTopicProgressDetailResponse(
        topic_id=topic.id if topic is not None else None,
        topic_name=topic.name if topic is not None else None,
        progress_status=progress.progress_status if progress is not None else None,
        progress_notes=progress.progress_notes if progress is not None else None,
    )


@router.patch(
    "/{session_id}/feedback",
    response_model=TeachingSessionResponse,
)
def submit_teaching_session_feedback(
    session_id: UUID,
    payload: TeachingSessionFeedback,
    current_user: User = Depends(
        require_permission("session.update")
    ),
    db: Session = Depends(get_db),
):
    """
    Submit the feedback/remarks for an in-progress
    teaching session.

    The server records the submission timestamp.
    """

    teaching_session = (
        db.query(TeachingSession)
        .join(
            ClassDivision,
            TeachingSession.class_division_id
            == ClassDivision.id,
        )
        .filter(
            TeachingSession.id == session_id
        )
        .first()
    )

    if not teaching_session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teaching session not found.",
        )

    require_school_access(
        teaching_session.class_division.school_id,
        current_user,
        db,
    )

    if teaching_session.status != "IN_PROGRESS":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Feedback can only be submitted for "
                "an in-progress teaching session."
            ),
        )

    teaching_session.remarks = payload.remarks
    teaching_session.feedback_submitted = True
    teaching_session.submitted_at = datetime.now(timezone.utc)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unable to submit teaching session feedback.",
        )

    db.refresh(teaching_session)

    return teaching_session

@router.patch(
    "/{session_id}/topic-progress",
    response_model=SessionTopicProgressResponse,
)
def submit_teaching_session_topic_progress(
    session_id: UUID,
    payload: TeachingSessionTopicProgress,
    current_user: User = Depends(
        require_permission("session.update")
    ),
    db: Session = Depends(get_db),
):
    """
    Record or update topic progress for an in-progress
    planned teaching session.
    """

    teaching_session = (
        db.query(TeachingSession)
        .join(
            ClassDivision,
            TeachingSession.class_division_id
            == ClassDivision.id,
        )
        .filter(
            TeachingSession.id == session_id
        )
        .first()
    )

    if teaching_session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teaching session not found.",
        )

    require_school_access(
        teaching_session.class_division.school_id,
        current_user,
        db,
    )

    try:
        progress = session_topic_progress_service.record_progress(
            db,
            teaching_session_id=session_id,
            progress_status=payload.progress_status,
            progress_notes=payload.progress_notes,
        )

        db.commit()
        db.refresh(progress)

        return progress

    except SessionTopicProgressSessionNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teaching session not found.",
        )

    except (
        SessionTopicProgressNotEligibleError,
        SessionTopicProgressTopicError,
    ) as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )

    except SessionTopicProgressError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unable to save topic progress.",
        )

@router.post(
    "/{session_id}/complete",
    response_model=TeachingSessionResponse,
)
def complete_teaching_session(
    session_id: UUID,
    current_user: User = Depends(
        require_permission("session.update")
    ),
    db: Session = Depends(get_db),
):
    """
    Finalize an in-progress teaching session.

    The session can only transition from IN_PROGRESS to COMPLETED
    after all required session components have been submitted.

    The server records the actual end time and calculates the
    session duration from the actual start and end times.
    """

    teaching_session = (
        db.query(TeachingSession)
        .join(
            ClassDivision,
            TeachingSession.class_division_id
            == ClassDivision.id,
        )
        .filter(
            TeachingSession.id == session_id
        )
        .first()
    )

    if not teaching_session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teaching session not found.",
        )

    require_school_access(
        teaching_session.class_division.school_id,
        current_user,
        db,
    )

    if teaching_session.status != "IN_PROGRESS":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Only in-progress teaching sessions "
                "can be completed."
            ),
        )

    if teaching_session.actual_start_time is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Teaching session has no actual start time."
            ),
        )

    active_student_ids = {
        student_id
        for student_id, in db.query(Student.id)
        .filter(
            Student.class_division_id
            == teaching_session.class_division_id,
            Student.status == "ACTIVE",
        )
        .all()
    }

    attendance_student_ids = {
        student_id
        for student_id, in db.query(
            SessionAttendance.student_id
        )
        .filter(
            SessionAttendance.teaching_session_id
            == teaching_session.id
        )
        .all()
    }

    if attendance_student_ids != active_student_ids:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Attendance must be submitted for every "
                "active student before the session can "
                "be completed."
            ),
        )

    engagement_exists = (
        db.query(SessionEngagement.id)
        .filter(
            SessionEngagement.teaching_session_id
            == teaching_session.id
        )
        .first()
        is not None
    )

    if not engagement_exists:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Engagement must be recorded before the "
                "session can be completed."
            ),
        )

    tlm_exists = (
        db.query(SessionTLM.id)
        .filter(
            SessionTLM.teaching_session_id
            == teaching_session.id
        )
        .first()
        is not None
    )

    if not tlm_exists:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "TLM usage must be recorded before the "
                "session can be completed."
            ),
        )

    evidence_count = (
        db.query(SessionEvidence.id)
        .filter(
            SessionEvidence.teaching_session_id
            == teaching_session.id
        )
        .count()
    )

    if evidence_count != 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Exactly one session evidence photo is "
                "required before the session can be completed."
            ),
        )

    if not teaching_session.feedback_submitted:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Feedback must be submitted before the "
                "session can be completed."
            ),
        )

    if teaching_session.submitted_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Feedback submission timestamp is missing."
            ),
        )

    # Planned sessions must have topic progress recorded
    # before they can be completed. Ad-hoc sessions are exempt.
    if teaching_session.session_plan_item_id is not None:
        plan_item = teaching_session.session_plan_item

        if plan_item is None or plan_item.topic_id is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "A topic must be assigned to the planned session "
                    "before it can be completed."
                ),
            )

        topic_progress = (
            db.query(SessionTopicProgress)
            .filter(
                SessionTopicProgress.teaching_session_id
                == teaching_session.id,
                SessionTopicProgress.topic_id == plan_item.topic_id,
                SessionTopicProgress.para_teacher_id
                == teaching_session.para_teacher_id,
            )
            .first()
        )

        if (
            topic_progress is None
            or topic_progress.progress_status != "COMPLETED"
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Topic progress must be marked COMPLETED "
                    "before the teaching session can be completed."
                ),
            )

    actual_end_time = datetime.now(timezone.utc)

    duration_seconds = (
        actual_end_time - teaching_session.actual_start_time
    ).total_seconds()

    if duration_seconds < 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Invalid teaching session time range.",
        )

    teaching_session.actual_end_time = actual_end_time
    teaching_session.duration_minutes = int(
        duration_seconds // 60
    )
    teaching_session.status = "COMPLETED"

    try:
        db.commit()
    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unable to complete teaching session.",
        )

    db.refresh(teaching_session)

    return teaching_session


@router.post(
    "",
    response_model=TeachingSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_teaching_session(
    payload: TeachingSessionCreate,
    current_user: User = Depends(
        require_permission("session.create")
    ),
    db: Session = Depends(get_db),
):
    """
    Create a planned teaching session.

    The para-teacher is taken from the authenticated user.
    Clients cannot assign a session to another para-teacher.
    """

    class_division = (
        db.query(ClassDivision)
        .filter(
            ClassDivision.id == payload.class_division_id
        )
        .first()
    )

    if not class_division:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Class division not found.",
        )

    require_school_access(
        class_division.school_id,
        current_user,
        db,
    )

    teaching_session = TeachingSession(
        class_division_id=class_division.id,
        para_teacher_id=current_user.id,
        session_date=payload.session_date,
        planned_start_time=payload.planned_start_time,
        planned_end_time=payload.planned_end_time,
        remarks=payload.remarks,
        status="PLANNED",
        data_origin="PRODUCTION",
    )

    db.add(teaching_session)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unable to create teaching session.",
        )

    db.refresh(teaching_session)

    return teaching_session
