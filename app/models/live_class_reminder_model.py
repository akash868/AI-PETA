from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.live_class_model import LiveClass
    from app.models.student_profile_model import StudentProfile


class LiveClassReminderStatus(StrEnum):
    SCHEDULED = "SCHEDULED"
    SENT = "SENT"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class LiveClassReminder(Base, BaseModel):
    __tablename__ = "live_class_reminders"

    __table_args__ = (
        UniqueConstraint(
            "live_class_id",
            "student_profile_id",
            name="uq_live_class_reminder_student",
        ),
        Index(
            "ix_live_class_reminder_remind_at",
            "remind_at",
        ),
        Index(
            "ix_live_class_reminder_status_remind_at",
            "status",
            "remind_at",
        ),
        Index(
            "ix_live_class_reminder_student",
            "student_profile_id",
        ),
    )

    # --------------------------------
    # Live Class
    # --------------------------------
    live_class_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "live_classes.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    # --------------------------------
    # Student
    # --------------------------------
    student_profile_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "student_profiles.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    # --------------------------------
    # Scheduled Reminder Time
    # --------------------------------
    remind_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    # --------------------------------
    # Reminder Status
    # --------------------------------
    status: Mapped[LiveClassReminderStatus] = mapped_column(
        Enum(LiveClassReminderStatus),
        nullable=False,
        default=LiveClassReminderStatus.SCHEDULED,
    )

    # --------------------------------
    # Reminder Lifecycle
    # --------------------------------
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    # --------------------------------
    # Relationships
    # --------------------------------
    live_class: Mapped["LiveClass"] = relationship(
        "LiveClass",
        back_populates="reminders",
    )

    student_profile: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
        back_populates="live_class_reminders",
    )