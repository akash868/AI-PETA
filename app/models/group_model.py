from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.group_member_model import GroupMember
    from app.models.course_model import Course
    from app.models.group_schedule_model import GroupSchedule


class Group(Base, BaseModel):
    __tablename__ = "groups"

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    course_id: Mapped[str | None] = mapped_column(
        ForeignKey("courses.id"),
        nullable=True,
        index=True,
    )

    created_by: Mapped[str] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
    )

    # Allows class details to access its course and, through the existing
    # Course.course_subjects relationship, all subjects mapped to that course.
    course: Mapped["Course | None"] = relationship("Course")

    members: Mapped[list["GroupMember"]] = relationship(
        "GroupMember",
        back_populates="group",
        cascade="all, delete-orphan",
    )

    schedules: Mapped[list["GroupSchedule"]] = relationship(
    "GroupSchedule",
    back_populates="group",
    cascade="all, delete-orphan",
    )                           
