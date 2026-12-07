from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.assessment_model import Assessment
    from app.models.assessment_answer_model import AssessmentAnswer
    from app.models.assessment_result_model import AssessmentResult
    from app.models.assessment_topic_performance_model import (
        AssessmentTopicPerformance,
    )
    from app.models.student_profile_model import StudentProfile


class AssessmentSubmissionStatus(StrEnum):
    IN_PROGRESS = "IN_PROGRESS"
    SUBMITTED = "SUBMITTED"
    EVALUATING = "EVALUATING"
    GRADED = "GRADED"
    FAILED = "FAILED"
    AUTO_SUBMITTED = "AUTO_SUBMITTED"
    LATE_SUBMITTED = "LATE_SUBMITTED"


class AssessmentSubmission(Base, BaseModel):
    __tablename__ = "assessment_submissions"

    __table_args__ = (
        UniqueConstraint(
            "assessment_id",
            "student_profile_id",
            "attempt_number",
            name="uq_assessment_student_attempt",
        ),
    )

    assessment_id: Mapped[str] = mapped_column(
        ForeignKey("assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
        index=True,
    )

    attempt_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    submission_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    file_url: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    code: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    status: Mapped[AssessmentSubmissionStatus] = mapped_column(
        Enum(AssessmentSubmissionStatus),
        nullable=False,
        default=AssessmentSubmissionStatus.IN_PROGRESS,
    )

    marks_obtained: Mapped[float | None] = mapped_column(
        Numeric(10, 2),
        nullable=True,
    )

    feedback: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    graded_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    assessment: Mapped["Assessment"] = relationship(
        "Assessment",
        back_populates="submissions",
    )

    answers: Mapped[list["AssessmentAnswer"]] = relationship(
        "AssessmentAnswer",
        back_populates="submission",
        cascade="all, delete-orphan",
    )

    result: Mapped["AssessmentResult | None"] = relationship(
        "AssessmentResult",
        back_populates="submission",
        uselist=False,
        cascade="all, delete-orphan",
    )

    topic_performances: Mapped[
        list["AssessmentTopicPerformance"]
    ] = relationship(
        "AssessmentTopicPerformance",
        back_populates="submission",
        cascade="all, delete-orphan",
    )

    student = relationship(
    "StudentProfile",
    back_populates="assessment_submissions"
    )