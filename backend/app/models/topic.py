import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    class_division_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "class_divisions.id",
            name="fk_topic_class_division",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "users.id",
            name="fk_topic_creator",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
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
        CheckConstraint(
            "data_origin IN ('PRODUCTION', 'DEMO', 'TEST')",
            name="ck_topic_data_origin",
        ),
        Index(
            "ix_topics_class_division_id",
            "class_division_id",
        ),
        Index(
            "ix_topics_created_by",
            "created_by",
        ),
        Index(
            "uq_topic_class_division_name_lower",
            "class_division_id",
            func.lower(name),
            unique=True,
        ),
    )

    class_division = relationship(
        "ClassDivision",
        back_populates="topics",
    )

    creator = relationship(
        "User",
        back_populates="created_topics",
    )

    session_plan_items = relationship(
        "SessionPlanItem",
        back_populates="topic",
    )

    session_topic_progress_records = relationship(
        "SessionTopicProgress",
        back_populates="topic",
    )
