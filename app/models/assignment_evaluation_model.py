from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.assignment_feedback_model import AssignmentFeedback
    from app.models.assignment_similarity_result_model import AssignmentSimilarityResult
    from app.models.assignment_submission_model import AssignmentSubmission
    from app.models.assignment_teacher_review_model import AssignmentTeacherReview


class AssignmentEvaluationStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class AssignmentEvaluation(Base, BaseModel):
    __tablename__ = "assignment_evaluations"

    submission_id: Mapped[str] = mapped_column(
        ForeignKey("assignment_submissions.id"),
        nullable=False,
        index=True,
    )

    status: Mapped[AssignmentEvaluationStatus] = mapped_column(
        Enum(AssignmentEvaluationStatus),
        nullable=False,
        default=AssignmentEvaluationStatus.PENDING,
    )

    total_marks: Mapped[float | None] = mapped_column(
        Numeric(10, 2),
        nullable=True,
    )

    marks_obtained: Mapped[float | None] = mapped_column(
        Numeric(10, 2),
        nullable=True,
    )

    percentage: Mapped[float | None] = mapped_column(
        Numeric(5, 2),
        nullable=True,
    )

    evaluation_summary: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    # Set when the result is published to the student; after that the
    # evaluation, feedback and teacher review are read-only.
    feedback_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    submission: Mapped["AssignmentSubmission"] = relationship(
        "AssignmentSubmission",
        back_populates="evaluations",
    )

    feedback: Mapped[list["AssignmentFeedback"]] = relationship(
        "AssignmentFeedback",
        back_populates="evaluation",
        cascade="all, delete-orphan",
    )

    similarity_results: Mapped[list["AssignmentSimilarityResult"]] = relationship(
        "AssignmentSimilarityResult",
        back_populates="evaluation",
        cascade="all, delete-orphan",
    )

    teacher_reviews: Mapped[list["AssignmentTeacherReview"]] = relationship(
        "AssignmentTeacherReview",
        back_populates="evaluation",
        cascade="all, delete-orphan",
    )