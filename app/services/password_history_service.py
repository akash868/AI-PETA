from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.password_history_model import PasswordHistory
from app.models.user_model import User


PASSWORD_HISTORY_LIMIT = 2
PASSWORD_REUSE_DETAIL = (
    "You cannot reuse your current password or the last two used passwords. "
    "Please choose a different password."
)


def _recent_password_history(
    db: Session,
    user_id: str,
) -> list[PasswordHistory]:
    return (
        db.query(PasswordHistory)
        .filter(PasswordHistory.user_id == user_id)
        .order_by(PasswordHistory.created_at.desc(), PasswordHistory.id.desc())
        .limit(PASSWORD_HISTORY_LIMIT)
        .all()
    )


def ensure_password_not_recently_used(
    db: Session,
    user: User,
    new_password: str,
) -> None:
    recent_hashes = [user.password_hash]
    recent_hashes.extend(
        history.password_hash for history in _recent_password_history(db, user.id)
    )

    if any(verify_password(new_password, password_hash) for password_hash in recent_hashes):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=PASSWORD_REUSE_DETAIL,
        )


def change_user_password(
    db: Session,
    user: User,
    new_password: str,
) -> None:
    ensure_password_not_recently_used(db, user, new_password)

    previous_password = PasswordHistory(
        user_id=user.id,
        password_hash=user.password_hash,
    )
    user.password_hash = hash_password(new_password)
    # ponytail: last_login_at is the 45-day expiry clock (password_days_validate);
    # without this a reset leaves the account "expired" forever.
    user.last_login_at = datetime.now(timezone.utc)

    db.add(previous_password)
    db.add(user)
    db.flush()

    older_history = (
        db.query(PasswordHistory)
        .filter(
            PasswordHistory.user_id == user.id,
            PasswordHistory.id != previous_password.id,
        )
        .order_by(PasswordHistory.created_at.desc(), PasswordHistory.id.desc())
        .all()
    )

    for history in older_history[PASSWORD_HISTORY_LIMIT - 1:]:
        db.delete(history)
