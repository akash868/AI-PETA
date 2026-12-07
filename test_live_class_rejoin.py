"""Re-entry must survive a temporarily empty class, without external services."""
import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, true
from sqlalchemy.orm import Session

from app.api import livekit_webhook_router as webhook
from app.core.database import Base
from app.models.course_model import Course, CourseDifficulty
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.live_class_model import LiveClass, LiveClassStatus
from app.models.live_class_participant_model import (
    LiveClassParticipant, LiveClassParticipantRole, LiveClassParticipantStatus,
)
from app.models.live_class_participant_session_model import (
    LiveClassParticipantSession, ParticipantConnectionStatus,
)
from app.models.live_class_session_model import LiveClassSession, LiveClassSessionStatus
from app.models.student_profile_model import StudentProfile
from app.models.teacher_profile_model import TeacherProfile
from app.services import live_classroom_hub_service as hub
from app.services import student_live_class_service as student_service
from app.services.live_class_services import live_class_join_service as join_service
from app.services.live_class_services import live_class_leave_service as leave_service

NOW = datetime(2026, 11, 10, 6)


@pytest.fixture
def db(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(leave_service, "_utc_now_naive", lambda: NOW)
    monkeypatch.setattr(join_service, "_utc_now_naive", lambda: NOW)
    monkeypatch.setattr(student_service, "get_utc_now", lambda: NOW)
    monkeypatch.setattr(join_service, "get_livekit_config", lambda: ("wss://test", "key", "secret"))
    monkeypatch.setattr(join_service, "generate_join_token", lambda **_: "fresh-token")
    monkeypatch.setattr(join_service, "create_livekit_room", AsyncMock(return_value={
        "room_name": "replacement-room", "room_sid": "replacement-sid",
    }))
    with Session(engine, autoflush=False) as session:
        session.add_all([
            TeacherProfile(id="teacher", user_id="teacher-user", school_name="School"),
            StudentProfile(id="student", user_id="student-user", grade="10"),
            Course(id="course", created_by="teacher-user", category_id="category",
                   title="Physics", difficulty_level=CourseDifficulty.BEGINNER),
            LiveClass(id="class", title="Motion", created_by="teacher-user",
                      teacher_profile_id="teacher", course_id="course", subject_id="subject",
                      status=LiveClassStatus.LIVE, start_at=NOW - timedelta(minutes=10),
                      started_at=NOW - timedelta(minutes=10), end_at=NOW + timedelta(minutes=50)),
            LiveClassSession(id="session", live_class_id="class", provider_room_name="room",
                             status=LiveClassSessionStatus.LIVE,
                             created_at=NOW - timedelta(minutes=10), started_at=NOW - timedelta(minutes=10)),
            Entitlement(student_id="student", course_id="course", order_id="order",
                        payment_id="payment", status=EntitlementStatus.ACTIVE,
                        access_start_at=NOW - timedelta(days=1)),
        ])
        for role in ("teacher", "student"):
            session.add(LiveClassParticipant(
                id=role, live_class_id="class", **{f"{role}_profile_id": role},
                role=LiveClassParticipantRole(role.upper()),
                status=LiveClassParticipantStatus.JOINED, is_present=True,
                joined_at=NOW - timedelta(minutes=5),
            ))
            session.add(LiveClassParticipantSession(
                id=f"{role}-connection", participant_id=role, live_class_session_id="session",
                status=ParticipantConnectionStatus.ACTIVE, joined_at=NOW - timedelta(minutes=5),
            ))
        session.commit()
        yield session
    engine.dispose()


def user(role):
    return SimpleNamespace(id=f"{role}-user", role=role, full_name=role.title())


@pytest.mark.parametrize("role", ["teacher", "student"])
@pytest.mark.parametrize("room_empty", [False, True])
@pytest.mark.parametrize("room_exists", [False, True])
def test_leave_and_rejoin_reuses_or_recreates_room(db, monkeypatch, role, room_empty, room_exists):
    monkeypatch.setattr(leave_service, "remove_participant_and_check_room",
                        AsyncMock(return_value=(room_empty, 0 if room_empty else 1)))
    monkeypatch.setattr(join_service, "_livekit_room_exists", AsyncMock(return_value=room_exists))
    response = asyncio.run(leave_service.leave_live_class(db, "class", user(role)))
    assert response["completed"] is False
    assert db.get(LiveClass, "class").status == LiveClassStatus.LIVE
    participant = db.get(LiveClassParticipant, role)
    assert participant.status == LiveClassParticipantStatus.LEFT_EARLY
    assert not participant.is_present
    assert db.get(LiveClassParticipantSession, f"{role}-connection").duration_seconds == 300

    response = asyncio.run(join_service.join_live_class(db, "class", user(role)))
    assert response["token"] == "fresh-token"
    assert response["room_name"] == ("room" if room_exists else "replacement-room")
    assert participant.is_present
    assert participant.left_at is None
    assert participant.joined_at == NOW - timedelta(minutes=5)


def test_last_departure_at_scheduled_end_still_completes_class(db, monkeypatch):
    monkeypatch.setattr(leave_service, "_utc_now_naive", lambda: NOW + timedelta(minutes=50))
    monkeypatch.setattr(leave_service, "remove_participant_and_check_room", AsyncMock(return_value=(True, 0)))
    response = asyncio.run(leave_service.leave_live_class(db, "class", user("teacher")))
    assert response["completed"] is True
    assert db.get(LiveClass, "class").status == LiveClassStatus.COMPLETED
    assert db.get(LiveClassSession, "session").status == LiveClassSessionStatus.ENDED


@pytest.mark.parametrize("status", [LiveClassStatus.COMPLETED, LiveClassStatus.CANCELLED])
def test_terminal_class_cannot_be_rejoined(db, status):
    db.get(LiveClass, "class").status = status
    db.commit()
    with pytest.raises(HTTPException) as caught:
        asyncio.run(join_service.join_live_class(db, "class", user("student")))
    assert caught.value.status_code == 409


def test_webhook_does_not_complete_temporarily_empty_room(db, monkeypatch):
    occupancy = AsyncMock(return_value=0)
    monkeypatch.setattr(webhook, "get_livekit_room_participant_count", occupancy)
    meeting = db.get(LiveClassSession, "session")
    assert not asyncio.run(webhook.complete_class_if_room_empty(db, meeting, NOW))
    assert db.get(LiveClass, "class").status == LiveClassStatus.LIVE
    assert asyncio.run(webhook.complete_class_if_room_empty(db, meeting, NOW + timedelta(minutes=50)))


def test_delayed_old_room_event_cannot_end_replacement_session(db, monkeypatch):
    monkeypatch.setattr(webhook, "get_livekit_room_participant_count", AsyncMock(return_value=0))
    db.add(LiveClassSession(id="replacement", live_class_id="class", provider_room_name="new-room",
                            status=LiveClassSessionStatus.LIVE, created_at=NOW))
    db.commit()
    assert not asyncio.run(webhook.complete_class_if_room_empty(
        db, db.get(LiveClassSession, "session"), NOW + timedelta(minutes=50),
    ))


@pytest.mark.parametrize("role", ["teacher", "student"])
def test_hub_rejoin_flag_uses_current_users_attendance(db, role):
    assert hub._get_live_now(db, true(), NOW, user(role), role)["can_rejoin"] is True
    db.get(LiveClassParticipant, role).joined_at = None
    db.commit()
    assert hub._get_live_now(db, true(), NOW, user(role), role)["can_rejoin"] is False


def test_student_list_rejoin_flag_tracks_attendance_and_class_state(db):
    assert student_service.get_student_live_classes(db, user("student"))["items"][0]["can_rejoin"] is True
    db.get(LiveClassParticipant, "student").joined_at = None
    db.commit()
    assert student_service.get_student_live_classes(db, user("student"))["items"][0]["can_rejoin"] is False
    db.get(LiveClassParticipant, "student").joined_at = NOW
    db.get(LiveClass, "class").status = LiveClassStatus.COMPLETED
    db.commit()
    assert student_service.get_student_live_classes(db, user("student"))["items"][0]["can_rejoin"] is False
