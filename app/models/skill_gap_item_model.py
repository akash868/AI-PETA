from typing import TYPE_CHECKING

from sqlalchemy import (
    Enum,
    ForeignKey,
    Index,
    Numeric,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.core.enums import SkillGapClassification

if TYPE_CHECKING:
    from app.models.skill_gap_analysis_model import SkillGapAnalysis
    from app.models.topic_model import Topic


class SkillGapItem(Base, BaseModel):
    __tablename__ = "skill_gap_items"

    __table_args__ = (
        Index(
            "ix_skill_gap_item_analysis",
            "skill_gap_analysis_id",
        ),
        Index(
            "ix_skill_gap_item_topic",
            "topic_id",
        ),
    )

    skill_gap_analysis_id: Mapped[str] = mapped_column(
        ForeignKey("skill_gap_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )

    topic_id: Mapped[str] = mapped_column(
        ForeignKey("topics.id"),
        nullable=False,
    )

    mastery_percentage: Mapped[float] = mapped_column(
        Numeric(5, 2),
        nullable=False,
    )

    classification: Mapped[SkillGapClassification] = mapped_column(
        Enum(SkillGapClassification),
        nullable=False,
    )

    analysis: Mapped["SkillGapAnalysis"] = relationship(
        "SkillGapAnalysis",
        back_populates="items",
    )

    topic: Mapped["Topic"] = relationship(
        "Topic",
        back_populates="skill_gap_items",
    )