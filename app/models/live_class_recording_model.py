
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.live_class_model import LiveClass
    from app.models.live_class_session_model import LiveClassSession
    from app.models.file_attachment_model import FileAttachment


class LiveClassRecordingStatus(StrEnum):
    PROCESSING = "PROCESSING"
    SAVED = "SAVED"
    FAILED = "FAILED"


class LiveClassRecordingTrigger(StrEnum):
    AUTOMATIC = "AUTOMATIC"
    MANUAL = "MANUAL"


class LiveClassRecording(Base, BaseModel):
    __tablename__ = "live_class_recordings"

    __table_args__ = (
        Index("ix_live_class_recording_live_class_id", "live_class_id"),
        Index("ix_live_class_recording_session_id", "live_class_session_id"),
        Index("ix_live_class_recording_status", "status"),
        Index(
            "ix_live_class_recording_provider_recording_id",
            "provider_recording_id",
        ),
    )

    live_class_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("live_classes.id", ondelete="CASCADE"),
        nullable=False,
    )

    live_class_session_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("live_class_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )

    # LiveKit Egress ID
    provider_recording_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    # Links to the existing S3 file metadata record.
    # The recording file itself is uploaded directly by LiveKit Egress.
    file_attachment_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("file_attachments.id", ondelete="SET NULL"),
        nullable=True,
    )

    status: Mapped[LiveClassRecordingStatus] = mapped_column(
        Enum(LiveClassRecordingStatus),
        nullable=False,
        default=LiveClassRecordingStatus.PROCESSING,
    )

    trigger_type: Mapped[LiveClassRecordingTrigger] = mapped_column(
        Enum(LiveClassRecordingTrigger, name="live_class_recording_trigger"),
        nullable=False,
        default=LiveClassRecordingTrigger.MANUAL,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    duration_seconds: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    available_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    students_reached: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    view_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    total_watch_time_seconds: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
    )

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    live_class: Mapped["LiveClass"] = relationship(
        "LiveClass",
        back_populates="recordings",
    )

    live_class_session: Mapped["LiveClassSession | None"] = relationship(
        "LiveClassSession",
    )

    file_attachment: Mapped["FileAttachment | None"] = relationship(
        "FileAttachment",
    )
