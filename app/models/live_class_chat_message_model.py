from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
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


class LiveClassChatMessage(Base, BaseModel):
    __tablename__ = "live_class_chat_messages"

    __table_args__ = (
        Index(
            "ix_live_class_chat_live_class_id",
            "live_class_id",
        ),

        Index(
            "ix_live_class_chat_sender_user_id",
            "sender_user_id",
        ),

        Index(
            "ix_live_class_chat_sent_at",
            "sent_at",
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
    # Message Sender
    # --------------------------------
    sender_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "users.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    # --------------------------------
    # Message Content
    # --------------------------------
    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # --------------------------------
    # Message Timestamp
    # --------------------------------
    sent_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    # --------------------------------
    # Message Visibility
    # --------------------------------
    is_deleted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    # --------------------------------
    # Relationships
    # --------------------------------
    live_class: Mapped["LiveClass"] = relationship(
        "LiveClass",
        back_populates="chat_messages",
    )

    sender: Mapped["User"] = relationship(
        "User",
    )