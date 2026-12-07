from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import quote

from app.core.config import settings

logger = logging.getLogger(__name__)


class S3StorageError(RuntimeError):
    pass


class S3ConfigError(S3StorageError):
    pass


class S3ObjectNotFoundError(S3StorageError):
    pass


class S3Service:
    _shared_client = None
    _shared_secret_credentials: dict[str, str] | None = None

    def __init__(self, bucket_name: str | None = None, region_name: str | None = None) -> None:
        self.bucket_name = bucket_name or settings.AWS_S3_BUCKET_NAME
        self.region_name = region_name or settings.AWS_REGION

    def upload_fileobj(
        self,
        fileobj: BinaryIO,
        object_key: str,
        content_type: str | None = None,
    ) -> None:
        extra_args = {}
        if content_type:
            extra_args["ContentType"] = content_type

        try:
            fileobj.seek(0)
            upload_kwargs = {"ExtraArgs": extra_args} if extra_args else {}
            self._client_or_raise().upload_fileobj(
                fileobj,
                self.bucket_name,
                object_key,
                **upload_kwargs,
            )
        except S3ConfigError:
            raise
        except Exception as exc:
            logger.exception("S3 upload failed for bucket=%s key=%s", self.bucket_name, object_key)
            raise S3StorageError("Unable to upload file to secure storage.") from exc

    def upload_file(
        self,
        fileobj: BinaryIO,
        object_key: str,
        content_type: str | None = None,
    ) -> None:
        self.upload_fileobj(fileobj, object_key, content_type)

    def upload_multiple_files(
        self,
        files: list[tuple[BinaryIO, str, str | None]],
    ) -> list[str]:
        uploaded_keys: list[str] = []
        try:
            for fileobj, object_key, content_type in files:
                self.upload_fileobj(fileobj, object_key, content_type)
                uploaded_keys.append(object_key)
            return uploaded_keys
        except S3StorageError:
            self.delete_multiple_files(uploaded_keys, raise_on_error=False)
            raise

    def download_file(self, object_key: str, destination_path: Path | str) -> Path:
        destination = Path(destination_path)
        destination.parent.mkdir(parents=True, exist_ok=True)

        try:
            self._client_or_raise().download_file(
                self.bucket_name,
                object_key,
                str(destination),
            )
        except Exception as exc:
            if self._is_not_found_error(exc):
                raise S3ObjectNotFoundError("Stored video file was not found.") from exc
            logger.exception("S3 download failed for bucket=%s key=%s", self.bucket_name, object_key)
            raise S3StorageError("Unable to download file from secure storage.") from exc
        return destination

    def generate_presigned_url(self, object_key: str, expires_in: int | None = None) -> str:
        try:
            return self._client_or_raise().generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket_name, "Key": object_key},
                ExpiresIn=expires_in or settings.S3_PRESIGNED_URL_EXPIRY,
            )
        except Exception as exc:
            logger.exception("S3 presigned URL generation failed for key=%s", object_key)
            raise S3StorageError("Unable to create a secure file access URL.") from exc

    def generate_presigned_upload_url(
        self,
        object_key: str,
        content_type: str,
        expires_in: int | None = None,
    ) -> str:
        try:
            return self._client_or_raise().generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self.bucket_name,
                    "Key": object_key,
                    "ContentType": content_type,
                },
                ExpiresIn=expires_in or settings.S3_PRESIGNED_URL_EXPIRY,
            )
        except Exception as exc:
            logger.exception("S3 presigned upload URL generation failed for key=%s", object_key)
            raise S3StorageError("Unable to create a secure upload URL.") from exc

    def delete_object(self, object_key: str) -> None:
        try:
            self._client_or_raise().delete_object(Bucket=self.bucket_name, Key=object_key)
        except Exception as exc:
            logger.exception("S3 delete failed for bucket=%s key=%s", self.bucket_name, object_key)
            raise S3StorageError("Unable to delete file from secure storage.") from exc

    def delete_file(self, object_key: str) -> None:
        self.delete_object(object_key)

    def delete_multiple_files(
        self,
        object_keys: list[str],
        raise_on_error: bool = True,
    ) -> None:
        for object_key in object_keys:
            try:
                self.delete_object(object_key)
            except S3StorageError:
                if raise_on_error:
                    raise

    def object_exists(self, object_key: str) -> bool:
        try:
            self._client_or_raise().head_object(Bucket=self.bucket_name, Key=object_key)
            return True
        except Exception as exc:
            if self._is_not_found_error(exc):
                return False
            logger.exception("S3 object existence check failed for key=%s", object_key)
            raise S3StorageError("Unable to check file in secure storage.") from exc

    def file_exists(self, object_key: str) -> bool:
        return self.object_exists(object_key)

    def get_file_metadata(self, object_key: str) -> dict:
        try:
            return self._client_or_raise().head_object(
                Bucket=self.bucket_name,
                Key=object_key,
            )
        except Exception as exc:
            if self._is_not_found_error(exc):
                raise S3ObjectNotFoundError("Stored file was not found.") from exc
            logger.exception("S3 metadata lookup failed for key=%s", object_key)
            raise S3StorageError("Unable to read file metadata from secure storage.") from exc

    @staticmethod
    def build_s3_key(*parts: str) -> str:
        cleaned = [
            quote(part.strip("/"), safe="/._-")
            for part in parts
            if part and part.strip("/")
        ]
        return "/".join(cleaned)

    def _client_or_raise(self):
        if S3Service._shared_client is not None:
            return S3Service._shared_client
        if not self.bucket_name:
            raise S3ConfigError("AWS_S3_BUCKET_NAME is required.")

        try:
            import boto3
            from botocore.exceptions import NoCredentialsError, PartialCredentialsError
        except ImportError as exc:
            raise S3ConfigError("The boto3 package is required for S3 storage.") from exc

        client_kwargs = {"region_name": self.region_name}

        credentials = self._load_credentials(boto3)
        if credentials:
            client_kwargs.update(credentials)

        try:
            S3Service._shared_client = boto3.client("s3", **client_kwargs)
        except (NoCredentialsError, PartialCredentialsError) as exc:
            raise S3ConfigError("AWS credentials are incomplete or unavailable.") from exc
        except Exception as exc:
            raise S3ConfigError("Unable to initialize secure storage.") from exc
        return S3Service._shared_client

    def _load_credentials(self, boto3_module: Any) -> dict[str, str]:
        direct_credentials = self._load_direct_credentials()
        if direct_credentials:
            return direct_credentials

        if settings.SECRET_NAME:
            return self._load_secret_credentials(boto3_module)

        return {}

    def _load_direct_credentials(self) -> dict[str, str]:
        access_key = settings.AWS_ACCESS_KEY_ID
        secret_key = settings.AWS_SECRET_ACCESS_KEY
        session_token = settings.AWS_SESSION_TOKEN

        if not access_key and not secret_key:
            return {}
        if not access_key or not secret_key:
            raise S3ConfigError(
                "AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY must be set together."
            )

        credentials = {
            "aws_access_key_id": access_key,
            "aws_secret_access_key": secret_key,
        }
        if session_token:
            credentials["aws_session_token"] = session_token
        return credentials

    def _load_secret_credentials(self, boto3_module: Any) -> dict[str, str]:
        secret_name = settings.SECRET_NAME
        if not secret_name:
            raise S3ConfigError("SECRET_NAME is required for S3 storage.")

        if S3Service._shared_secret_credentials is not None:
            return S3Service._shared_secret_credentials

        try:
            response = boto3_module.client(
                "secretsmanager",
                region_name=self.region_name,
            ).get_secret_value(SecretId=secret_name)
        except Exception as exc:
            logger.exception("Could not load AWS credentials from secret=%s", secret_name)
            raise S3ConfigError(
                f"Unable to load AWS credentials from secret {secret_name!r}."
            ) from exc

        secret_payload = response.get("SecretString")
        if secret_payload is None:
            secret_payload = response.get("SecretBinary")
            if isinstance(secret_payload, bytes):
                secret_payload = secret_payload.decode("utf-8")

        try:
            secret = json.loads(secret_payload or "{}")
        except json.JSONDecodeError as exc:
            raise S3ConfigError(
                f"AWS secret {secret_name!r} must contain valid JSON."
            ) from exc

        if not isinstance(secret, dict):
            raise S3ConfigError(f"AWS secret {secret_name!r} must contain a JSON object.")

        access_key = self._first_secret_value(
            secret,
            "AWS_ACCESS_KEY_ID",
            "aws_access_key_id",
            "access_key_id",
            "accessKeyId",
            "AccessKeyId",
        )
        secret_key = self._first_secret_value(
            secret,
            "AWS_SECRET_ACCESS_KEY",
            "aws_secret_access_key",
            "secret_access_key",
            "secretAccessKey",
            "SecretAccessKey",
        )

        if not access_key or not secret_key:
            raise S3ConfigError(
                f"AWS secret {secret_name!r} must include an access key and secret key."
            )

        credentials = {
            "aws_access_key_id": access_key,
            "aws_secret_access_key": secret_key,
        }

        session_token = self._first_secret_value(
            secret,
            "AWS_SESSION_TOKEN",
            "aws_session_token",
            "session_token",
            "sessionToken",
            "SessionToken",
        )
        if session_token:
            credentials["aws_session_token"] = session_token

        S3Service._shared_secret_credentials = credentials
        return credentials

    @staticmethod
    def _first_secret_value(secret: dict[str, Any], *keys: str) -> str | None:
        for key in keys:
            value = secret.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None

    @staticmethod
    def _is_not_found_error(exc: Exception) -> bool:
        response = getattr(exc, "response", None) or {}
        error = response.get("Error", {}) if isinstance(response, dict) else {}
        code = str(error.get("Code", ""))
        return code in {"404", "NoSuchKey", "NotFound"}

    def get_livekit_egress_credentials(self) -> dict[str, str]:
        """Use dedicated egress keys, or the backend's existing AWS credentials."""

        access_key = (
            settings.AWS_EGRESS_ACCESS_KEY_ID or ""
        ).strip()
        secret_key = (
            settings.AWS_EGRESS_SECRET_ACCESS_KEY or ""
        ).strip()
        bucket = (settings.AWS_EGRESS_S3_BUCKET or self.bucket_name or "").strip()
        region = (settings.AWS_EGRESS_REGION or self.region_name or "").strip()
        session_token = (
            settings.AWS_EGRESS_SESSION_TOKEN or ""
        ).strip()

        if bool(access_key) != bool(secret_key):
            raise S3ConfigError(
                "AWS_EGRESS_ACCESS_KEY_ID and AWS_EGRESS_SECRET_ACCESS_KEY "
                "must be set together."
            )

        if not access_key:
            import boto3

            credentials = self._load_credentials(boto3)
            if not credentials:
                resolved = boto3.Session().get_credentials()
                if resolved is not None:
                    frozen = resolved.get_frozen_credentials()
                    credentials = {
                        "aws_access_key_id": frozen.access_key,
                        "aws_secret_access_key": frozen.secret_key,
                        "aws_session_token": frozen.token,
                    }
            access_key = credentials.get("aws_access_key_id")
            secret_key = credentials.get("aws_secret_access_key")
            session_token = credentials.get("aws_session_token")

        if not all([access_key, secret_key, bucket, region]):
            raise S3ConfigError("An S3 bucket, region and AWS credentials are required for recording.")

        credentials = {
            "access_key": access_key,
            "secret": secret_key,
            "bucket": bucket,
            "region": region,
        }

        if session_token:
            credentials["session_token"] = session_token

        return credentials
