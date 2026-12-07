"""Recording deletion and real attendance reports, using an isolated database."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.student_live_class_router import router
from app.core.database import Base, get_db
from app.core.dependencies import get_current_active_student, get_current_user
from app.models.file_attachment_model import FileAttachment, FileAttachmentScope, UploadedFileType
from app.models.live_class_model import LiveClass, LiveClassStatus
from app.models.live_class_participant_model import (
    LiveClassParticipant, LiveClassParticipantRole, LiveClassParticipantStatus,
)
from app.models.live_class_participant_session_model import LiveClassParticipantSession
from app.models.live_class_recording_model import LiveClassRecording, LiveClassRecordingStatus
from app.models.student_course_assessment_model import StudentCourseAssessment
from app.models.student_profile_model import StudentProfile
from app.models.subject_model import Subject
from app.models.teacher_profile_model import TeacherProfile
from app.models.user_model import User
from app.services import student_live_class_service as recordings
from app.services.live_class_services.live_class_service import get_class_attendance_service


START = datetime(2026, 11, 3, 10)
OWNER = SimpleNamespace(id="teacher-user", role=SimpleNamespace(name="teacher"))


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(TeacherProfile(id="teacher", user_id=OWNER.id, school_name="School"))
        session.add(Subject(id="subject", name="Computer Science"))
        session.add(LiveClass(
            id="class", title="Python", teacher_profile_id="teacher",
            created_by="admin-user", course_id="course", subject_id="subject",
            status=LiveClassStatus.COMPLETED, start_at=START, end_at=START + timedelta(hours=1),
        ))
        attachment = FileAttachment(
            id="file", scope=FileAttachmentScope.LIVE_CLASS_RECORDING,
            owner_id="class", uploaded_by=OWNER.id, file_name="python.mp4",
            original_file_name="python.mp4", file_type=UploadedFileType.VIDEO,
            mime_type="video/mp4", s3_bucket="bucket", s3_key="recordings/python.mp4",
            file_size=100,
        )
        session.add(attachment)
        session.add(LiveClassRecording(
            id="recording", live_class_id="class", file_attachment=attachment,
            status=LiveClassRecordingStatus.SAVED, duration_seconds=120,
            view_count=3, students_reached=2, total_watch_time_seconds=180,
        ))
        for student_id in ("present", "registered", "missing"):
            session.add(User(id=f"user-{student_id}", full_name=student_id, password_hash="test"))
            session.add(StudentProfile(id=student_id, user_id=f"user-{student_id}", grade="10"))
            session.add(StudentCourseAssessment(
                student_profile_id=student_id, course_id="course", assigned_by=OWNER.id,
            ))
        session.add(LiveClassParticipant(
            id="present-participant", live_class_id="class", student_profile_id="present",
            role=LiveClassParticipantRole.STUDENT, status=LiveClassParticipantStatus.LEFT,
            joined_at=START, left_at=START + timedelta(minutes=50), is_present=False,
        ))
        session.add(LiveClassParticipant(
            live_class_id="class", student_profile_id="registered",
            role=LiveClassParticipantRole.STUDENT, status=LiveClassParticipantStatus.REGISTERED,
        ))
        session.commit()
        yield session
    engine.dispose()


def test_delete_updates_lists_summary_playback_and_preserves_attendance(db):
    before = recordings.get_teacher_recorded_classes(db, OWNER)
    assert before["summary"]["total_views"] == 3
    assert before["recordings"][0]["playback_available"]
    recordings.delete_teacher_recording(db, OWNER, "recording")
    assert db.get(LiveClassRecording, "recording").deleted_at is not None
    assert db.get(FileAttachment, "file").is_deleted
    after = recordings.get_teacher_recorded_classes(db, OWNER)
    assert after["recordings"] == []
    assert after["summary"] == {
        "total_recordings": 0, "total_watch_time_seconds": 0,
        "students_reached": 0, "total_views": 0,
    }
    with pytest.raises(HTTPException) as exc:
        recordings.get_recording_details(db, OWNER, "recording")
    assert exc.value.status_code == 404
    student = SimpleNamespace(id="user-present", role=SimpleNamespace(name="student"))
    assert recordings.get_student_live_classes(db, student, "recordings")["items"] == []
    assert not recordings.get_student_live_classes(db, student)["items"][0]["recording_available"]
    report = get_class_attendance_service("class", OWNER, db)
    assert report.attendance_summary.attended == 1
    assert report.class_info.recording_duration_seconds == 0
    assert db.get(LiveClass, "class") is not None


@pytest.mark.parametrize("filter_by", ["all", "completed", "recordings"])
def test_student_list_exposes_recording_id_through_api_response(db, monkeypatch, filter_by):
    student = SimpleNamespace(id="user-present", role=SimpleNamespace(name="student"))
    payload = recordings.get_student_live_classes(db, student, filter_by)
    # Exercise FastAPI's response model too: undeclared fields are stripped.
    monkeypatch.setattr("app.api.student_live_class_router.get_student_live_classes", lambda **_: payload)
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_current_active_student] = lambda: student
    with TestClient(app) as client:
        response = client.get("/student/live-classes", params={"filter": filter_by})
    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["recording_available"] is True
    assert item["recording_id"] == "recording"


@pytest.mark.parametrize("unavailable", ["processing", "failed", "deleted", "missing_file", "deleted_file"])
def test_student_list_does_not_link_unavailable_recordings(db, unavailable):
    recording = db.get(LiveClassRecording, "recording")
    if unavailable in {"processing", "failed"}:
        recording.status = LiveClassRecordingStatus(unavailable.upper())
    elif unavailable == "deleted":
        recording.deleted_at = START
    elif unavailable == "missing_file":
        recording.file_attachment = None
    else:
        recording.file_attachment.is_deleted = True
    db.commit()
    student = SimpleNamespace(id="user-present", role=SimpleNamespace(name="student"))
    item = recordings.get_student_live_classes(db, student)["items"][0]
    assert item["recording_available"] is False
    assert item["recording_id"] is None


def test_student_can_play_recording_linked_from_list(db, monkeypatch):
    from unittest.mock import Mock

    s3 = Mock()
    s3.generate_presigned_url.return_value = "https://example.test/signed-recording.mp4"
    monkeypatch.setattr(recordings.boto3, "client", lambda *_, **__: s3)
    student = SimpleNamespace(id="user-present", role=SimpleNamespace(name="student"))
    item = recordings.get_student_live_classes(db, student)["items"][0]
    playback = recordings.get_recording_details(db, student, item["recording_id"])
    assert playback["recording_id"] == "recording"
    assert playback["playback_url"] == "https://example.test/signed-recording.mp4"
    s3.head_object.assert_called_once_with(Bucket="bucket", Key="recordings/python.mp4")
    with pytest.raises(HTTPException) as exc:
        recordings.get_recording_details(
            db, SimpleNamespace(id="user-missing", role=student.role), item["recording_id"]
        )
    assert exc.value.status_code == 403


@pytest.mark.parametrize("role", ["student", "admin", "parent"])
def test_non_teachers_cannot_delete_even_with_matching_user_id(db, role):
    with pytest.raises(HTTPException) as exc:
        recordings.delete_teacher_recording(db, SimpleNamespace(id=OWNER.id, role=SimpleNamespace(name=role)), "recording")
    assert exc.value.status_code == 403
    assert db.get(LiveClassRecording, "recording").deleted_at is None


@pytest.mark.parametrize("recording_id,user_id", [("recording", "other-teacher"), ("missing", OWNER.id)])
def test_missing_or_unowned_recording_cannot_be_deleted(db, recording_id, user_id):
    with pytest.raises(HTTPException) as exc:
        recordings.delete_teacher_recording(db, SimpleNamespace(id=user_id, role=OWNER.role), recording_id)
    assert exc.value.status_code == 404
    assert db.get(LiveClassRecording, "recording").deleted_at is None


def test_processing_recording_cannot_be_deleted(db):
    db.get(LiveClassRecording, "recording").status = LiveClassRecordingStatus.PROCESSING
    db.commit()
    with pytest.raises(HTTPException) as exc:
        recordings.delete_teacher_recording(db, OWNER, "recording")
    assert exc.value.status_code == 409
    assert db.get(LiveClassRecording, "recording").deleted_at is None


def test_failed_recording_without_file_can_be_deleted_and_retried(db):
    recording = db.get(LiveClassRecording, "recording")
    recording.status = LiveClassRecordingStatus.FAILED
    recording.file_attachment = None
    db.commit()
    recordings.delete_teacher_recording(db, OWNER, recording.id)
    deleted_at = recording.deleted_at
    recordings.delete_teacher_recording(db, OWNER, recording.id)
    assert recording.deleted_at == deleted_at


def test_attendance_includes_absentees_departed_students_and_filters(db):
    report = get_class_attendance_service("class", OWNER, db)
    assert report.attendance_summary.model_dump() == {
        "class_size": 3, "attended": 1, "absent": 2, "attendance_rate": 33.0,
    }
    students = {row.student_profile_id: row for row in report.students}
    assert students["missing"].attendance_status == "ABSENT"
    assert students["registered"].attendance_status == "ABSENT"
    assert students["present"].time_attended_seconds == 3000
    filtered = get_class_attendance_service("class", OWNER, db, attendance_status="ABSENT")
    assert filtered.total_students == 2
    assert get_class_attendance_service("class", OWNER, db, search="present").total_students == 1


def test_attendance_sums_connection_sessions_without_double_counting_gaps(db):
    for offset, duration in [(0, 600), (20, 900)]:
        db.add(LiveClassParticipantSession(
            participant_id="present-participant", joined_at=START + timedelta(minutes=offset),
            left_at=START + timedelta(minutes=offset, seconds=duration), duration_seconds=duration,
        ))
    db.commit()
    report = get_class_attendance_service("class", OWNER, db)
    assert next(row for row in report.students if row.student_profile_id == "present").time_attended_seconds == 1500


def test_other_teachers_cannot_read_attendance(db):
    with pytest.raises(HTTPException) as exc:
        get_class_attendance_service("class", SimpleNamespace(id="other", role=OWNER.role), db)
    assert exc.value.status_code == 404


def test_delete_route_requires_authentication():
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: None
    with TestClient(app) as client:
        assert client.delete("/student/live-classes/recordings/recording").status_code in {401, 403}


def test_delete_route_calls_service_with_authenticated_user(monkeypatch):
    # Run the route with a stub service, avoiding SQLite sessions across threads.
    calls = []
    monkeypatch.setattr("app.api.student_live_class_router.delete_teacher_recording", lambda **kwargs: calls.append(kwargs) or {"message": "deleted"})
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: "isolated-db"
    app.dependency_overrides[get_current_user] = lambda: OWNER
    with TestClient(app) as client:
        assert client.delete("/student/live-classes/recordings/recording").json() == {"message": "deleted"}
    assert calls == [{"db": "isolated-db", "user": OWNER, "recording_id": "recording"}]
