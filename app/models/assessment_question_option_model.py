from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.assessment_question_model import AssessmentQuestion
    from app.models.assessment_answer_option_model import AssessmentAnswerOption


class AssessmentQuestionOption(Base, BaseModel):
    __tablename__ = "assessment_question_options"

    __table_args__ = (
        UniqueConstraint(
            "assessment_question_id",
            "display_order",
            name="uq_assessment_question_option_order",
        ),
    )

    assessment_question_id: Mapped[str] = mapped_column(
        ForeignKey(
            "assessment_questions.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    option_text: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    is_correct: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    display_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    question: Mapped["AssessmentQuestion"] = relationship(
        "AssessmentQuestion",
        back_populates="options",
    )

    selected_by: Mapped[list["AssessmentAnswerOption"]] = relationship(
        "AssessmentAnswerOption",
        back_populates="question_option",
    )