from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.assignment_evaluation_model import AssignmentEvaluation
    from app.models.teacher_profile_model import TeacherProfile


class AssignmentTeacherReviewAction(StrEnum):
    APPROVE = "APPROVE"
    MODIFY = "MODIFY"


class AssignmentTeacherReview(Base, BaseModel):
    __tablename__ = "assignment_teacher_reviews"

    evaluation_id: Mapped[str] = mapped_column(
        ForeignKey("assignment_evaluations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    teacher_id: Mapped[str] = mapped_column(
        ForeignKey("teacher_profiles.id"),
        nullable=False,
        index=True,
    )

    teacher_marks: Mapped[float | None] = mapped_column(
        Numeric(10, 2),
        nullable=True,
    )

    teacher_comments: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    action: Mapped[AssignmentTeacherReviewAction] = mapped_column(
        Enum(AssignmentTeacherReviewAction),
        nullable=False,
    )

    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    evaluation: Mapped["AssignmentEvaluation"] = relationship(
        "AssignmentEvaluation",
        back_populates="teacher_reviews",
    )

    teacher: Mapped["TeacherProfile"] = relationship(
        "TeacherProfile",
    )