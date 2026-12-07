from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.core.enums import AssessmentDifficultyLevel

if TYPE_CHECKING:
    from app.models.assessment_question_model import AssessmentQuestion
    from app.models.assessment_submission_model import AssessmentSubmission


class AssessmentType(StrEnum):
    QUIZ = "QUIZ"
    MULTIPLE_QA = "MULTIPLE_QA"
    EXAM = "EXAM"


class AssessmentStatus(StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    CLOSED = "CLOSED"

class EvaluationMethod(StrEnum):
    MANUAL = "MANUAL"
    SYSTEM = "SYSTEM"    


class Assessment(Base, BaseModel):
    __tablename__ = "assessments"

    course_id: Mapped[str] = mapped_column(
        ForeignKey("courses.id"),
        nullable=False,
        index=True,
    )

    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id"),
        nullable=False,
        index=True,
    )

    difficulty: Mapped[AssessmentDifficultyLevel] = mapped_column(
            Enum(AssessmentDifficultyLevel),
            nullable=False,
        )

    created_by: Mapped[str] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    assessment_type: Mapped[AssessmentType] = mapped_column(
        Enum(AssessmentType),
        nullable=False,
    )

    evaluation_method: Mapped[EvaluationMethod] = mapped_column(
    Enum(EvaluationMethod),
    nullable=False,
    )

    shuffle_questions: Mapped[bool] = mapped_column(
    Boolean,
    nullable=False,
    default=False,
    )

    shuffle_answers: Mapped[bool] = mapped_column(
    Boolean,
    nullable=False,
    default=False,
    )

    instructions: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    duration_minutes: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    passing_score: Mapped[float | None] = mapped_column(
        Numeric(5, 2),
        nullable=True,
    )

    max_attempts: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    start_date: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )
    
    due_date: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    late_submission_date: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    total_marks: Mapped[float] = mapped_column(
        Numeric(10, 2),
        nullable=True,
    )

    status: Mapped[AssessmentStatus] = mapped_column(
        Enum(AssessmentStatus),
        nullable=False,
        default=AssessmentStatus.DRAFT,
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )   

    questions: Mapped[list["AssessmentQuestion"]] = relationship(
        "AssessmentQuestion",
        back_populates="assessment",
        cascade="all, delete-orphan",
    )

    submissions: Mapped[list["AssessmentSubmission"]] = relationship(
        "AssessmentSubmission",
        back_populates="assessment",
        cascade="all, delete-orphan",
    )

    course = relationship(
    "Course",
    back_populates="assessments"
    )

    subject = relationship(
    "Subject",
    back_populates="assessments"
    )