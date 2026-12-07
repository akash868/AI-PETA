from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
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


if TYPE_CHECKING:
    from app.models.live_class_model import LiveClass
    from app.models.user_model import User
    from app.models.live_class_poll_option_model import LiveClassPollOption


class LiveClassPollStatus(StrEnum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    CLOSED = "CLOSED"


class LiveClassPoll(Base, BaseModel):
    __tablename__ = "live_class_polls"

    __table_args__ = (
        Index(
            "ix_live_class_poll_live_class_id",
            "live_class_id",
        ),

        Index(
            "ix_live_class_poll_created_by",
            "created_by",
        ),

        Index(
            "ix_live_class_poll_status",
            "status",
        ),

        Index(
            "ix_live_class_poll_started_at",
            "started_at",
        ),
    )

    # --------------------------------
    # Live Class
    # --------------------------------
    live_class_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "live_classes.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    # --------------------------------
    # Poll Creator
    # --------------------------------
    created_by: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "users.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    # --------------------------------
    # Poll Question
    # --------------------------------
    question: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # --------------------------------
    # Poll Status
    # --------------------------------
    status: Mapped[LiveClassPollStatus] = mapped_column(
        Enum(LiveClassPollStatus),
        nullable=False,
        default=LiveClassPollStatus.DRAFT,
    )

    # --------------------------------
    # Poll Lifecycle
    # --------------------------------
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    # --------------------------------
    # Relationships
    # --------------------------------
    live_class: Mapped["LiveClass"] = relationship(
        "LiveClass",
        back_populates="polls",
    )

    creator: Mapped["User"] = relationship(
        "User",
    )

    options: Mapped[list["LiveClassPollOption"]] = relationship(
        "LiveClassPollOption",
        back_populates="poll",
        cascade="all, delete-orphan",
    )