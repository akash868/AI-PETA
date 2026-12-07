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
from app.core.enums import AIGenerationSource

if TYPE_CHECKING:
    from app.models.student_profile_model import StudentProfile
    from app.models.ai_recommendation_model import AIRecommendation


class AIRecommendationUpdate(Base, BaseModel):
    __tablename__ = "ai_recommendation_updates"

    __table_args__ = (
        Index(
            "ix_ai_recommendation_update_student",
            "student_profile_id",
        ),
        Index(
            "ix_ai_recommendation_update_recommendation",
            "recommendation_id",
        ),
        Index(
            "ix_ai_recommendation_update_created_at",
            "created_at",
        ),
    )

    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
    )

    recommendation_id: Mapped[str | None] = mapped_column(
        ForeignKey("ai_recommendations.id"),
        nullable=True,
    )

    change_description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    generation_source: Mapped[AIGenerationSource] = mapped_column(
        Enum(AIGenerationSource),
        nullable=False,
        default=AIGenerationSource.STATIC,
    )

    student_profile: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
        back_populates="ai_recommendation_updates",
    )

    recommendation: Mapped["AIRecommendation | None"] = relationship(
        "AIRecommendation",
        back_populates="updates",
    )