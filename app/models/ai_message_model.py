from enum import Enum as PyEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Enum,
    ForeignKey,
    Integer,
    Text,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.ai_conversation_model import AIConversation


class MessageSender(
    str,
    PyEnum
):
    STUDENT = "STUDENT"
    AI = "AI"


class AIMessage(
    Base,
    BaseModel
):
    __tablename__ = "ai_messages"

    __table_args__ = (
        Index(
        "ix_ai_message_conversation",
        "conversation_id",
        ),
        UniqueConstraint(
            "conversation_id",
            "sequence_number",
            name="uq_ai_message_conversation_sequence",
        ),
    )

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("ai_conversations.id"),
        nullable=False,
    )

    sender_type: Mapped[MessageSender] = mapped_column(
        Enum(MessageSender),
        nullable=False,
    )

    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    sequence_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    token_count: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    response_time_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    # Relationships

    conversation: Mapped["AIConversation"] = relationship(
        "AIConversation",
        back_populates="messages",
    )
    