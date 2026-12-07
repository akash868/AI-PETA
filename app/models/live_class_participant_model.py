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
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.live_class_model import LiveClass
    from app.models.student_profile_model import StudentProfile
    from app.models.teacher_profile_model import TeacherProfile
    from app.models.live_class_participant_session_model import (
        LiveClassParticipantSession,
    )


class LiveClassParticipantStatus(StrEnum):
    REGISTERED = "REGISTERED"
    JOINED = "JOINED"
    LEFT_EARLY = "LEFT_EARLY"
    LATE = "LATE"
    LEFT = "LEFT"
    ABSENT = "ABSENT"


class LiveClassParticipantRole(StrEnum):
    TEACHER = "TEACHER"
    STUDENT = "STUDENT"


class LiveClassParticipant(Base, BaseModel):
    __tablename__ = "live_class_participants"

    __table_args__ = (
        # One teacher participation record per live class.
        UniqueConstraint(
            "live_class_id",
            "teacher_profile_id",
            name="uq_live_class_teacher_participant",
        ),

        # One student participation record per live class.
        UniqueConstraint(
            "live_class_id",
            "student_profile_id",
            name="uq_live_class_student_participant",
        ),

        # Exactly one profile ID must be populated.
        CheckConstraint(
            """
            (
                teacher_profile_id IS NOT NULL
                AND student_profile_id IS NULL
            )
            OR
            (
                teacher_profile_id IS NULL
                AND student_profile_id IS NOT NULL
            )
            """,
            name="ck_live_class_participant_one_profile",
        ),

        Index(
            "ix_live_class_participant_live_class",
            "live_class_id",
        ),

        Index(
            "ix_live_class_participant_teacher",
            "teacher_profile_id",
        ),

        Index(
            "ix_live_class_participant_student",
            "student_profile_id",
        ),

        Index(
            "ix_live_class_participant_status",
            "status",
        ),

        Index(
            "ix_live_class_participant_role",
            "role",
        ),
    )

    live_class_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "live_classes.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    teacher_profile_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey(
            "teacher_profiles.id",
            ondelete="CASCADE",
        ),
        nullable=True,
    )

    student_profile_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey(
            "student_profiles.id",
            ondelete="CASCADE",
        ),
        nullable=True,
    )

    role: Mapped[LiveClassParticipantRole] = mapped_column(
        Enum(LiveClassParticipantRole),
        nullable=False,
    )

    status: Mapped[LiveClassParticipantStatus] = mapped_column(
        Enum(LiveClassParticipantStatus),
        nullable=False,
        default=LiveClassParticipantStatus.REGISTERED,
    )

    joined_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    left_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    is_present: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    live_class: Mapped["LiveClass"] = relationship(
        "LiveClass",
        back_populates="participants",
    )

    teacher_profile: Mapped["TeacherProfile | None"] = relationship(
        "TeacherProfile",
    )

    student_profile: Mapped["StudentProfile | None"] = relationship(
        "StudentProfile",
        back_populates="live_class_participants",
    )

    connection_sessions: Mapped[
        list["LiveClassParticipantSession"]
    ] = relationship(
        "LiveClassParticipantSession",
        back_populates="participant",
        cascade="all, delete-orphan",
    )