
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.assessment_answer_model import AssessmentAnswer
    from app.models.assessment_question_option_model import (
        AssessmentQuestionOption,
    )


class AssessmentAnswerOption(Base, BaseModel):
    __tablename__ = "assessment_answer_options"

    __table_args__ = (
        UniqueConstraint(
            "assessment_answer_id",
            "assessment_question_option_id",
            name="uq_assessment_answer_option",
        ),
    )

    assessment_answer_id: Mapped[str] = mapped_column(
        ForeignKey(
            "assessment_answers.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    assessment_question_option_id: Mapped[str] = mapped_column(
        ForeignKey(
            "assessment_question_options.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    answer: Mapped["AssessmentAnswer"] = relationship(
        "AssessmentAnswer",
        back_populates="selected_options",
    )

    question_option: Mapped["AssessmentQuestionOption"] = relationship(
        "AssessmentQuestionOption",
        back_populates="selected_by",
    )