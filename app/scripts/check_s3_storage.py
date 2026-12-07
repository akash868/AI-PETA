from __future__ import annotations

import sys
import uuid
from io import BytesIO

from app.core.config import settings
from app.services.s3_service import S3ConfigError, S3Service, S3StorageError


def _status(value: str | None) -> str:
    return "set" if value else "missing"


def main() -> int:
    print("S3 storage configuration")
    print(f"AWS_ACCESS_KEY_ID: {_status(settings.AWS_ACCESS_KEY_ID)}")
    print(f"AWS_SECRET_ACCESS_KEY: {_status(settings.AWS_SECRET_ACCESS_KEY)}")
    print(f"AWS_SESSION_TOKEN: {_status(settings.AWS_SESSION_TOKEN)}")
    print(f"AWS_REGION: {_status(settings.AWS_REGION)}")
    print(f"AWS_S3_BUCKET_NAME: {_status(settings.AWS_S3_BUCKET_NAME)}")
    print(f"SECRET_NAME: {_status(settings.SECRET_NAME)}")

    has_direct_credentials = bool(
        settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY
    )
    has_partial_direct_credentials = bool(
        settings.AWS_ACCESS_KEY_ID or settings.AWS_SECRET_ACCESS_KEY
    ) and not has_direct_credentials
    if has_partial_direct_credentials:
        print("FAILED: AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY must be set together.")
        return 1
    if not has_direct_credentials and not settings.SECRET_NAME:
        print(
            "FAILED: Configure AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY or SECRET_NAME."
        )
        return 1

    object_key = f"storage-health-check/{uuid.uuid4().hex}/sample.pdf"
    s3 = S3Service()

    try:
        s3.upload_fileobj(BytesIO(b"%PDF-1.4\n%%EOF\n"), object_key, "application/pdf")
        print(f"Upload OK: s3://{s3.bucket_name}/{object_key}")
    except S3ConfigError as exc:
        print(f"FAILED loading S3 configuration: {exc}")
        print("Check the direct AWS credentials or the Secrets Manager configuration.")
        return 1
    except S3StorageError as exc:
        print(f"FAILED uploading to S3: {exc}")
        print("Check the credentials inside the secret can write to the S3 bucket.")
        return 1

    try:
        s3.delete_object(object_key)
        print("Delete OK")
    except S3StorageError as exc:
        print(f"WARNING: upload worked, but cleanup failed: {exc}")
        print(f"Delete this object manually: s3://{s3.bucket_name}/{object_key}")
        return 1

    print("S3 storage workflow OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
