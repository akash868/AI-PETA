from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.core.enums import AINotificationType

if TYPE_CHECKING:
    from app.models.assignment_model import Assignment
    from app.models.student_profile_model import StudentProfile
    from app.models.ai_recommendation_model import AIRecommendation
    from app.models.live_class_model import LiveClass
    from app.models.user_model import User


class AINotification(Base, BaseModel):
    __tablename__ = "ai_notifications"

    __table_args__ = (
        Index(
            "ix_ai_notification_student",
            "student_profile_id",
        ),
        Index(
            "ix_ai_notification_type",
            "notification_type",
        ),
        Index(
            "ix_ai_notification_is_read",
            "is_read",
        ),
        Index(
            "ix_ai_notification_created_at",
            "created_at",
        ),
        Index(
            "ix_ai_notification_user_id",
            "user_id",
        ),
    )

    # General notification recipient
    # Nullable temporarily for compatibility with existing notification services.
    user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
    )

    # Optional student-specific relationship
    student_profile_id: Mapped[str | None] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=True,
    )

    notification_type: Mapped[AINotificationType] = mapped_column(
        Enum(AINotificationType),
        nullable=False,
    )

    # Set on assignment reminders so the teacher's submissions page can
    # show who was already reminded.
    assignment_id: Mapped[str | None] = mapped_column(
        ForeignKey("assignments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    recommendation_id: Mapped[str | None] = mapped_column(
    ForeignKey("ai_recommendations.id"),
    nullable=True,
    )

    live_class_id: Mapped[str | None] = mapped_column(
    ForeignKey(
        "live_classes.id",
        ondelete="SET NULL",
    ),
    nullable=True,
    index=True,
    )

    # Exact in-app page this notification opens, set server-side at creation
    # (see resolve_target_route). Null on rows created before it existed.
    target_route: Mapped[str | None] = mapped_column(
        String(512),
        nullable=True,
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    is_read: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    read_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    user: Mapped["User | None"] = relationship(
    "User",
    back_populates="notifications",
    )

    student_profile: Mapped["StudentProfile | None"] = relationship(
        "StudentProfile",
        back_populates="ai_notifications",
    )

    recommendation: Mapped["AIRecommendation | None"] = relationship(
    "AIRecommendation",
    back_populates="notifications",
    )

    assignment: Mapped["Assignment | None"] = relationship(
        "Assignment",
        viewonly=True,
    )

    @property
    def notification_metadata(self) -> dict | None:
        """Assignment details shown on the student's notification card."""
        assignment = self.assignment

        if assignment is None:
            return None

        return {
            "assignment_id": str(assignment.id),
            "due_at": assignment.due_at,
            "from": (
                assignment.creator.full_name
                if assignment.creator
                else None
            ),
        }
