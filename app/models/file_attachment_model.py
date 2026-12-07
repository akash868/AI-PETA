from __future__ import annotations

from enum import Enum as PyEnum
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, Enum, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.course_model import Course
    from app.models.coursemodule_model import CourseModule
    from app.models.lesson_model import Lesson
    from app.models.student_profile_model import StudentProfile
    from app.models.user_model import User
    from app.models.student_report_model import StudentReport


class FileAttachmentScope(str, PyEnum):
    PROFILE_PHOTO = "profile_photo"
    COURSE_THUMBNAIL = "course_thumbnail"
    COURSE_RESOURCE = "course_resource"
    MODULE_RESOURCE = "module_resource"
    LESSON_FILE = "lesson_file"
    ASSESSMENT_ATTACHMENT = "assessment_attachment"
    ASSESSMENT_SUBMISSION = "assessment_submission"
    QUIZ_ATTACHMENT = "quiz_attachment"
    CERTIFICATE = "certificate"
    LIVE_CLASS_RECORDING = "live_class_recording"
    STUDENT_REPORT = "student_report"


class UploadedFileType(str, PyEnum):
    VIDEO = "video"
    DOCUMENT = "document"
    IMAGE = "image"
    AUDIO = "audio"


class FileAttachment(Base, BaseModel):
    __tablename__ = "file_attachments"

    __table_args__ = (
        UniqueConstraint(
            "s3_key",
            name="uq_file_attachment_s3_key",
        ),

        Index(
            "ix_file_attachment_course_id",
            "course_id",
        ),

        Index(
            "ix_file_attachment_module_id",
            "module_id",
        ),

        Index(
            "ix_file_attachment_lesson_id",
            "lesson_id",
        ),

        Index(
            "ix_file_attachment_student_profile_id",
            "student_profile_id",
        ),

        Index(
            "ix_file_attachment_uploaded_by",
            "uploaded_by",
        ),

        Index(
            "ix_file_attachment_scope",
            "scope",
        ),

        Index(
            "ix_file_attachment_owner_id",
            "owner_id",
        ),

        Index(
            "ix_file_attachment_scope_owner",
            "scope",
            "owner_id",
        ),

        Index(
            "ix_file_attachment_lesson_type",
            "lesson_id",
            "file_type",
        ),
    )

    scope: Mapped[FileAttachmentScope] = mapped_column(
        Enum(FileAttachmentScope),
        nullable=False,
    )
    owner_id: Mapped[str] = mapped_column(String(36), nullable=False)

    course_id: Mapped[str | None] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=True,
    )
    module_id: Mapped[str | None] = mapped_column(
        ForeignKey("course_modules.id", ondelete="CASCADE"),
        nullable=True,
    )
    lesson_id: Mapped[str | None] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"),
        nullable=True,
    )
    student_profile_id: Mapped[str | None] = mapped_column(
        ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=True,
    )
    uploaded_by: Mapped[str] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
    )

    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    original_file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[UploadedFileType] = mapped_column(
        Enum(UploadedFileType),
        nullable=False,
    )
    mime_type: Mapped[str] = mapped_column(String(150), nullable=False)
    s3_bucket: Mapped[str] = mapped_column(String(255), nullable=False)
    s3_key: Mapped[str] = mapped_column(String(768), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    course: Mapped["Course | None"] = relationship(
        "Course",
        back_populates="file_attachments",
    )
    module: Mapped["CourseModule | None"] = relationship(
        "CourseModule",
        back_populates="file_attachments",
    )
    lesson: Mapped["Lesson | None"] = relationship(
        "Lesson",
        back_populates="file_attachments",
    )
    student_profile: Mapped["StudentProfile | None"] = relationship(
        "StudentProfile",
        back_populates="file_attachments",
    )
    uploader: Mapped["User"] = relationship(
        "User",
        back_populates="uploaded_file_attachments",
    )

    student_report: Mapped["StudentReport | None"] = relationship(
    "StudentReport",
    back_populates="file_attachment",
    uselist=False,
    )
