from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.core.enums import (
    AdaptiveDifficulty,
    AIGenerationSource,
)

if TYPE_CHECKING:
    from app.models.student_profile_model import StudentProfile


class AdaptiveLearningRecord(Base, BaseModel):
    __tablename__ = "adaptive_learning_records"

    __table_args__ = (
        Index(
            "ix_adaptive_learning_student",
            "student_profile_id",
        ),
        Index(
            "ix_adaptive_learning_evaluated_at",
            "evaluated_at",
        ),
    )

    # Student whose adaptive state changed
    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
    )

    # Previous adaptive level
    previous_difficulty: Mapped[AdaptiveDifficulty | None] = mapped_column(
        Enum(AdaptiveDifficulty),
        nullable=True,
    )

    # Difficulty before/at this evaluation
    current_difficulty: Mapped[AdaptiveDifficulty] = mapped_column(
        Enum(AdaptiveDifficulty),
        nullable=False,
    )

    # Difficulty recommended by the adaptive engine
    recommended_difficulty: Mapped[AdaptiveDifficulty] = mapped_column(
        Enum(AdaptiveDifficulty),
        nullable=False,
    )

    # Why the recommendation was made
    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # STATIC / AI
    generation_source: Mapped[AIGenerationSource] = mapped_column(
        Enum(AIGenerationSource),
        nullable=False,
        default=AIGenerationSource.STATIC,
    )

    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    student_profile: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
        back_populates="adaptive_learning_records",
    )