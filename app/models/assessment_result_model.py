
from datetime import datetime
from typing import TYPE_CHECKING
from enum import StrEnum
from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.assessment_submission_model import AssessmentSubmission

class ResultStatus(StrEnum):
    PENDING = "pending"
    PUBLISHED = "published"

class AssessmentResult(Base, BaseModel):
    __tablename__ = "assessment_results"

    submission_id: Mapped[str] = mapped_column(
        ForeignKey(
            "assessment_submissions.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        unique=True,
    )

    total_marks: Mapped[float] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )

    marks_obtained: Mapped[float] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )

    percentage: Mapped[float] = mapped_column(
        Numeric(5, 2),
        nullable=False,
    )

    correct_answers: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    incorrect_answers: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    unanswered: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    accuracy: Mapped[float] = mapped_column(
        Numeric(5, 2),
        nullable=False,
    )

    passed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
    )
    
    status: Mapped[ResultStatus] = mapped_column(
            Enum(ResultStatus),
            nullable=False,
            default=ResultStatus.PENDING,
    )

    time_taken_seconds: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    feedback: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    submission: Mapped["AssessmentSubmission"] = relationship(
        "AssessmentSubmission",
        back_populates="result",
    )