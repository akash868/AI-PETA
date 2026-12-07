from typing import TYPE_CHECKING

from sqlalchemy import (
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from app.core.base_model import BaseModel
from app.core.database import Base
if TYPE_CHECKING:
    from app.models.course_model import Course
    from app.models.lesson_model import Lesson
    from app.models.learning_activity_model import LearningActivity
    from app.models.module_topic_mapping_model import ModuleTopic
    from app.models.file_attachment_model import FileAttachment

class CourseModule(
    Base,
    BaseModel
):
    __tablename__ = "course_modules"

    course_id: Mapped[str] = mapped_column(
        ForeignKey("courses.id"),
        nullable=False,
    )

    module_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    display_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # Relationships

    course: Mapped["Course"] = relationship(
        "Course",
        back_populates="modules",
    )

    lessons: Mapped[list["Lesson"]] = relationship(
        "Lesson",
        back_populates="module",
        cascade="all, delete-orphan",
    )

    learning_activities: Mapped[list["LearningActivity"]] = relationship(
    "LearningActivity",
    back_populates="module",
    )

    module_topics: Mapped[list["ModuleTopic"]] = relationship(
        "ModuleTopic",
        back_populates="module",
    )

    file_attachments: Mapped[list["FileAttachment"]] = relationship(
        "FileAttachment",
        back_populates="module",
        cascade="all, delete-orphan",
    )
