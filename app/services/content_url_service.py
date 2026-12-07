from __future__ import annotations

from urllib.parse import urlparse

from app.core.config import settings
from app.services.s3_service import S3Service, S3StorageError

S3_CONTENT_URL_SCHEME = "s3"


def build_s3_content_url(bucket: str, object_key: str) -> str:
    return f"{S3_CONTENT_URL_SCHEME}://{bucket}/{object_key.lstrip('/')}"


def parse_s3_content_url(content_url: str | None) -> tuple[str, str] | None:
    if not content_url:
        return None

    parsed = urlparse(content_url)
    if parsed.scheme != S3_CONTENT_URL_SCHEME or not parsed.netloc:
        return None

    object_key = parsed.path.lstrip("/")
    if not object_key:
        return None

    return parsed.netloc, object_key


def resolve_secure_content_url(content_url: str | None) -> str | None:
    s3_location = parse_s3_content_url(content_url)
    if s3_location is None:
        return content_url

    bucket, object_key = s3_location
    try:
        return S3Service(bucket_name=bucket).generate_presigned_url(
            object_key,
            expires_in=settings.S3_PRESIGNED_URL_EXPIRY,
        )
    except S3StorageError:
        return None
