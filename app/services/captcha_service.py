import secrets
import time

from fastapi import HTTPException, status

# Case-sensitive CAPTCHA, so confusable glyphs (I l i L 1 O 0) are excluded — a
# user can't reliably reproduce the exact case of characters they can't tell apart.
_CAPTCHA_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789"
_CAPTCHA_LENGTH = 8
_TTL_SECONDS = 300

# ponytail: in-memory dict, single-process only. Move to Redis if the API runs
# multiple workers or needs the challenge to survive a restart.
_store: dict[str, tuple[str, float]] = {}


def _purge_expired(now: float) -> None:
    for key in [k for k, (_, exp) in _store.items() if exp < now]:
        _store.pop(key, None)


def issue_captcha() -> dict:
    now = time.time()
    _purge_expired(now)
    captcha_id = secrets.token_urlsafe(16)
    text = "".join(secrets.choice(_CAPTCHA_CHARS) for _ in range(_CAPTCHA_LENGTH))
    _store[captcha_id] = (text, now + _TTL_SECONDS)
    return {"captcha_id": captcha_id, "text": text}


def validate_captcha(captcha_id: str, answer: str) -> None:
    """Raise 400 if the answer doesn't exactly (case-sensitively) match the
    issued challenge. Single-use: a valid or invalid attempt consumes the id."""
    entry = _store.pop(captcha_id, None)
    if entry is None or entry[1] < time.time() or answer != entry[0]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid CAPTCHA. Please enter the characters exactly as shown.",
        )
