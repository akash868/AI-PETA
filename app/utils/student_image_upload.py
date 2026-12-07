from pathlib import Path
from io import BytesIO
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status

from app.core.config import BASE_DIR
from app.services.content_url_service import build_s3_content_url, parse_s3_content_url
from app.services.s3_service import S3Service, S3StorageError

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png"}
MAX_IMAGE_SIZE = 5 * 1024 * 1024
UPLOAD_DIR = BASE_DIR / "uploads" / "student_profiles"


def validate_image_file(file: UploadFile, content: bytes):
    if not file:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be provided.",
        )

    if not file.filename or not file.filename.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File name cannot be empty.",
        )

    extension = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file extension.",
        )

    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image content type.",
        )

    if len(content) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File size cannot exceed 5 MB.",
        )

    if extension in {"jpg", "jpeg"} and not content.startswith(b"\xff\xd8\xff"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JPEG file.",
        )

    if extension == "png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PNG file.",
        )

    return extension


def save_student_profile_image(file: UploadFile, user_id: int) -> str:
    content = file.file.read()
    extension = validate_image_file(file, content)

    stored_filename = f"student_{user_id}_{uuid4().hex}.{extension}"
    object_key = S3Service.build_s3_key(
        "profiles",
        "students",
        str(user_id),
        "profile",
        stored_filename,
    )
    try:
        s3 = S3Service()
        s3.upload_fileobj(
            BytesIO(content),
            object_key=object_key,
            content_type=file.content_type,
        )
    except S3StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to upload profile image to secure storage.",
        ) from exc

    return build_s3_content_url(s3.bucket_name, object_key)


def delete_file_if_exists(file_url: str | None):
    if not file_url:
        return

    s3_location = parse_s3_content_url(file_url)
    if s3_location:
        bucket, object_key = s3_location
        try:
            S3Service(bucket_name=bucket).delete_file(object_key)
        except S3StorageError:
            pass
        return

    file_path = (BASE_DIR / file_url.lstrip("/")).resolve()

    if file_path.exists() and file_path.is_file():
        file_path.unlink()
