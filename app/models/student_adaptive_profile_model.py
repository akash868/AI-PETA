from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Float,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.core.enums import AdaptiveDifficulty
from enum import Enum as PyEnum

if TYPE_CHECKING:
    from app.models.student_profile_model import StudentProfile

class LearningPace(str, PyEnum):
    SLOW = "SLOW"
    MODERATE = "MODERATE"
    FAST = "FAST"

class StudentAdaptiveProfile(Base, BaseModel):
    __tablename__ = "student_adaptive_profiles"

    __table_args__ = (
        Index(
            "ix_student_adaptive_profile_student",
            "student_profile_id",
            unique=True,
        ),
        Index(
            "ix_student_adaptive_profile_updated_at",
            "updated_at",
        ),
    )

    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
        unique=True,
    )

    current_difficulty: Mapped[AdaptiveDifficulty] = mapped_column(
        Enum(AdaptiveDifficulty),
        nullable=False,
    )

    recommended_difficulty: Mapped[AdaptiveDifficulty] = mapped_column(
        Enum(AdaptiveDifficulty),
        nullable=False,
    )

    recent_quiz_score: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    learning_pace: Mapped[LearningPace | None] = mapped_column(
    Enum(LearningPace),
    nullable=True,
    )

    lesson_completion_rate: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    student_profile: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
        back_populates="adaptive_profile",
        uselist=False,
    )