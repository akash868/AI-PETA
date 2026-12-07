from sqlalchemy import (
    Column,
    String,
    Integer,
    Boolean,
    ForeignKey,
    Text,
    Enum,
)

from sqlalchemy.orm import relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.core.enums import LectureContentType


class CourseBuilderLecture(Base, BaseModel):
    __tablename__ = "course_builder_lectures"

    # ==========================================================
    # Relationships
    # ==========================================================

    section_id = Column(
        String(36),
        ForeignKey(
            "course_builder_sections.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    # ==========================================================
    # Lecture Details
    # ==========================================================

    lecture_title = Column(
        String(255),
        nullable=False,
    )

    lecture_description = Column(
        Text,
        nullable=True,
    )

    lecture_type = Column(
        Enum(LectureContentType),
        nullable=False,
    )

    display_order = Column(
        Integer,
        default=1,
    ) 

    duration_seconds = Column(
        Integer,
        default=0,
    )

    # ==========================================================
    # Settings
    # ==========================================================

    is_preview = Column(
        Boolean,
        default=False,
    )

    is_published = Column(
        Boolean,
        default=False,
    )

    # ==========================================================
    # Relationships
    # ==========================================================

    section = relationship(
        "CourseBuilderSection",
        back_populates="lectures",
    )

    content = relationship(
    "CourseBuilderLectureContent",
    back_populates="lecture",
    uselist=False,
    cascade="all, delete-orphan",
    )