from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.core.enums import CourseBuilderStep

if TYPE_CHECKING:
    from app.models.course_builder_model import CourseBuilder


class CourseBuilderStepProgress(Base, BaseModel):
    __tablename__ = "course_builder_step_progress"

    __table_args__ = (
        UniqueConstraint(
            "course_builder_id",
            "step",
            name="uq_course_builder_step_progress",
        ),
    )

    course_builder_id = mapped_column(
        String(36),
        ForeignKey("course_builders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    step = mapped_column(
        Enum(CourseBuilderStep),
        nullable=False,
    )

    is_completed = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    completed_at = mapped_column(
        DateTime,
        nullable=True,
    )

    course_builder = relationship(
        "CourseBuilder",
        back_populates="step_progress_records",
    )