from sqlalchemy import (
    Column,
    String,
    Integer,
    ForeignKey,
)

from sqlalchemy.orm import relationship

from app.core.base_model import BaseModel
from app.core.database import Base


class CourseBuilderSection(Base, BaseModel):
    __tablename__ = "course_builder_sections"

    # ==========================================================
    # Relationships
    # ==========================================================

    course_builder_id = Column(
        String(36),
        ForeignKey(
            "course_builders.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    # ==========================================================
    # Section Details
    # ==========================================================

    section_title = Column(
        String(255),
        nullable=False,
    )

    section_description = Column(
        String(500),
        nullable=True,
    )

    display_order = Column(
        Integer,
        default=1,
    )

    # ==========================================================
    # Relationships
    # ==========================================================

    course_builder = relationship(
        "CourseBuilder",
        back_populates="sections",
    )

    lectures = relationship(
        "CourseBuilderLecture",
        back_populates="section",
        cascade="all, delete-orphan",
    )