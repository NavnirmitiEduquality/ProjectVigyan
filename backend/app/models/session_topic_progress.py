import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class SessionTopicProgress(Base):
    __tablename__ = "session_topic_progress"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    teaching_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "teaching_sessions.id",
            name="fk_session_topic_progress_teaching_session",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    topic_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "topics.id",
            name="fk_session_topic_progress_topic",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    para_teacher_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "users.id",
            name="fk_session_topic_progress_para_teacher",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    progress_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    progress_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    data_origin: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PRODUCTION",
        server_default="PRODUCTION",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "teaching_session_id",
            name="uq_session_topic_progress_teaching_session",
        ),
        CheckConstraint(
            "progress_status IN ('IN_PROGRESS', 'COMPLETED')",
            name="ck_session_topic_progress_status",
        ),
        CheckConstraint(
            "data_origin IN ('PRODUCTION', 'DEMO', 'TEST')",
            name="ck_session_topic_progress_data_origin",
        ),
        Index(
            "ix_session_topic_progress_topic_id",
            "topic_id",
        ),
        Index(
            "ix_session_topic_progress_para_teacher_id",
            "para_teacher_id",
        ),
    )

    teaching_session = relationship(
        "TeachingSession",
        back_populates="topic_progress",
    )

    topic = relationship(
        "Topic",
        back_populates="session_topic_progress_records",
    )

    para_teacher = relationship(
        "User",
        back_populates="session_topic_progress_records",
    )
