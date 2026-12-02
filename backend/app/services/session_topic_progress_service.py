from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session, joinedload

from app.models.session_topic_progress import SessionTopicProgress
from app.models.teaching_session import TeachingSession
from app.models.topic import Topic


class SessionTopicProgressError(Exception):
    """Base exception for session topic-progress business errors."""


class SessionTopicProgressSessionNotFoundError(SessionTopicProgressError):
    """Raised when the teaching session does not exist."""


class SessionTopicProgressNotEligibleError(SessionTopicProgressError):
    """Raised when the session is not eligible for topic progress."""


class SessionTopicProgressTopicError(SessionTopicProgressError):
    """Raised when the planned topic is missing or invalid."""


class SessionTopicProgressService:
    """
    Business service for recording topic progress against a teaching session.

    The topic and para-teacher are derived from the teaching session and its
    linked planning item. The caller owns the transaction; this service
    flushes changes but never commits or rolls back.
    """

    VALID_PROGRESS_STATUSES = {"IN_PROGRESS", "COMPLETED"}

    def record_progress(
        self,
        db: Session,
        *,
        teaching_session_id: UUID,
        progress_status: str,
        progress_notes: str | None = None,
    ) -> SessionTopicProgress:
        status = progress_status.strip().upper()

        if status not in self.VALID_PROGRESS_STATUSES:
            raise SessionTopicProgressError(
                "Progress status must be IN_PROGRESS or COMPLETED."
            )

        teaching_session = (
            db.query(TeachingSession)
            .options(
                joinedload(TeachingSession.session_plan_item),
                joinedload(TeachingSession.topic_progress),
            )
            .filter(TeachingSession.id == teaching_session_id)
            .first()
        )

        if teaching_session is None:
            raise SessionTopicProgressSessionNotFoundError(
                "Teaching session not found."
            )

        if teaching_session.status != "IN_PROGRESS":
            raise SessionTopicProgressNotEligibleError(
                "Topic progress can only be recorded for an in-progress session."
            )

        if teaching_session.session_plan_item_id is None:
            raise SessionTopicProgressNotEligibleError(
                "Ad-hoc sessions do not require planned-topic progress."
            )

        plan_item = teaching_session.session_plan_item
        if plan_item is None or plan_item.topic_id is None:
            raise SessionTopicProgressTopicError(
                "The linked planning item does not have a topic."
            )

        topic = (
            db.query(Topic)
            .filter(
                Topic.id == plan_item.topic_id,
                Topic.class_division_id == teaching_session.class_division_id,
            )
            .first()
        )

        if topic is None:
            raise SessionTopicProgressTopicError(
                "The planned topic does not belong to the session's class division."
            )

        progress = teaching_session.topic_progress

        if progress is None:
            if not topic.is_active:
                raise SessionTopicProgressTopicError(
                    "New progress cannot be recorded against an inactive topic."
                )

            progress = SessionTopicProgress(
                teaching_session=teaching_session,
                topic_id=topic.id,
                para_teacher_id=teaching_session.para_teacher_id,
                progress_status=status,
                progress_notes=progress_notes,
                data_origin=teaching_session.data_origin,
            )
            db.add(progress)

        else:
            if progress.topic_id != topic.id:
                raise SessionTopicProgressTopicError(
                    "The planned topic differs from the topic in the existing progress record."
                )

            if progress.para_teacher_id != teaching_session.para_teacher_id:
                raise SessionTopicProgressTopicError(
                    "The para-teacher differs from the existing progress record."
                )

            # Existing progress can still be updated if the topic
            # was deactivated after the original record was created.
            progress.progress_status = status
            progress.progress_notes = progress_notes

        db.flush()
        return progress


session_topic_progress_service = SessionTopicProgressService()
