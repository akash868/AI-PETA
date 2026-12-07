from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text,JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.assignment_recipient_model import AssignmentRecipient
    from app.models.user_model import User
    from app.models.assignment_resource_model import AssignmentResource
    from app.models.assignment_submission_model import AssignmentSubmission


class AssignmentStatus(StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    CLOSED = "CLOSED"


class Assignment(Base, BaseModel):
    __tablename__ = "assignments"

    created_by: Mapped[str] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    course_id: Mapped[str | None] = mapped_column(
        ForeignKey("courses.id"),
        nullable=False,
        index=True,
    )

    subject_id: Mapped[str] = mapped_column(
        ForeignKey("subjects.id"),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    instructions: Mapped[list[str] | None] = mapped_column(
    JSON,
    nullable=True,
    )


    due_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=True,
    )

    status: Mapped[AssignmentStatus] = mapped_column(
        Enum(AssignmentStatus),
        nullable=False,
        default=AssignmentStatus.DRAFT,
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    resources: Mapped[list["AssignmentResource"]] = relationship(
        "AssignmentResource",
        back_populates="assignment",
        cascade="all, delete-orphan",
    )

    creator: Mapped["User"] = relationship(
        "User",
        foreign_keys=[created_by],
        viewonly=True,
    )

    recipients: Mapped[list["AssignmentRecipient"]] = relationship(
        "AssignmentRecipient",
        back_populates="assignment",
        cascade="all, delete-orphan",
    )

    submissions: Mapped[list["AssignmentSubmission"]] = relationship(
        "AssignmentSubmission",
        back_populates="assignment",
        cascade="all, delete-orphan",
    )

    course = relationship(
        "Course",
        back_populates="assignments",
    )

    creator = relationship(
        "User",
        foreign_keys=[created_by],
    )

    subject = relationship(
    "Subject",
    back_populates="assignments",
    )