from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.assignment_model import Assignment
    from app.models.group_model import Group
    from app.models.student_profile_model import StudentProfile


class AssignmentRecipient(Base, BaseModel):
    __tablename__ = "assignment_recipients"

    assignment_id: Mapped[str] = mapped_column(
        ForeignKey("assignments.id"),
        nullable=False,
        index=True,
    )

    student_profile_id: Mapped[str | None] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=True,
        index=True,
    )

    group_id: Mapped[str | None] = mapped_column(
        ForeignKey("groups.id"),
        nullable=True,
        index=True,
    )

    assigned_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    assignment: Mapped["Assignment"] = relationship(
        "Assignment",
        back_populates="recipients",
    )

    student_profile: Mapped["StudentProfile | None"] = relationship(
        "StudentProfile",
    )

    group: Mapped["Group | None"] = relationship(
        "Group",
    )

    __table_args__ = (
        CheckConstraint(
            "student_profile_id IS NOT NULL OR group_id IS NOT NULL",
            name="ck_assignment_recipient_target",
        ),
    )