
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.live_class_model import LiveClass


class LiveClassSessionStatus(StrEnum):
    CREATED = "CREATED"
    READY = "READY"
    LIVE = "LIVE"
    ENDED = "ENDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class LiveClassSession(Base, BaseModel):
    __tablename__ = "live_class_sessions"

    __table_args__ = (
        Index(
            "ix_live_class_session_live_class_id",
            "live_class_id",
        ),
        Index(
            "ix_live_class_session_status",
            "status",
        ),
        Index(
            "ix_live_class_session_provider_session_id",
            "provider_session_id",
        ),
    )

    live_class_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("live_classes.id", ondelete="CASCADE"),
        nullable=False,
    )

    provider_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    provider_session_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    provider_room_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        unique=True,
    )

    join_url: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    host_url: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    provider_metadata: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    status: Mapped[LiveClassSessionStatus] = mapped_column(
        Enum(LiveClassSessionStatus),
        nullable=False,
        default=LiveClassSessionStatus.CREATED,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    live_class: Mapped["LiveClass"] = relationship(
        "LiveClass",
        back_populates="sessions",
    )