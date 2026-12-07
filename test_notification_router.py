"""
/notifications only ever touches the caller's own notifications.
Runs the real router against an in-memory SQLite copy of the ai_notifications table.
"""
from types import SimpleNamespace as NS
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.notification_router import router
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.enums import AINotificationType
from app.models.ai_notification_model import AINotification

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
# Only this table; drop FKs so SQLite doesn't need users/students/etc.
table = AINotification.__table__.to_metadata(__import__("sqlalchemy").MetaData())
table.foreign_keys.clear()
for c in table.columns:
    c.foreign_keys.clear()
table.constraints = {c for c in table.constraints if c.__class__.__name__ != "ForeignKeyConstraint"}
table.create(engine)
Session = sessionmaker(bind=engine)

ME = NS(id="me", student_profile=NS(id="me-profile"))
OTHER_ID = "other"

app = FastAPI()
app.include_router(router)
app.dependency_overrides[get_current_user] = lambda: ME


def _db():
    db = Session()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = _db
client = TestClient(app)


def _add(**owner):
    nid = str(uuid4())
    with Session() as db:
        db.add(AINotification(id=nid, notification_type=AINotificationType.CLASS_SCHEDULED,
                              title="t", message="m", is_read=False, **owner))
        db.commit()
    return nid


mine_by_user = _add(user_id="me")
mine_by_profile = _add(student_profile_id="me-profile")
theirs = _add(user_id=OTHER_ID)


def test_lists_only_mine_with_counts():
    body = client.get("/notifications?page_size=1").json()
    assert body["total"] == 2 and body["unread_count"] == 2 and len(body["notifications"]) == 1
    assert client.get("/notifications/unread-count").json() == {"unread_count": 2}


def test_cannot_touch_someone_elses():
    assert client.get(f"/notifications/{theirs}").status_code == 404
    assert client.patch(f"/notifications/{theirs}/read").status_code == 404
    assert client.delete(f"/notifications/{theirs}").status_code == 404


def test_mark_read_and_mark_all_leave_others_alone():
    assert client.patch(f"/notifications/{mine_by_user}/read").json()["is_read"] is True
    client.patch("/notifications/mark-all-read")
    assert client.get("/notifications/unread-count").json() == {"unread_count": 0}
    with Session() as db:
        assert db.get(AINotification, theirs).is_read is False
