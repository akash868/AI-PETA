from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.course_model import Course
    from app.models.course_builder_model import CourseBuilder


class CourseCategory(
    Base,
    BaseModel
):
    __tablename__ = "course_categories"

    name: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    courses: Mapped[list["Course"]] = relationship(
        "Course",
        back_populates="category",
    )
    
    course_builders: Mapped[list["CourseBuilder"]] = relationship(
        "CourseBuilder",
        back_populates="category",
    )