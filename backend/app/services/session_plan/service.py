from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time, timedelta
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.class_division import ClassDivision
from app.models.session_plan_content import SessionPlanContent
from app.models.session_plan_item import SessionPlanItem
from app.models.session_plan_week import SessionPlanWeek
from app.models.teaching_session import TeachingSession
from app.models.topic import Topic
from app.models.observation import (
    ClassroomObservation,
    SchoolTeacher,
    SchoolTeacherSubject,
)
from app.models.user import User, UserAssignment
from app.services.session_plan.compliance import (
    WEEKLY_ACTIVITY_LABELS,
    WEEKLY_ACTIVITY_MINIMUMS,
    WEEKLY_TEACHING_MINIMUMS,
    weekly_activity_counts,
    weekly_teaching_minimums_met,
)


TEACHING_SESSION_STARTED_STATUS = "IN_PROGRESS"


class SessionPlanError(Exception):
    """Base exception for session-planning business errors."""


class SessionPlanWeekNotFoundError(SessionPlanError):
    """Raised when a planning week does not exist."""


class SessionPlanItemNotFoundError(SessionPlanError):
    """Raised when a planning item does not exist."""


class SessionPlanContentNotFoundError(SessionPlanError):
    """Raised when lesson-plan content does not exist."""


class SessionPlanAccessError(SessionPlanError):
    """Raised when the user cannot access the requested planning scope."""


class SessionPlanTopicError(SessionPlanError):
    """Raised when a topic is invalid for a planning item."""


class SessionPlanActivityError(SessionPlanError):
    """Raised when a planned activity or its target is invalid."""


class InvalidPlanningWeekError(SessionPlanError):
    """Raised when a planning week is invalid."""


class InvalidPlanningDateError(SessionPlanError):
    """Raised when a planned date is outside the planning week."""


class DuplicatePlanningItemError(SessionPlanError):
    """Raised when a class/division has duplicate teaching sessions on one date."""


class DuplicateSequenceError(SessionPlanError):
    """Raised when a sequence number is already used in the week."""


class SessionPlanItemLockedError(SessionPlanError):
    """Raised when a plan item is edited after its session has started."""


class MinimumWeeklySessionsError(SessionPlanError):
    """Raised when a week has fewer than the required number of sessions."""


class MissingLessonPlanContentError(SessionPlanError):
    """Raised when a plan item has no lesson-plan content."""


class SessionPlanAlreadyLinkedError(SessionPlanError):
    """Raised when a plan item is already linked to a teaching session."""


class SessionPlanOperation:
    """
    Result of a session-planning mutation.

    The service never commits or rolls back the caller's transaction.
    """

    def __init__(
        self,
        *,
        week: SessionPlanWeek | None = None,
        item: SessionPlanItem | None = None,
        content: SessionPlanContent | None = None,
    ) -> None:
        self.week = week
        self.item = item
        self.content = content


