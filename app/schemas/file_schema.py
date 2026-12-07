from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from app.models.file_attachment_model import FileAttachmentScope, UploadedFileType


class FileMetadataResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    scope: FileAttachmentScope
    owner_id: str
    course_id: str | None = None
    module_id: str | None = None
    lesson_id: str | None = None
    student_profile_id: str | None = None
    file_name: str
    original_file_name: str
    file_type: UploadedFileType
    mime_type: str
    file_size: int
    s3_key: str
    display_order: int


class MultipleFileUploadResponse(BaseModel):
    lesson_id: str | None = None
    files: list[FileMetadataResponse]


class LessonFilesByTypeResponse(BaseModel):
    lesson_id: str
    files: dict[str, list[FileMetadataResponse]]


class PresignedUrlResponse(BaseModel):
    file_id: str
    url: str
    expires_in: int


class PresignedUploadUrlResponse(BaseModel):
    s3_key: str
    url: str
    expires_in: int
    file_name: str
    file_type: UploadedFileType
    mime_type: str
