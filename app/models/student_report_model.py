from datetime import date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.student_profile_model import StudentProfile
    from app.models.file_attachment_model import FileAttachment


class StudentReportType(StrEnum):
    LEARNING_PROGRESS = "LEARNING_PROGRESS"
    PERFORMANCE = "PERFORMANCE"
    ATTENDANCE = "ATTENDANCE"
    ASSIGNMENT = "ASSIGNMENT"


class StudentReportStatus(StrEnum):
    GENERATING = "GENERATING"
    READY = "READY"
    FAILED = "FAILED"


class StudentReport(Base, BaseModel):
    __tablename__ = "student_reports"

    __table_args__ = (
        CheckConstraint(
            "period_end >= period_start",
            name="ck_student_report_period",
        ),
        Index(
            "ix_student_report_student_generated",
            "student_profile_id",
            "generated_at",
        ),
        Index(
            "ix_student_report_type_status",
            "report_type",
            "status",
        ),
    )

    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    report_type: Mapped[StudentReportType] = mapped_column(
        Enum(StudentReportType),
        nullable=False,
    )

    # Exact date range represented by the report.
    period_start: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    period_end: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    # Display label such as "September" or "Term 1".
    period_label: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    generated_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    status: Mapped[StudentReportStatus] = mapped_column(
        Enum(StudentReportStatus),
        nullable=False,
        default=StudentReportStatus.GENERATING,
    )

    # The generated PDF is stored through the existing FileAttachment entity.
    file_attachment_id: Mapped[str | None] = mapped_column(
        ForeignKey("file_attachments.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )

    student_profile: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
        back_populates="reports",
    )

    file_attachment: Mapped["FileAttachment | None"] = relationship(
        "FileAttachment",
        back_populates="student_report",
        uselist=False,
    )
