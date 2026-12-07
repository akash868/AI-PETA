from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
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
    from app.models.assessment_question_model import AssessmentQuestion
    from app.models.assessment_question_option_model import (
        AssessmentQuestionOption,
    )
    from app.models.assessment_answer_option_model import AssessmentAnswerOption


class AssessmentAnswer(Base, BaseModel):
    __tablename__ = "assessment_answers"

    __table_args__ = (
        UniqueConstraint(
            "submission_id",
            "question_id",
            name="uq_assessment_answer_question",
        ),
    )

    submission_id: Mapped[str] = mapped_column(
        ForeignKey("assessment_submissions.id", ondelete="CASCADE"),
        nullable=False,
    )

    question_id: Mapped[str] = mapped_column(
        ForeignKey("assessment_questions.id"),
        nullable=False,
    )

    selected_option_id: Mapped[str | None] = mapped_column(
        ForeignKey("assessment_question_options.id"),
        nullable=True,
    )

    answer_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    is_correct: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
    )

    marks_obtained: Mapped[float | None] = mapped_column(
        Numeric(10, 2),
        nullable=True,
    )
    teacher_comment: Mapped[str | None] = mapped_column( Text, nullable=True, )
    time_taken_seconds: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    submission: Mapped["AssessmentSubmission"] = relationship(
        "AssessmentSubmission",
        back_populates="answers",
    )

    question: Mapped["AssessmentQuestion"] = relationship(
        "AssessmentQuestion",
        back_populates="answers",
    )

    selected_option: Mapped[
        "AssessmentQuestionOption | None"
    ] = relationship(
        "AssessmentQuestionOption",
        foreign_keys=[selected_option_id],
    )

    selected_options: Mapped[list["AssessmentAnswerOption"]] = relationship(
        "AssessmentAnswerOption",
        back_populates="answer",
        cascade="all, delete-orphan",
    )
