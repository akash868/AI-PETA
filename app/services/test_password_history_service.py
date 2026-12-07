"""Self-check for the password reuse rule.

Run: python -m app.services.test_password_history_service
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi import HTTPException

from app.core.security import hash_password, verify_password
from app.models.password_history_model import PasswordHistory
from app.services.password_days_validate import check_password_reset_policy
from app.services.password_history_service import (
    change_user_password,
    ensure_password_not_recently_used,
)


class _PasswordHistoryQuery:
    def __init__(self, db):
        self.db = db
        self.limit_count = None
        self.predicates = []

    def filter(self, *args):
        for expression in args:
            column = getattr(getattr(expression, "left", None), "key", None)
            operator_name = getattr(getattr(expression, "operator", None), "__name__", None)
            value = getattr(getattr(expression, "right", None), "value", None)
            if column and operator_name:
                self.predicates.append((column, operator_name, value))
        return self

    def order_by(self, *args):
        return self

    def limit(self, count):
        self.limit_count = count
        return self

    def all(self):
        rows = list(self.db.history)
        for column, operator_name, value in self.predicates:
            if operator_name == "eq":
                rows = [row for row in rows if getattr(row, column) == value]
            elif operator_name == "ne":
                rows = [row for row in rows if getattr(row, column) != value]

        rows = sorted(rows, key=lambda row: (row.created_at, row.id), reverse=True)
        if self.limit_count is None:
            return rows
        return rows[: self.limit_count]


class _FakeDb:
    def __init__(self):
        self.history = []
        self.next_id = 1
        self.clock = datetime(2026, 1, 1, 0, 0, 0)

    def query(self, model):
        assert model is PasswordHistory
        return _PasswordHistoryQuery(self)

    def add(self, obj):
        if isinstance(obj, PasswordHistory) and obj not in self.history:
            if obj.id is None:
                obj.id = f"history-{self.next_id}"
                self.next_id += 1
            if obj.created_at is None:
                obj.created_at = self.clock
                self.clock += timedelta(seconds=1)
            self.history.append(obj)

    def flush(self):
        return None

    def delete(self, obj):
        self.history.remove(obj)


def _assert_rejected(db, user, password):
    try:
        ensure_password_not_recently_used(db, user, password)
    except HTTPException as exc:
        assert exc.status_code == 400
        assert "last two used passwords" in exc.detail
        return
    raise AssertionError(f"{password} was accepted")


def demo():
    db = _FakeDb()
    user = SimpleNamespace(
        id="user-1",
        password_hash=hash_password("OldPass1!"),
        last_login_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
    )

    change_user_password(db, user, "NewPass2!")
    # A new password restarts the 45-day expiry clock.
    check_password_reset_policy(user, db)
    change_user_password(db, user, "NewPass3!")

    _assert_rejected(db, user, "NewPass3!")
    _assert_rejected(db, user, "NewPass2!")
    _assert_rejected(db, user, "OldPass1!")

    change_user_password(db, user, "NewPass4!")

    _assert_rejected(db, user, "NewPass4!")
    _assert_rejected(db, user, "NewPass3!")
    _assert_rejected(db, user, "NewPass2!")
    ensure_password_not_recently_used(db, user, "OldPass1!")

    assert len(db.history) == 2
    assert any(verify_password("NewPass3!", row.password_hash) for row in db.history)
    assert any(verify_password("NewPass2!", row.password_hash) for row in db.history)

    print("password history reuse rule OK")


if __name__ == "__main__":
    demo()
