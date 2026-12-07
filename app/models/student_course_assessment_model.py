from typing import TYPE_CHECKING
from enum import Enum as PyEnum

from sqlalchemy import (
    Enum,
    ForeignKey,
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
    from app.models.student_profile_model import StudentProfile
    from app.models.user_model import User

class EnrollmentStatus(
    str,
    PyEnum,
):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    DROPPED = "DROPPED"    


class StudentCourseAssessment(
    Base,
    BaseModel
):
    # Course-to-student assignment table; it was never renamed in the database.
    __tablename__ = "student_course_assignments"

    __table_args__ = (
        UniqueConstraint(
            "student_profile_id",
            "course_id",
            name="uq_student_course_assignment",
        ),
    )

    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
    )

    course_id: Mapped[str] = mapped_column(
        ForeignKey("courses.id"),
        nullable=False,
    )

    assigned_by: Mapped[str] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
    )

    enrollment_status: Mapped[EnrollmentStatus] = mapped_column(
    Enum(EnrollmentStatus),
    nullable=False,
    default=EnrollmentStatus.ACTIVE,
    )

    # Relationships

    student: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
        back_populates="course_assessments",
    )

    course: Mapped["Course"] = relationship(
        "Course",
        back_populates="student_assessments",
    )

    assigned_user: Mapped["User"] = relationship(
        "User",
        foreign_keys=[assigned_by],
    )