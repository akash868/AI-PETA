from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.assignment_evaluation_model import AssignmentEvaluation


class AssignmentFeedback(Base, BaseModel):
    __tablename__ = "assignment_feedback"

    evaluation_id: Mapped[str] = mapped_column(
        ForeignKey("assignment_evaluations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    feedback_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    strengths: Mapped[list[str] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    areas_to_improve: Mapped[list[str] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    improvement_suggestions: Mapped[list[str] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    question_analysis: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    evaluation: Mapped["AssignmentEvaluation"] = relationship(
        "AssignmentEvaluation",
        back_populates="feedback",
    )