class SessionPlanService:
    """
    Business service for weekly session planning.

    Transaction ownership remains with the caller.
    """

    # ------------------------------------------------------------------
    # WEEK
    # ------------------------------------------------------------------

    def get_or_create_week(
        self,
        db: Session,
        *,
        para_teacher_id: UUID,
        week_start_date: date,
        data_origin: str = "PRODUCTION",
    ) -> SessionPlanWeek:
        """
        Return the teacher's planning week, creating it if necessary.

        The supplied date must be a Monday.
        """

        self._ensure_monday(week_start_date)

        existing = (
            db.query(SessionPlanWeek)
            .filter(
                SessionPlanWeek.para_teacher_id == para_teacher_id,
                SessionPlanWeek.week_start_date == week_start_date,
            )
            .first()
        )

        if existing is not None:
            return existing

        para_teacher = self._get_user(
            db,
            para_teacher_id,
        )
        week_end_date = week_start_date + timedelta(days=6)

        # A project/school assignment is required before planning data
        # can be created. The actual class-level scope is checked for
        # each planned date when plan items are added.
        self._ensure_teacher_assignment(
            db,
            para_teacher,
            week_start_date,
            week_end_date,
        )

        week = SessionPlanWeek(
            para_teacher_id=para_teacher_id,
            week_start_date=week_start_date,
            week_end_date=week_end_date,
            data_origin=data_origin,
        )

        db.add(week)
        db.flush()

        return week

    def get_week(
        self,
        db: Session,
        *,
        para_teacher_id: UUID,
        week_start_date: date,
    ) -> SessionPlanWeek:
        self._ensure_monday(week_start_date)

        week = (
            db.query(SessionPlanWeek)
            .filter(
                SessionPlanWeek.para_teacher_id == para_teacher_id,
                SessionPlanWeek.week_start_date == week_start_date,
            )
            .first()
        )

        if week is None:
            raise SessionPlanWeekNotFoundError(
                "Session planning week does not exist."
            )

        return week

    def validate_week(
        self,
        db: Session,
        *,
        week: SessionPlanWeek,
    ) -> SessionPlanWeek:
        """
        Validate the weekly minimum at the explicit weekly validation point.

        No maximum is imposed.
        """

        counts = weekly_activity_counts(db, week.id)
        if not weekly_teaching_minimums_met(counts):
            breakdown = ", ".join(
                f"{WEEKLY_ACTIVITY_LABELS[activity_type]} "
                f"{counts[activity_type]}/{minimum}"
                for activity_type, minimum in WEEKLY_TEACHING_MINIMUMS.items()
            )
            raise MinimumWeeklySessionsError(
                f"Weekly minimums not met: {breakdown}."
            )

        return week

    # ------------------------------------------------------------------
    # ITEM CREATE
    # ------------------------------------------------------------------

    def create_item(
        self,
        db: Session,
        *,
        para_teacher_id: UUID,
        session_plan_week_id: UUID,
        class_division_id: UUID,
        activity_type: str | None = None,
        school_teacher_id: UUID | None = None,
        topic_id: UUID | None = None,
        planned_date: date,
        sequence_no: int,
        planned_start_time: time | None = None,
        planned_end_time: time | None = None,
        data_origin: str = "PRODUCTION",
    ) -> SessionPlanItem:
        week = self._get_week_by_id(
            db,
            session_plan_week_id,
        )

        self._ensure_week_owner(
            week,
            para_teacher_id,
        )

        self._ensure_planned_date(
            week,
            planned_date,
        )

        class_division = self._get_class_division(
            db,
            class_division_id,
        )

        self._ensure_class_division_access(
            db,
            para_teacher_id,
            class_division,
            planned_date,
        )

        self._ensure_activity_target(
            db,
            activity_type=activity_type,
            school_teacher_id=school_teacher_id,
            class_division=class_division,
        )

        self._ensure_topic_belongs_to_class_division(
            db,
            topic_id,
            class_division_id,
        )

        if activity_type != "OBSERVATION":
            self._ensure_no_duplicate_class_date(
                db,
                week.id,
                class_division_id,
                planned_date,
            )

        self._ensure_sequence_available(
            db,
            week.id,
            sequence_no,
        )

        item = SessionPlanItem(
            session_plan_week_id=week.id,
            class_division_id=class_division_id,
            activity_type=activity_type,
            school_teacher_id=school_teacher_id,
            topic_id=topic_id,
            planned_date=planned_date,
            planned_start_time=planned_start_time,
            planned_end_time=planned_end_time,
            sequence_no=sequence_no,
            data_origin=data_origin,
        )

        db.add(item)
        db.flush()

        return item

    # ------------------------------------------------------------------
    # ITEM UPDATE
    # ------------------------------------------------------------------

    def update_item(
        self,
        db: Session,
        *,
        para_teacher_id: UUID,
        item_id: UUID,
        topic_id: UUID | None = None,
        topic_id_provided: bool = False,
        class_division_id: UUID | None = None,
        activity_type: str | None = None,
        activity_type_provided: bool = False,
        school_teacher_id: UUID | None = None,
        school_teacher_id_provided: bool = False,
        planned_date: date | None = None,
        sequence_no: int | None = None,
        planned_start_time: time | None = None,
        planned_end_time: time | None = None,
    ) -> SessionPlanItem:
        item = self._get_item(
            db,
            item_id,
        )

        self._ensure_item_owner(
            item,
            para_teacher_id,
        )

        self._ensure_item_editable(
            db,
            item,
        )

        teaching_session = (
            db.query(TeachingSession)
            .filter(
                TeachingSession.session_plan_item_id == item.id,
            )
            .first()
        )

        week = item.session_plan_week

        new_class_division_id = (
            class_division_id
            if class_division_id is not None
            else item.class_division_id
        )

        new_planned_date = (
            planned_date
            if planned_date is not None
            else item.planned_date
        )

        self._ensure_planned_date(
            week,
            new_planned_date,
        )

        class_division = self._get_class_division(
            db,
            new_class_division_id,
        )

        new_activity_type = (
            activity_type
            if activity_type_provided
            else item.activity_type
        )
        new_school_teacher_id = (
            school_teacher_id
            if school_teacher_id_provided
            else item.school_teacher_id
        )
        if teaching_session is not None and new_activity_type == "OBSERVATION":
            raise SessionPlanItemLockedError(
                "A plan item linked to a teaching session cannot be "
                "changed to an observation activity."
            )

        self._ensure_activity_target(
            db,
            activity_type=new_activity_type,
            school_teacher_id=new_school_teacher_id,
            class_division=class_division,
        )

        self._ensure_class_division_access(
            db,
            para_teacher_id,
            class_division,
            new_planned_date,
        )

        if topic_id_provided:
            self._ensure_topic_belongs_to_class_division(
                db,
                topic_id,
                new_class_division_id,
            )
            item.topic_id = topic_id
        elif new_class_division_id != item.class_division_id:
            if item.topic_id is not None:
                raise SessionPlanTopicError(
                    "Changing the class/division requires selecting "
                    "a topic belonging to the new class/division, "
                    "or explicitly clearing the existing topic."
                )

        if (
            new_class_division_id != item.class_division_id
            or new_planned_date != item.planned_date
            or new_activity_type != item.activity_type
        ):
            if new_activity_type != "OBSERVATION":
                self._ensure_no_duplicate_class_date(
                    db,
                    week.id,
                    new_class_division_id,
                    new_planned_date,
                    exclude_item_id=item.id,
                )

        if (
            sequence_no is not None
            and sequence_no != item.sequence_no
        ):
            self._ensure_sequence_available(
                db,
                week.id,
                sequence_no,
                exclude_item_id=item.id,
            )
            item.sequence_no = sequence_no

        item.class_division_id = new_class_division_id
        item.planned_date = new_planned_date
        item.activity_type = new_activity_type
        item.school_teacher_id = new_school_teacher_id

        if planned_start_time is not None or planned_end_time is not None:
            if planned_start_time is None or planned_end_time is None:
                raise ValueError(
                    "planned_start_time and planned_end_time "
                    "must be provided together."
                )

            if planned_end_time <= planned_start_time:
                raise ValueError(
                    "planned_end_time must be later than "
                    "planned_start_time."
                )

            item.planned_start_time = planned_start_time
            item.planned_end_time = planned_end_time

        if teaching_session is not None and teaching_session.status == "PLANNED":
            teaching_session.class_division_id = item.class_division_id
            teaching_session.session_date = item.planned_date
            teaching_session.planned_start_time = item.planned_start_time
            teaching_session.planned_end_time = item.planned_end_time

        db.flush()

        return item

    # ------------------------------------------------------------------
    # ITEM DELETE
    # ------------------------------------------------------------------

    def delete_item(
        self,
        db: Session,
        *,
        para_teacher_id: UUID,
        item_id: UUID,
    ) -> None:
        item = self._get_item(
            db,
            item_id,
        )

        self._ensure_item_owner(
            item,
            para_teacher_id,
        )

        self._ensure_item_editable(
            db,
            item,
        )

        if item.content is not None:
            db.delete(item.content)

        db.delete(item)
        db.flush()

    def ensure_item_editable(
        self,
        db: Session,
        *,
        para_teacher_id: UUID,
        item_id: UUID,
    ) -> SessionPlanItem:
        item = self._get_item(db, item_id)

        self._ensure_item_owner(item, para_teacher_id)
        self._ensure_item_editable(db, item)

        return item

    # ------------------------------------------------------------------
    # LESSON PLAN CONTENT
    # ------------------------------------------------------------------

    def set_content(
        self,
        db: Session,
        *,
        para_teacher_id: UUID,
        item_id: UUID,
        content: str,
        data_origin: str = "PRODUCTION",
    ) -> SessionPlanContent:
        item = self._get_item(
            db,
            item_id,
        )

        self._ensure_item_owner(
            item,
            para_teacher_id,
        )

        self._ensure_item_editable(
            db,
            item,
        )

        content = content.strip()

        if not content:
            raise ValueError(
                "Lesson-plan content cannot be empty."
            )

        existing = (
            db.query(SessionPlanContent)
            .filter(
                SessionPlanContent.session_plan_item_id == item.id,
            )
            .first()
        )

        if existing is None:
            existing = SessionPlanContent(
                session_plan_item_id=item.id,
                content=content,
                data_origin=data_origin,
            )
            db.add(existing)
        else:
            existing.content = content

        db.flush()

        return existing

    def get_content(
        self,
        db: Session,
        *,
        para_teacher_id: UUID,
        item_id: UUID,
    ) -> SessionPlanContent:
        item = self._get_item(
            db,
            item_id,
        )

        self._ensure_item_owner(
            item,
            para_teacher_id,
        )

        content = (
            db.query(SessionPlanContent)
            .filter(
                SessionPlanContent.session_plan_item_id == item.id,
            )
            .first()
        )

        if content is None:
            raise SessionPlanContentNotFoundError(
                "Lesson-plan content does not exist."
            )

        return content

    # ------------------------------------------------------------------
    # TEACHING SESSION READINESS
    # ------------------------------------------------------------------

    def ensure_ready_for_teaching_session(
        self,
        db: Session,
        *,
        para_teacher_id: UUID,
        item_id: UUID,
    ) -> SessionPlanItem:
        """
        Validate that a plan item is eligible to be linked to a
        TeachingSession.

        This method does not create or commit a TeachingSession.
        """

        item = self._get_item(
            db,
            item_id,
        )

        self._ensure_item_owner(
            item,
            para_teacher_id,
        )

        if item.activity_type == "OBSERVATION":
            raise SessionPlanActivityError(
                "Observation activities must be completed through "
                "the classroom observation workflow."
            )

        existing_session = (
            db.query(TeachingSession)
            .filter(
                TeachingSession.session_plan_item_id == item.id,
            )
            .first()
        )

        if existing_session is not None:
            raise SessionPlanAlreadyLinkedError(
                "This session-plan item is already linked "
                "to a teaching session."
            )

        content = (
            db.query(SessionPlanContent)
            .filter(
                SessionPlanContent.session_plan_item_id == item.id,
            )
            .first()
        )

        if content is None:
            raise MissingLessonPlanContentError(
                "Lesson-plan content is required before "
                "linking the planned session."
            )

        self.validate_week(
            db,
            week=item.session_plan_week,
        )

        return item

    def link_teaching_session(
        self,
        db: Session,
        *,
        para_teacher_id: UUID,
        item_id: UUID,
    ) -> TeachingSession:
        item = self.ensure_ready_for_teaching_session(
            db,
            para_teacher_id=para_teacher_id,
            item_id=item_id,
        )

        teaching_session = TeachingSession(
            session_plan_item_id=item.id,
            class_division_id=item.class_division_id,
            para_teacher_id=para_teacher_id,
            session_date=item.planned_date,
            planned_start_time=item.planned_start_time,
            planned_end_time=item.planned_end_time,
            status="PLANNED",
            data_origin="PRODUCTION",
        )

        db.add(teaching_session)
        db.flush()

        return teaching_session

    # ------------------------------------------------------------------
    # INTERNAL LOOKUPS
    # ------------------------------------------------------------------

    @staticmethod
    def _get_user(
        db: Session,
        user_id: UUID,
    ) -> User:
        user = (
            db.query(User)
            .filter(User.id == user_id)
            .first()
        )

        if user is None:
            raise SessionPlanAccessError(
                "Para-teacher does not exist."
            )

        return user

    @staticmethod
    def _get_week_by_id(
        db: Session,
        week_id: UUID,
    ) -> SessionPlanWeek:
        week = (
            db.query(SessionPlanWeek)
            .filter(SessionPlanWeek.id == week_id)
            .first()
        )

        if week is None:
            raise SessionPlanWeekNotFoundError(
                "Session planning week does not exist."
            )

        return week

    @staticmethod
    def _get_item(
        db: Session,
        item_id: UUID,
    ) -> SessionPlanItem:
        item = (
            db.query(SessionPlanItem)
            .filter(SessionPlanItem.id == item_id)
            .first()
        )

        if item is None:
            raise SessionPlanItemNotFoundError(
                "Session planning item does not exist."
            )

        return item

    @staticmethod
    def _get_class_division(
        db: Session,
        class_division_id: UUID,
    ) -> ClassDivision:
        class_division = (
            db.query(ClassDivision)
            .filter(
                ClassDivision.id == class_division_id,
            )
            .first()
        )

        if class_division is None:
            raise SessionPlanAccessError(
                "Class/division does not exist."
            )

        return class_division

    # ------------------------------------------------------------------
    # INTERNAL AUTHORIZATION
    # ------------------------------------------------------------------

    @staticmethod
    def _ensure_week_owner(
        week: SessionPlanWeek,
        para_teacher_id: UUID,
    ) -> None:
        if week.para_teacher_id != para_teacher_id:
            raise SessionPlanAccessError(
                "You cannot modify another para-teacher's plan."
            )

    @staticmethod
    def _ensure_item_owner(
        item: SessionPlanItem,
        para_teacher_id: UUID,
    ) -> None:
        if item.session_plan_week.para_teacher_id != para_teacher_id:
            raise SessionPlanAccessError(
                "You cannot modify another para-teacher's plan."
            )

    def _ensure_teacher_assignment(
        self,
        db: Session,
        para_teacher: User,
        week_start_date: date,
        week_end_date: date,
    ) -> None:
        assignment = (
            db.query(UserAssignment)
            .filter(
                UserAssignment.user_id == para_teacher.id,
                UserAssignment.is_active.is_(True),
                UserAssignment.start_date <= week_end_date,
                (
                    UserAssignment.end_date.is_(None)
                    | (UserAssignment.end_date >= week_start_date)
                ),
            )
            .first()
        )

        if assignment is None:
            raise SessionPlanAccessError(
                "Para-teacher is not assigned to an active "
                "planning scope during this week."
            )

    def _ensure_class_division_access(
        self,
        db: Session,
        para_teacher_id: UUID,
        class_division: ClassDivision,
        target_date: date,
    ) -> None:
        assignment_query = (
            db.query(UserAssignment)
            .filter(
                UserAssignment.user_id == para_teacher_id,
                UserAssignment.is_active.is_(True),
                UserAssignment.start_date <= target_date,
                (
                    UserAssignment.end_date.is_(None)
                    | (UserAssignment.end_date >= target_date)
                ),
            )
        )

        assignments = assignment_query.all()

        for assignment in assignments:
            if assignment.scope_type == "PROJECT":
                return

            if (
                assignment.scope_type == "SCHOOL"
                and assignment.school_id == class_division.school_id
            ):
                return

        raise SessionPlanAccessError(
            "Para-teacher is not authorized for this class/division."
        )

    @staticmethod
    def _ensure_topic_belongs_to_class_division(
        db: Session,
        topic_id: UUID | None,
        class_division_id: UUID,
    ) -> None:
        if topic_id is None:
            return

        topic = (
            db.query(Topic)
            .filter(
                Topic.id == topic_id,
                Topic.class_division_id == class_division_id,
                Topic.is_active.is_(True),
            )
            .first()
        )

        if topic is None:
            raise SessionPlanTopicError(
                "Selected topic does not exist, is inactive, "
                "or does not belong to this class/division."
            )

    @staticmethod
    def _ensure_activity_target(
        db: Session,
        *,
        activity_type: str | None,
        school_teacher_id: UUID | None,
        class_division: ClassDivision,
    ) -> None:
        if activity_type is None:
            if school_teacher_id is not None:
                raise SessionPlanActivityError(
                    "A school teacher can only be selected for "
                    "an observation activity."
                )
            return

        if activity_type not in WEEKLY_ACTIVITY_MINIMUMS:
            raise SessionPlanActivityError(
                "Activity type must be CLASSROOM, STEM_LAB, or OBSERVATION."
            )

        if activity_type != "OBSERVATION":
            if school_teacher_id is not None:
                raise SessionPlanActivityError(
                    "A school teacher can only be selected for "
                    "an observation activity."
                )
            return

        if class_division.class_level not in {5, 6, 7}:
            raise SessionPlanActivityError(
                "School-teacher observations can only be planned "
                "for classes 5, 6, or 7."
            )

        if school_teacher_id is None:
            raise SessionPlanActivityError(
                "Select the school teacher for the observation activity."
            )

        school_teacher = (
            db.query(SchoolTeacher)
            .filter(
                SchoolTeacher.id == school_teacher_id,
                SchoolTeacher.status == "ACTIVE",
                SchoolTeacher.school_id == class_division.school_id,
            )
            .first()
        )
        if school_teacher is None:
            raise SessionPlanActivityError(
                "The selected school teacher is not active in "
                "the planned class's school."
            )

        active_subject = (
            db.query(SchoolTeacherSubject.id)
            .filter(
                SchoolTeacherSubject.school_teacher_id == school_teacher_id,
                SchoolTeacherSubject.is_active.is_(True),
            )
            .first()
        )
        if active_subject is None:
            raise SessionPlanActivityError(
                "The selected school teacher has no active subject."
            )

    # ------------------------------------------------------------------
    # INTERNAL VALIDATION
    # ------------------------------------------------------------------

    @staticmethod
    def _ensure_monday(
        week_start_date: date,
    ) -> None:
        if week_start_date.isoweekday() != 1:
            raise InvalidPlanningWeekError(
                "Session planning weeks must start on Monday."
            )

    @staticmethod
    def _ensure_planned_date(
        week: SessionPlanWeek,
        planned_date: date,
    ) -> None:
        if not (
            week.week_start_date
            <= planned_date
            <= week.week_end_date
        ):
            raise InvalidPlanningDateError(
                "Planned date must fall within the planning week."
            )

    @staticmethod
    def _ensure_no_duplicate_class_date(
        db: Session,
        week_id: UUID,
        class_division_id: UUID,
        planned_date: date,
        *,
        exclude_item_id: UUID | None = None,
    ) -> None:
        query = (
            db.query(SessionPlanItem)
            .filter(
                SessionPlanItem.session_plan_week_id == week_id,
                SessionPlanItem.class_division_id == class_division_id,
                SessionPlanItem.planned_date == planned_date,
                or_(
                    SessionPlanItem.activity_type.is_(None),
                    SessionPlanItem.activity_type != "OBSERVATION",
                ),
            )
        )

        if exclude_item_id is not None:
            query = query.filter(
                SessionPlanItem.id != exclude_item_id,
            )

        if query.first() is not None:
            raise DuplicatePlanningItemError(
                "A classroom or STEM lab session for this class/division "
                "is already planned on this date."
            )

    @staticmethod
    def _ensure_sequence_available(
        db: Session,
        week_id: UUID,
        sequence_no: int,
        *,
        exclude_item_id: UUID | None = None,
    ) -> None:
        if sequence_no <= 0:
            raise ValueError(
                "sequence_no must be greater than zero."
            )

        query = (
            db.query(SessionPlanItem)
            .filter(
                SessionPlanItem.session_plan_week_id == week_id,
                SessionPlanItem.sequence_no == sequence_no,
            )
        )

        if exclude_item_id is not None:
            query = query.filter(
                SessionPlanItem.id != exclude_item_id,
            )

        if query.first() is not None:
            raise DuplicateSequenceError(
                "The sequence number is already used in this week."
            )

    @staticmethod
    def _ensure_item_editable(
        db: Session,
        item: SessionPlanItem,
    ) -> None:
        observation = (
            db.query(ClassroomObservation.id)
            .filter(
                ClassroomObservation.session_plan_item_id == item.id,
            )
            .first()
        )
        if observation is not None:
            raise SessionPlanItemLockedError(
                "The planned observation is no longer editable "
                "because it has been completed."
            )

        teaching_session = (
            db.query(TeachingSession)
            .filter(
                TeachingSession.session_plan_item_id == item.id,
            )
            .first()
        )

        if teaching_session is None:
            return

        if teaching_session.status == TEACHING_SESSION_STARTED_STATUS:
            raise SessionPlanItemLockedError(
                "The session-plan item cannot be edited because "
                "the teaching session has started."
            )

        # A completed/cancelled session is also no longer a normal
        # planning-edit state. The explicit confirmed requirement is
        # that edits stop once the session has started.
        if teaching_session.status in {
            "COMPLETED",
            "CANCELLED",
        }:
            raise SessionPlanItemLockedError(
                "The session-plan item is no longer editable "
                "through the normal planning workflow."
            )