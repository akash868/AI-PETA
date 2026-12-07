from datetime import datetime
from enum import Enum as PyEnum
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.student_profile_model import StudentProfile


class VideoProcessingStatus(str, PyEnum):
    UPLOADING = "UPLOADING"
    UPLOADED = "UPLOADED"
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class StudentVideoUpload(Base, BaseModel):
    __tablename__ = "student_video_uploads"

    __table_args__ = (
        Index("ix_student_video_upload_student", "student_profile_id"),
        Index("ix_student_video_upload_status", "status"),
    )

    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )

    original_file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(20), default="s3", nullable=False)
    s3_bucket: Mapped[str | None] = mapped_column(String(255), nullable=True)
    s3_object_key: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)

    status: Mapped[VideoProcessingStatus] = mapped_column(
        Enum(VideoProcessingStatus),
        default=VideoProcessingStatus.PENDING,
        nullable=False,
    )
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    transcript_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    student_profile: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
        back_populates="video_uploads",
    )
