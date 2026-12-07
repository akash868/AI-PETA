"""Expired scheduled classes must agree across student list filters."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models.live_class_model import LiveClass, LiveClassStatus
from app.models.live_class_participant_model import (
    LiveClassParticipant,
    LiveClassParticipantRole,
)
from app.services import student_live_class_service as service


NOW = datetime(2026, 11, 3, 6, 0)


@pytest.fixture
def db(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(service, "get_utc_now", lambda: NOW)
    monkeypatch.setattr(
        service, "get_student_profile", lambda *_: SimpleNamespace(id="student-1")
    )
    with Session(engine) as session:
        for class_id, status, start, end in [
            ("expired", LiveClassStatus.SCHEDULED, datetime(2026, 10, 31, 3), datetime(2026, 10, 31, 4)),
            ("boundary", LiveClassStatus.SCHEDULED, NOW - timedelta(hours=1), NOW),
            ("waiting", LiveClassStatus.SCHEDULED, NOW - timedelta(minutes=5), NOW + timedelta(minutes=55)),
            ("future", LiveClassStatus.SCHEDULED, NOW + timedelta(days=1), NOW + timedelta(days=1, hours=1)),
            ("completed", LiveClassStatus.COMPLETED, NOW - timedelta(hours=2), NOW - timedelta(hours=1)),
            ("live", LiveClassStatus.LIVE, NOW - timedelta(hours=2), NOW - timedelta(hours=1)),
            ("draft", LiveClassStatus.DRAFT, NOW - timedelta(hours=2), NOW - timedelta(hours=1)),
            ("cancelled", LiveClassStatus.CANCELLED, NOW - timedelta(hours=2), NOW - timedelta(hours=1)),
        ]:
            session.add(LiveClass(
                id=class_id, title=class_id, created_by="teacher-user",
                teacher_profile_id="teacher-1", course_id="course-1",
                subject_id="subject-1", status=status, start_at=start, end_at=end,
            ))
            session.add(LiveClassParticipant(
                live_class_id=class_id, student_profile_id="student-1",
                role=LiveClassParticipantRole.STUDENT,
            ))
        session.commit()
        yield session
    engine.dispose()


def list_statuses(db, filter_by="all"):
    response = service.get_student_live_classes(db, None, filter_by)
    assert response["total"] == len(response["items"])
    return {item["id"]: item["status"] for item in response["items"]}


def test_expired_classes_are_completed_without_mutating_lifecycle(db):
    assert list_statuses(db) == {
        "expired": "COMPLETED", "boundary": "COMPLETED",
        "completed": "COMPLETED", "future": "SCHEDULED",
        "waiting": "SCHEDULED", "live": "LIVE",
    }
    assert db.get(LiveClass, "expired").status == LiveClassStatus.SCHEDULED
    assert not db.dirty


def test_completed_filter_includes_expired_and_end_time_boundary(db):
    assert set(list_statuses(db, "completed")) == {"expired", "boundary", "completed"}


def test_upcoming_filter_excludes_expired_classes(db):
    assert list_statuses(db, "upcoming") == {"future": "SCHEDULED", "waiting": "SCHEDULED"}


def test_actually_live_classes_remain_live_even_if_they_run_over(db):
    assert list_statuses(db, "live_now") == {"live": "LIVE"}
