from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.student_profile_model import StudentProfile
    from app.models.subject_model import Subject
    from app.models.course_model import Course
    from app.models.coursemodule_model import CourseModule
    from app.models.lesson_model import Lesson
    from app.models.ai_message_model import AIMessage


class AIConversation(
    Base,
    BaseModel
):
    __tablename__ = "ai_conversations"

    __table_args__ = (
        Index(
        "ix_ai_conversation_student",
        "student_profile_id",
        ),
        Index(
            "ix_ai_conversation_last_message",
            "last_message_at",
        ),
    )

    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    last_message_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    video_upload_id: Mapped[str | None] = mapped_column(
        ForeignKey("student_video_uploads.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships

    student: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
        back_populates="ai_conversations",
    )

    messages: Mapped[list["AIMessage"]] = relationship(
        "AIMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
    )
