from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.core.enums import AIGenerationSource

if TYPE_CHECKING:
    from app.models.student_profile_model import StudentProfile
    from app.models.skill_gap_item_model import SkillGapItem


class SkillGapAnalysis(Base, BaseModel):
    __tablename__ = "skill_gap_analyses"

    __table_args__ = (
        Index(
            "ix_skill_gap_analysis_student",
            "student_profile_id",
        ),
        Index(
            "ix_skill_gap_analysis_generated_at",
            "generated_at",
        ),
    )

    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
    )

    overall_mastery_percentage: Mapped[float] = mapped_column(
        Numeric(5, 2),
        nullable=False,
    )

    skill_gap_percentage: Mapped[float] = mapped_column(
        Numeric(5, 2),
        nullable=False,
    )

    generation_source: Mapped[AIGenerationSource] = mapped_column(
        Enum(AIGenerationSource),
        nullable=False,
        default=AIGenerationSource.STATIC,
    )

    generated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    student_profile: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
        back_populates="skill_gap_analyses",
    )

    items: Mapped[list["SkillGapItem"]] = relationship(
        "SkillGapItem",
        back_populates="analysis",
        cascade="all, delete-orphan",
    )