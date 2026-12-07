"""Session validation: the backend must reject anything that isn't a live,
untampered, correctly-typed access token. This is what /auth/me relies on when
the frontend validates a stored session on startup.

Run: python test_token_validation.py
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException
from jose import jwt

from app.core.config import settings
from app.core.jwt_handler import create_access_token, decode_token


def encode(payload):
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def rejects(label, token):
    try:
        decode_token(token)
    except HTTPException as exc:
        assert exc.status_code == 401, f"{label}: expected 401, got {exc.status_code}"
        return
    raise AssertionError(f"{label}: token was accepted but should have been rejected")


def test_valid_token_decodes():
    payload = decode_token(create_access_token("user-1", "role-1"))

    assert payload["sub"] == "user-1"
    assert payload["type"] == "access"
    # A token with no expiry would never end a session.
    assert "exp" in payload


def test_expired_token_is_rejected():
    now = datetime.now(timezone.utc)
    rejects(
        "expired",
        encode({
            "sub": "user-1",
            "role": "role-1",
            "type": "access",
            "jti": str(uuid4()),
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        }),
    )


def test_tampered_token_is_rejected():
    token = create_access_token("user-1", "role-1")
    header, body, signature = token.split(".")

    # Same signature, different claims.
    forged = encode({"sub": "attacker", "type": "access"}).split(".")
    rejects("tampered payload", f"{header}.{forged[1]}.{signature}")


def test_foreign_secret_is_rejected():
    now = datetime.now(timezone.utc)
    rejects(
        "signed with another secret",
        jwt.encode(
            {
                "sub": "user-1",
                "type": "access",
                "exp": now + timedelta(minutes=15),
            },
            "not-the-real-secret",
            algorithm=settings.JWT_ALGORITHM,
        ),
    )


def test_garbage_is_rejected():
    rejects("garbage", "not-a-jwt-at-all")


def test_access_token_expiry_is_short():
    # A long-lived access token would keep a closed-browser session usable.
    assert settings.ACCESS_TOKEN_EXPIRE_MINUTES <= 60, (
        f"access token lives {settings.ACCESS_TOKEN_EXPIRE_MINUTES} minutes"
    )


if __name__ == "__main__":
    test_valid_token_decodes()
    test_expired_token_is_rejected()
    test_tampered_token_is_rejected()
    test_foreign_secret_is_rejected()
    test_garbage_is_rejected()
    test_access_token_expiry_is_short()
    print("ok")
