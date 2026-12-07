from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.assignment_evaluation_model import AssignmentEvaluation


class AssignmentSimilarityResult(Base, BaseModel):
    __tablename__ = "assignment_similarity_results"

    evaluation_id: Mapped[str] = mapped_column(
        ForeignKey("assignment_evaluations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    similarity_percentage: Mapped[float | None] = mapped_column(
        Numeric(5, 2),
        nullable=True,
    )

    threshold_percentage: Mapped[float | None] = mapped_column(
        Numeric(5, 2),
        nullable=True,
    )

    is_flagged: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    details: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    checked_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    evaluation: Mapped["AssignmentEvaluation"] = relationship(
        "AssignmentEvaluation",
        back_populates="similarity_results",
    )