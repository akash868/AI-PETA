from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.group_model import Group
    from app.models.student_profile_model import StudentProfile


class GroupMember(Base, BaseModel):
    __tablename__ = "group_members"

    group_id: Mapped[str] = mapped_column(
        ForeignKey("groups.id"),
        nullable=False,
        index=True,
    )

    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
        index=True,
    )

    joined_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
    )

    group: Mapped["Group"] = relationship(
        "Group",
        back_populates="members",
    )

    student_profile: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
    )

    __table_args__ = (
        UniqueConstraint(
            "group_id",
            "student_profile_id",
            name="uq_group_member",
        ),
    )