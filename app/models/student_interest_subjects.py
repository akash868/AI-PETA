from typing import TYPE_CHECKING

from sqlalchemy import (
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
    from app.models.student_profile_model import StudentProfile
    from app.models.subject_model import Subject


class StudentInterestSubject(
    Base,
    BaseModel,
):
    __tablename__ = "student_interest_subjects"

    __table_args__ = (
        UniqueConstraint(
            "student_profile_id",
            "subject_id",
            name="uq_student_interest_subject",
        ),
    )

    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
    )

    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id"),
        nullable=False,
    )

    student: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
        back_populates="interest_subjects",
    )

    subject: Mapped["Subject"] = relationship(
        "Subject",
        back_populates="interested_students",
    )