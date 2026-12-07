from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.live_class_participant_model import LiveClassParticipant
    from app.models.live_class_session_model import LiveClassSession


class ParticipantConnectionStatus(StrEnum):
    ACTIVE = "ACTIVE"
    LEFT = "LEFT"
    DISCONNECTED = "DISCONNECTED"


class LiveClassParticipantSession(Base, BaseModel):
    __tablename__ = "live_class_participant_sessions"

    __table_args__ = (
        Index(
            "ix_lc_participant_session_participant",
            "participant_id",
        ),
        Index(
            "ix_lc_participant_session_status",
            "status",
        ),
        Index(
            "ix_lc_participant_session_joined_at",
            "joined_at",
        ),
    )

    # The student's participant record for this class
    participant_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "live_class_participants.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    # The actual meeting instance
    live_class_session_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey(
            "live_class_sessions.id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )

    status: Mapped[ParticipantConnectionStatus] = mapped_column(
        Enum(ParticipantConnectionStatus),
        nullable=False,
        default=ParticipantConnectionStatus.ACTIVE,
    )

    joined_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    left_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    duration_seconds: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    participant: Mapped["LiveClassParticipant"] = relationship(
        "LiveClassParticipant",
        back_populates="connection_sessions",
    )

    live_class_session: Mapped["LiveClassSession | None"] = relationship(
        "LiveClassSession",
    )