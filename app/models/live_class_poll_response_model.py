from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.live_class_poll_model import LiveClassPoll
    from app.models.live_class_poll_option_model import LiveClassPollOption
    from app.models.student_profile_model import StudentProfile


class LiveClassPollResponse(Base, BaseModel):
    __tablename__ = "live_class_poll_responses"

    __table_args__ = (
        # One response per student for each poll
        UniqueConstraint(
            "poll_id",
            "student_profile_id",
            name="uq_live_class_poll_student_response",
        ),

        Index(
            "ix_live_class_poll_response_poll_id",
            "poll_id",
        ),

        Index(
            "ix_live_class_poll_response_option_id",
            "option_id",
        ),

        Index(
            "ix_live_class_poll_response_student_profile_id",
            "student_profile_id",
        ),

        Index(
            "ix_live_class_poll_response_responded_at",
            "responded_at",
        ),
    )

    # --------------------------------
    # Poll
    # --------------------------------
    poll_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "live_class_polls.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    # --------------------------------
    # Selected Option
    # --------------------------------
    option_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "live_class_poll_options.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    # --------------------------------
    # Student
    # --------------------------------
    student_profile_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "student_profiles.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    # --------------------------------
    # Response Time
    # --------------------------------
    responded_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    # --------------------------------
    # Relationships
    # --------------------------------
    poll: Mapped["LiveClassPoll"] = relationship(
        "LiveClassPoll",
    )

    option: Mapped["LiveClassPollOption"] = relationship(
        "LiveClassPollOption",
        back_populates="responses",
    )

    student_profile: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
    )