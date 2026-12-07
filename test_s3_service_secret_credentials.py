import json
import sys
import types

from app.services import s3_service
import pytest

from app.services.s3_service import S3ConfigError, S3Service


def _reset_s3_cache():
    S3Service._shared_client = None
    S3Service._shared_secret_credentials = None


def _install_fake_botocore(monkeypatch):
    botocore = types.ModuleType("botocore")
    exceptions = types.ModuleType("botocore.exceptions")

    class NoCredentialsError(Exception):
        pass

    class PartialCredentialsError(Exception):
        pass

    exceptions.NoCredentialsError = NoCredentialsError
    exceptions.PartialCredentialsError = PartialCredentialsError
    monkeypatch.setitem(sys.modules, "botocore", botocore)
    monkeypatch.setitem(sys.modules, "botocore.exceptions", exceptions)


def test_s3_client_uses_credentials_from_secret_name(monkeypatch):
    _reset_s3_cache()
    _install_fake_botocore(monkeypatch)

    calls = []
    s3_client = object()

    class FakeSecretsManager:
        def get_secret_value(self, SecretId):
            assert SecretId == "ai-education/s3-credentials"
            return {
                "SecretString": json.dumps(
                    {
                        "AWS_ACCESS_KEY_ID": "secret-access-key",
                        "AWS_SECRET_ACCESS_KEY": "secret-secret-key",
                        "AWS_SESSION_TOKEN": "secret-session-token",
                    }
                )
            }

    fake_boto3 = types.ModuleType("boto3")

    def fake_client(service_name, **kwargs):
        calls.append((service_name, kwargs))
        if service_name == "secretsmanager":
            return FakeSecretsManager()
        if service_name == "s3":
            return s3_client
        raise AssertionError(f"Unexpected service: {service_name}")

    fake_boto3.client = fake_client
    monkeypatch.setitem(sys.modules, "boto3", fake_boto3)
    monkeypatch.setattr(s3_service.settings, "AWS_ACCESS_KEY_ID", None)
    monkeypatch.setattr(s3_service.settings, "AWS_SECRET_ACCESS_KEY", None)
    monkeypatch.setattr(s3_service.settings, "AWS_SESSION_TOKEN", None)
    monkeypatch.setattr(s3_service.settings, "SECRET_NAME", "ai-education/s3-credentials")
    monkeypatch.setattr(s3_service.settings, "AWS_REGION", "ap-southeast-2")
    monkeypatch.setattr(s3_service.settings, "AWS_S3_BUCKET_NAME", "ai-tutoring-app")

    assert S3Service()._client_or_raise() is s3_client

    assert calls[0] == ("secretsmanager", {"region_name": "ap-southeast-2"})
    assert calls[1] == (
        "s3",
        {
            "region_name": "ap-southeast-2",
            "aws_access_key_id": "secret-access-key",
            "aws_secret_access_key": "secret-secret-key",
            "aws_session_token": "secret-session-token",
        },
    )


def test_s3_client_uses_direct_access_key_credentials(monkeypatch):
    _reset_s3_cache()
    _install_fake_botocore(monkeypatch)

    calls = []
    s3_client = object()
    fake_boto3 = types.ModuleType("boto3")

    def fake_client(service_name, **kwargs):
        calls.append((service_name, kwargs))
        if service_name == "secretsmanager":
            raise AssertionError("Secrets Manager should not be used for direct credentials.")
        if service_name == "s3":
            return s3_client
        raise AssertionError(f"Unexpected service: {service_name}")

    fake_boto3.client = fake_client
    monkeypatch.setitem(sys.modules, "boto3", fake_boto3)
    monkeypatch.setattr(s3_service.settings, "AWS_ACCESS_KEY_ID", "direct-access-key")
    monkeypatch.setattr(s3_service.settings, "AWS_SECRET_ACCESS_KEY", "direct-secret-key")
    monkeypatch.setattr(s3_service.settings, "AWS_SESSION_TOKEN", None)
    monkeypatch.setattr(s3_service.settings, "SECRET_NAME", "ai-education/s3-credentials")
    monkeypatch.setattr(s3_service.settings, "AWS_REGION", "ap-southeast-2")
    monkeypatch.setattr(s3_service.settings, "AWS_S3_BUCKET_NAME", "ai-tutoring-app")

    assert S3Service()._client_or_raise() is s3_client

    assert calls == [
        (
            "s3",
            {
                "region_name": "ap-southeast-2",
                "aws_access_key_id": "direct-access-key",
                "aws_secret_access_key": "direct-secret-key",
            },
        )
    ]


def test_s3_client_rejects_partial_direct_credentials(monkeypatch):
    _reset_s3_cache()
    _install_fake_botocore(monkeypatch)

    fake_boto3 = types.ModuleType("boto3")
    fake_boto3.client = lambda *_, **__: object()
    monkeypatch.setitem(sys.modules, "boto3", fake_boto3)
    monkeypatch.setattr(s3_service.settings, "AWS_ACCESS_KEY_ID", "direct-access-key")
    monkeypatch.setattr(s3_service.settings, "AWS_SECRET_ACCESS_KEY", None)
    monkeypatch.setattr(s3_service.settings, "AWS_SESSION_TOKEN", None)
    monkeypatch.setattr(s3_service.settings, "SECRET_NAME", None)
    monkeypatch.setattr(s3_service.settings, "AWS_S3_BUCKET_NAME", "ai-tutoring-app")

    with pytest.raises(S3ConfigError, match="must be set together"):
        S3Service()._client_or_raise()
