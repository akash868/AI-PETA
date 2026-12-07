# app/models/assessment_question_model.py

from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.assessment_model import Assessment
    from app.models.assessment_question_option_model import (
        AssessmentQuestionOption,
    )
    from app.models.assessment_answer_model import AssessmentAnswer
    from app.models.topic_model import Topic


class AssessmentQuestionType(StrEnum):
    MCQ = "MCQ"
    MULTIPLE_ANSWER = "MULTIPLE_ANSWER"
    DESCRIPTIVE = "DESCRIPTIVE"
    TRUE_FALSE = "TRUE_FALSE"


class Difficulty(StrEnum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"


class AssessmentQuestion(Base, BaseModel):
    __tablename__ = "assessment_questions"

    __table_args__ = (
        UniqueConstraint(
            "assessment_id",
            "display_order",
            name="uq_assessment_question_order",
        ),
    )

    assessment_id: Mapped[str] = mapped_column(
        ForeignKey("assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    topic_id: Mapped[str] = mapped_column(
    ForeignKey("topics.id"),
    nullable=False,
    index=True,
    )

    question: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    question_type: Mapped[AssessmentQuestionType | None] = mapped_column(
        Enum(AssessmentQuestionType),
        nullable=True,
    )

    difficulty: Mapped[Difficulty] = mapped_column(
        Enum(Difficulty),
        nullable=False,
    )

    marks: Mapped[float] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )

    sample_answer: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    display_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    assessment: Mapped["Assessment"] = relationship(
        "Assessment",
        back_populates="questions",
    )

    options: Mapped[list["AssessmentQuestionOption"]] = relationship(
        "AssessmentQuestionOption",
        back_populates="question",
        cascade="all, delete-orphan",
    )

    answers: Mapped[list["AssessmentAnswer"]] = relationship(
        "AssessmentAnswer",
        back_populates="question",
    )

    topic: Mapped["Topic"] = relationship(
    "Topic",
    back_populates="assessment_questions",
   )