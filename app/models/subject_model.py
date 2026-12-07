from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.base_model import BaseModel
if TYPE_CHECKING:
    from app.models.course_model import Course
    from app.models.course_subject_model import CourseSubject
    from app.models.student_interest_subjects import StudentInterestSubject
    from app.models.assessment_model import Assessment
    from app.models.live_class_model import LiveClass
    from app.models.assignment_model import Assignment


class Subject(Base, BaseModel):
    __tablename__ = "subjects"

    name: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False
    )
    description: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )
    
    teachers = relationship(
    "TeacherSubject",
    back_populates="subject",
    cascade="all, delete-orphan"
    )
    
    course_subjects: Mapped[list["CourseSubject"]] = relationship(
    "CourseSubject",
    back_populates="subject",
    cascade="all, delete-orphan",
    )

    interested_students: Mapped[list["StudentInterestSubject"]] = relationship(
    "StudentInterestSubject",
    back_populates="subject",
    cascade="all, delete-orphan",
    )

    assessments = relationship(
        "Assessment",
        back_populates="subject",
        cascade="all, delete-orphan"
    )

    live_classes: Mapped[list["LiveClass"]] = relationship(
    "LiveClass",
    back_populates="subject",
    )

    assignments: Mapped[list["Assignment"]] = relationship(
    "Assignment",
    back_populates="subject",
    )
