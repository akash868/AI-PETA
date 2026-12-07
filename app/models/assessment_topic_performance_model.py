# app/models/assessment_topic_performance_model.py

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.assessment_submission_model import AssessmentSubmission
    from app.models.topic_model import Topic


class EvaluationSource(StrEnum):
    AI = "AI"
    SYSTEM = "SYSTEM"
    TEACHER = "TEACHER"


class AssessmentTopicPerformance(Base, BaseModel):
    __tablename__ = "assessment_topic_performances"

    __table_args__ = (
        UniqueConstraint(
            "submission_id",
            "topic_id",
            name="uq_assessment_submission_topic",
        ),
    )

    submission_id: Mapped[str] = mapped_column(
        ForeignKey(
            "assessment_submissions.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    topic_id: Mapped[str] = mapped_column(
        ForeignKey("topics.id"),
        nullable=False,
        index=True,
    )

    question_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    attempted_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    correct_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    total_marks: Mapped[float] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )

    marks_obtained: Mapped[float] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=0,
    )

    performance_percentage: Mapped[float] = mapped_column(
        Numeric(5, 2),
        nullable=False,
    )

    mastery_percentage: Mapped[float | None] = mapped_column(
        Numeric(5, 2),
        nullable=True,
    )

    accuracy_percentage: Mapped[float | None] = mapped_column(
        Numeric(5, 2),
        nullable=True,
    )

    confidence: Mapped[float | None] = mapped_column(
        Numeric(5, 2),
        nullable=True,
    )

    evidence: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    time_spent_seconds: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    evaluation_source: Mapped[EvaluationSource] = mapped_column(
        Enum(EvaluationSource),
        nullable=False,
        default=EvaluationSource.AI,
    )

    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    submission: Mapped["AssessmentSubmission"] = relationship(
        "AssessmentSubmission",
        back_populates="topic_performances",
    )

    topic: Mapped["Topic"] = relationship(
        "Topic",
        back_populates="assessment_topic_performances",
    )
