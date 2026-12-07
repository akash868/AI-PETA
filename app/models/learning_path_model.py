from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.core.enums import (
    AIGenerationSource,
    LearningPathStatus,
)

if TYPE_CHECKING:
    from app.models.student_profile_model import StudentProfile
    from app.models.learning_path_item_model import LearningPathItem


class LearningPath(Base, BaseModel):
    __tablename__ = "learning_paths"

    __table_args__ = (
        Index(
            "ix_learning_path_student",
            "student_profile_id",
        ),
        Index(
            "ix_learning_path_status",
            "status",
        ),
        Index(
            "ix_learning_path_generated_at",
            "generated_at",
        ),
    )

    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    goal: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    status: Mapped[LearningPathStatus] = mapped_column(
        Enum(LearningPathStatus),
        nullable=False,
        default=LearningPathStatus.ACTIVE,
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
        back_populates="learning_paths",
    )

    items: Mapped[list["LearningPathItem"]] = relationship(
        "LearningPathItem",
        back_populates="learning_path",
        cascade="all, delete-orphan",
        order_by="LearningPathItem.display_order",
    )