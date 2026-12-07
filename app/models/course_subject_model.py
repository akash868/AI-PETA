from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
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
    from app.models.subject_model import Subject

class CourseSubject(
    Base,
    BaseModel
):
    __tablename__ = "course_subjects"
    __table_args__ = (
    UniqueConstraint(
        "course_id",
        "subject_id",
        name="uq_course_subject",
    ),
)

    course_id: Mapped[str] = mapped_column(
        ForeignKey("courses.id"),
        nullable=False,
    )

    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id"),
        nullable=False,
    )
    
    course: Mapped["Course"] = relationship(
    "Course",
    back_populates="course_subjects",
    )

    subject: Mapped["Subject"] = relationship(
        "Subject",
        back_populates="course_subjects",
    )