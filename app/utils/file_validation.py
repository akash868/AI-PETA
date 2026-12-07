from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.core.config import settings


@dataclass(frozen=True)
class ValidatedUpload:
    original_file_name: str
    extension: str
    file_type: str
    mime_type: str
    file_size: int


ALLOWED_FILE_TYPES: dict[str, dict[str, set[str]]] = {
    "video": {
        ".mp4": {"video/mp4"},
        ".mov": {"video/quicktime"},
        ".webm": {"video/webm"},
    },
    "document": {
        ".pdf": {"application/pdf"},
        ".doc": {"application/msword"},
        ".docx": {
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        },
        ".ppt": {"application/vnd.ms-powerpoint"},
        ".pptx": {
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        },
        ".txt": {"text/plain"},
    },
    "image": {
        ".jpg": {"image/jpeg"},
        ".jpeg": {"image/jpeg"},
        ".png": {"image/png"},
        ".webp": {"image/webp"},
    },
    "audio": {
        ".mp3": {"audio/mpeg", "audio/mp3"},
        ".wav": {"audio/wav", "audio/x-wav"},
        ".m4a": {"audio/mp4", "audio/x-m4a"},
    },
}

MAX_SIZE_BY_TYPE = {
    "video": settings.VIDEO_MAX_SIZE_MB * 1024 * 1024,
    "document": settings.DOCUMENT_MAX_SIZE_MB * 1024 * 1024,
    "image": settings.IMAGE_MAX_SIZE_MB * 1024 * 1024,
    "audio": settings.AUDIO_MAX_SIZE_MB * 1024 * 1024,
}


def _get_size(file: UploadFile) -> int:
    file.file.seek(0, 2)
    size = file.file.tell()
    file.file.seek(0)
    return size


def _detect_type(extension: str) -> str | None:
    for file_type, extension_rules in ALLOWED_FILE_TYPES.items():
        if extension in extension_rules:
            return file_type
    return None


def validate_upload_file(
    file: UploadFile,
    allowed_types: set[str] | None = None,
) -> ValidatedUpload:
    original_file_name = Path(file.filename or "").name
    extension = Path(original_file_name).suffix.lower()
    mime_type = (file.content_type or "").lower()

    if not original_file_name or not extension:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must include a valid filename and extension.",
        )

    file_type = _detect_type(extension)
    if file_type is None or (allowed_types and file_type not in allowed_types):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file extension.",
        )

    allowed_mime_types = ALLOWED_FILE_TYPES[file_type][extension]
    if mime_type not in allowed_mime_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid MIME type for uploaded file.",
        )

    file_size = _get_size(file)
    if file_size <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if file_size > MAX_SIZE_BY_TYPE[file_type]:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"{file_type.title()} file is too large.",
        )

    return ValidatedUpload(
        original_file_name=original_file_name,
        extension=extension,
        file_type=file_type,
        mime_type=mime_type,
        file_size=file_size,
    )
