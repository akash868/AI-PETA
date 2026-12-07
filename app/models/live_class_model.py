from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.user_model import User
    from app.models.teacher_profile_model import TeacherProfile
    from app.models.course_model import Course
    from app.models.subject_model import Subject
    from app.models.live_class_participant_model import LiveClassParticipant
    from app.models.live_class_session_model import LiveClassSession
    from app.models.live_class_recording_model import LiveClassRecording
    from app.models.live_class_chat_message_model import LiveClassChatMessage
    from app.models.live_class_poll_model import LiveClassPoll
    from app.models.live_class_reminder_model import LiveClassReminder


class LiveClassStatus(StrEnum):
    DRAFT = "DRAFT"
    SCHEDULED = "SCHEDULED"
    LIVE = "LIVE"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class LiveClassType(StrEnum):
    LIVE = "LIVE"


class LiveClass(Base, BaseModel):
    __tablename__ = "live_classes"

    __table_args__ = (
        CheckConstraint(
            "end_at > start_at",
            name="ck_live_class_end_after_start",
        ),

        Index(
            "ix_live_class_created_by",
            "created_by",
        ),

        Index(
            "ix_live_class_teacher_profile_id",
            "teacher_profile_id",
        ),

        Index(
            "ix_live_class_course_id",
            "course_id",
        ),

        Index(
            "ix_live_class_subject_id",
            "subject_id",
        ),

        Index(
            "ix_live_class_status",
            "status",
        ),

        Index(
            "ix_live_class_start_at",
            "start_at",
        ),
    )

    # --------------------------------
    # Created By
    # --------------------------------
    created_by: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id"),
        nullable=False,
    )

    # --------------------------------
    # Teacher
    # --------------------------------
    teacher_profile_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("teacher_profiles.id"),
        nullable=False,
    )

    # --------------------------------
    # Course
    # --------------------------------
    course_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("courses.id"),
        nullable=False,
    )

    # --------------------------------
    # Subject
    # --------------------------------
    subject_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("subjects.id"),
        nullable=False,
    )

    # --------------------------------
    # Basic Information
    # --------------------------------
    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # --------------------------------
    # Schedule
    # --------------------------------
    start_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    end_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    # --------------------------------
    # Class Type
    # --------------------------------
    class_type: Mapped[LiveClassType] = mapped_column(
        Enum(LiveClassType),
        nullable=False,
        default=LiveClassType.LIVE,
    )

    # --------------------------------
    # Status
    # --------------------------------
    status: Mapped[LiveClassStatus] = mapped_column(
        Enum(LiveClassStatus),
        nullable=False,
        default=LiveClassStatus.DRAFT,
    )

    # --------------------------------
    # Live Class Settings
    # --------------------------------
    record_automatically: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    interactive_chat_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    mute_participants_on_entry: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    # --------------------------------
    # Lifecycle timestamps
    # --------------------------------
    scheduled_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    ended_at: Mapped[datetime | None] = mapped_column(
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

    created_by_user: Mapped["User"] = relationship(
        "User",
        foreign_keys=[created_by],
    )

    # teacher_profile: Mapped["TeacherProfile"] = relationship(
    #     "TeacherProfile",
    #     foreign_keys=[teacher_profile_id],
    # )

    # course: Mapped["Course"] = relationship(
    #     "Course",
    #     foreign_keys=[course_id],
    # )

    # subject: Mapped["Subject"] = relationship(
    #     "Subject",
    #     foreign_keys=[subject_id],
    # )

    participants: Mapped[list["LiveClassParticipant"]] = relationship(
        "LiveClassParticipant",
        back_populates="live_class",
        cascade="all, delete-orphan",
    )

    sessions: Mapped[list["LiveClassSession"]] = relationship(
        "LiveClassSession",
        back_populates="live_class",
        cascade="all, delete-orphan",
    )

    recordings: Mapped[list["LiveClassRecording"]] = relationship(
        "LiveClassRecording",
        back_populates="live_class",
        cascade="all, delete-orphan",
    )

    chat_messages: Mapped[list["LiveClassChatMessage"]] = relationship(
        "LiveClassChatMessage",
        back_populates="live_class",
        cascade="all, delete-orphan",
    )

    polls: Mapped[list["LiveClassPoll"]] = relationship(
        "LiveClassPoll",
        back_populates="live_class",
        cascade="all, delete-orphan",
    )

    course: Mapped["Course"] = relationship(
    "Course",
    foreign_keys=[course_id],
    back_populates="live_classes",
    )

    subject: Mapped["Subject"] = relationship(
        "Subject",
        foreign_keys=[subject_id],
        back_populates="live_classes",
    )

    teacher_profile: Mapped["TeacherProfile"] = relationship(
    "TeacherProfile",
    foreign_keys=[teacher_profile_id],
    back_populates="live_classes",
    )

    reminders: Mapped[list["LiveClassReminder"]] = relationship(
    "LiveClassReminder",
    back_populates="live_class",
    cascade="all, delete-orphan",
    )