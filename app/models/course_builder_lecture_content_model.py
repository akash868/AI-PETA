from sqlalchemy import (
    Boolean,
    Column,
    ForeignKey,
    Integer,
    String,
    Text,
)

from sqlalchemy.orm import relationship

from app.core.base_model import BaseModel
from app.core.database import Base

class CourseBuilderLectureContent(Base, BaseModel):
    __tablename__ = "course_builder_lecture_contents"

    # ==========================================================
    # Relationships
    # ==========================================================

    lecture_id = Column(
        String(36),
        ForeignKey(
            "course_builder_lectures.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    # ==========================================================
    # Content
    # ==========================================================

    content_url = Column(
        String(500),
        nullable=True,
    )

    text_content = Column(
        Text,
        nullable=True,
    )

    original_file_name = Column(
        String(255),
        nullable=True,
    )

    file_size = Column(
        Integer,
        nullable=True,
    )

    mime_type = Column(
        String(150),
        nullable=True,
    )

    page_count = Column(
        Integer,
        nullable=True,
    )

    duration_seconds = Column(
        Integer,
        default=0,
    )

    thumbnail_url = Column(
        String(500),
        nullable=True,
    )

    is_downloadable = Column(
        Boolean,
        default=True,
    )

    # ==========================================================
    # Relationships
    # ==========================================================

    lecture = relationship(
        "CourseBuilderLecture",
        back_populates="content",
    )