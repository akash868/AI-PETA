from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.assignment_evaluation_model import AssignmentEvaluation
    from app.models.assignment_model import Assignment
    from app.models.assignment_submission_file_model import AssignmentSubmissionFile
    from app.models.student_profile_model import StudentProfile


class AssignmentSubmissionStatus(StrEnum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    LATE = "LATE"
    EVALUATING = "EVALUATING"
    EVALUATED = "EVALUATED"


class AssignmentSubmission(Base, BaseModel):
    __tablename__ = "assignment_submissions"

    assignment_id: Mapped[str] = mapped_column(
        ForeignKey("assignments.id"),
        nullable=False,
        index=True,
    )

    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
        index=True,
    )

    status: Mapped[AssignmentSubmissionStatus] = mapped_column(
        Enum(AssignmentSubmissionStatus),
        nullable=False,
        default=AssignmentSubmissionStatus.DRAFT,
    )

    submission_comment: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    is_late: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    assignment: Mapped["Assignment"] = relationship(
        "Assignment",
        back_populates="submissions",
    )

    student_profile: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
    )

    files: Mapped[list["AssignmentSubmissionFile"]] = relationship(
        "AssignmentSubmissionFile",
        back_populates="submission",
        cascade="all, delete-orphan",
    )

    evaluations: Mapped[list["AssignmentEvaluation"]] = relationship(
        "AssignmentEvaluation",
        back_populates="submission",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint(
            "assignment_id",
            "student_profile_id",
            name="uq_assignment_student_submission",
        ),
    )