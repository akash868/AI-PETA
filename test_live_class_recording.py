"""Recording lifecycle regression tests. No LiveKit, AWS or production DB calls."""
import asyncio
import base64
import hashlib
import json
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from livekit import api
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.core.database import Base
from app.models.file_attachment_model import FileAttachment
from app.models.live_class_model import LiveClass, LiveClassStatus
from app.models.live_class_recording_model import (
    LiveClassRecording, LiveClassRecordingStatus as Status,
    LiveClassRecordingTrigger as Trigger,
)
from app.models.live_class_session_model import LiveClassSession, LiveClassSessionStatus
from app.models.live_class_participant_model import LiveClassParticipant, LiveClassParticipantRole
from app.models.teacher_profile_model import TeacherProfile
from app.services.live_class_services import live_class_recording_service as service
from app.services.s3_service import S3Service, S3ConfigError, S3ObjectNotFoundError
from app.api.livekit_webhook_router import livekit_webhook


class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.db.add(TeacherProfile(id="teacher", user_id="teacher-user", school_name="School"))
        self.db.add(LiveClass(
            id="class", title="Python", teacher_profile_id="teacher",
            created_by="teacher-user", course_id="course", subject_id="subject",
            status=LiveClassStatus.LIVE, start_at=datetime(2026, 11, 3, 10),
            end_at=datetime(2026, 11, 3, 11), record_automatically=True,
        ))
        self.db.add(LiveClassSession(
            id="session", live_class_id="class", provider_room_name="room",
            status=LiveClassSessionStatus.LIVE, started_at=datetime(2026, 11, 3, 10),
        ))
        self.db.add(LiveClassParticipant(
            id="participant", live_class_id="class", teacher_profile_id="teacher",
            role=LiveClassParticipantRole.TEACHER,
        ))
        self.db.commit()
        self.client = SimpleNamespace(egress=SimpleNamespace(
            start_room_composite_egress=AsyncMock(return_value=api.EgressInfo(egress_id="EG_test")),
            stop_egress=AsyncMock(return_value=api.EgressInfo(egress_id="EG_test", status=api.EGRESS_ENDING)),
            list_egress=AsyncMock(),
        ))
        context = AsyncMock()
        context.__aenter__.return_value = self.client
        self.enterContext(patch.object(service, "_get_livekit_client", return_value=context))
        self.enterContext(patch.object(S3Service, "get_livekit_egress_credentials", return_value={
            "bucket": "recordings-bucket", "region": "ap-southeast-2",
            "access_key": "test-key", "secret": "test-secret", "session_token": "test-token",
        }))
        self.metadata = self.enterContext(patch.object(S3Service, "get_file_metadata", return_value={
            "ContentLength": 8946, "ContentType": "video/mp4",
        }))
        self.enterContext(patch.object(service.settings, "AWS_EGRESS_S3_BUCKET", "recordings-bucket"))
        self.enterContext(patch.object(service.settings, "AWS_EGRESS_REGION", "ap-southeast-2"))

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def start(self, trigger=Trigger.MANUAL):
        return asyncio.run(service.start_live_class_recording(self.db, "class", trigger))

    def complete(self, recording, legacy=False, **kwargs):
        result = api.FileInfo(
            filename=service._recording_object_key(recording), size=8946,
            duration=1_196_028_209, started_at=1_793_686_843_177_064_419,
            ended_at=1_793_686_844_373_092_628,
        )
        info = api.EgressInfo(
            egress_id="EG_test", room_name="room", status=api.EGRESS_COMPLETE,
            **({"file": result} if legacy else {"file_results": [result]}),
        )
        for key, value in kwargs.items():
            setattr(info, key, value)
        return info

    def test_start_sends_mp4_s3_and_session_credentials_to_livekit(self):
        recording = self.start()
        request = self.client.egress.start_room_composite_egress.await_args.args[0]
        self.assertIsInstance(request, api.RoomCompositeEgressRequest)
        self.assertEqual(request.room_name, "room")
        self.assertEqual(request.file_outputs[0].filepath, service._recording_object_key(recording))
        self.assertEqual(request.file_outputs[0].s3.bucket, "recordings-bucket")
        self.assertEqual(request.file_outputs[0].s3.session_token, "test-token")
        self.assertEqual(recording.status, Status.PROCESSING)

    def test_duplicate_start_does_not_create_another_egress(self):
        self.start()
        with self.assertRaises(HTTPException) as caught:
            self.start()
        self.assertEqual(caught.exception.status_code, 409)
        self.client.egress.start_room_composite_egress.assert_awaited_once()

    def test_automatic_start_is_idempotent_even_after_manual_stop(self):
        recording = self.start(Trigger.AUTOMATIC)
        asyncio.run(service.stop_live_class_recording(self.db, "class"))
        repeated = self.start(Trigger.AUTOMATIC)
        self.assertEqual(recording.id, repeated.id)
        self.client.egress.start_room_composite_egress.assert_awaited_once()

    def test_stop_waits_for_upload_and_is_idempotent(self):
        recording = self.start()
        asyncio.run(service.stop_live_class_recording(self.db, "class"))
        asyncio.run(service.stop_live_class_recording(self.db, "class"))
        self.assertEqual(recording.status, Status.PROCESSING)
        self.assertIsNone(recording.file_attachment_id)
        self.client.egress.stop_egress.assert_awaited_once()

    def test_start_failure_does_not_block_retry(self):
        self.client.egress.start_room_composite_egress.side_effect = RuntimeError("unavailable")
        with self.assertRaises(HTTPException):
            self.start()
        self.assertEqual(self.db.scalar(select(LiveClassRecording)).status, Status.FAILED)
        self.client.egress.start_room_composite_egress.side_effect = None
        self.assertEqual(self.start().status, Status.PROCESSING)

    def test_provider_error_is_explained_in_response_and_saved_status(self):
        self.client.egress.start_room_composite_egress.side_effect = api.TwirpError(
            "resource_exhausted", "egress quota reached", status=429,
        )
        with self.assertRaises(HTTPException) as caught:
            self.start()
        recording = self.db.scalar(select(LiveClassRecording))
        self.assertIn("quota", caught.exception.detail)
        self.assertEqual(recording.error_message, caught.exception.detail)
        self.assertEqual(recording.status, Status.FAILED)
        self.assertIsNotNone(recording.ended_at)

    def test_failed_start_response_preserves_egress_id_and_allows_retry(self):
        self.client.egress.start_room_composite_egress.return_value = api.EgressInfo(
            egress_id="EG_failed", status=api.EGRESS_FAILED,
            error="upload failed: S3 AccessDenied",
        )
        with self.assertRaises(HTTPException) as caught:
            self.start()
        recording = self.db.scalar(select(LiveClassRecording))
        self.assertEqual(recording.provider_recording_id, "EG_failed")
        self.assertEqual(recording.status, Status.FAILED)
        self.assertIn("S3 write permissions", caught.exception.detail)
        self.client.egress.start_room_composite_egress.return_value = api.EgressInfo(egress_id="EG_retry")
        self.assertEqual(self.start().provider_recording_id, "EG_retry")

    def test_failed_job_reports_storage_cause_when_status_is_polled(self):
        recording = self.start()
        self.client.egress.list_egress.return_value = api.ListEgressResponse(items=[
            api.EgressInfo(egress_id="EG_test", status=api.EGRESS_FAILED, error="S3 ExpiredToken"),
        ])
        result = asyncio.run(service.get_live_class_recording_status(self.db, "class"))
        self.assertEqual(result["state"], "FAILED")
        self.assertIn("credentials were rejected", recording.error_message)

    def assert_saved(self, recording):
        self.assertEqual(recording.status, Status.SAVED)
        self.assertEqual(recording.duration_seconds, 1)
        self.assertEqual(recording.file_attachment.s3_bucket, "recordings-bucket")
        self.assertEqual(recording.file_attachment.s3_key, service._recording_object_key(recording))
        self.assertEqual(recording.file_attachment.file_size, 8946)
        self.assertIsNone(recording.error_message)

    def test_current_repeated_file_results_are_saved(self):
        recording = self.start()
        service.apply_egress_update(self.db, self.complete(recording))
        self.assert_saved(recording)

    def test_legacy_singular_file_is_saved(self):
        recording = self.start()
        service.apply_egress_update(self.db, self.complete(recording, legacy=True))
        self.assert_saved(recording)
        self.metadata.assert_called_once_with(service._recording_object_key(recording))

    def test_recording_rejected_by_old_result_check_can_be_recovered(self):
        recording = self.start()
        recording.status = Status.FAILED
        recording.error_message = "LiveKit did not upload the recording to the configured S3 location."
        self.db.commit()
        self.client.egress.list_egress.return_value = api.ListEgressResponse(items=[self.complete(recording, legacy=True)])
        result = asyncio.run(service.get_live_class_recording_status(self.db, "class"))
        self.assertEqual(result["state"], "SAVED")
        self.assert_saved(recording)

    def test_duplicate_or_delayed_events_do_not_duplicate_attachments(self):
        recording = self.start()
        info = self.complete(recording, legacy=True)
        service.apply_egress_update(self.db, info)
        self.db.commit()
        service.apply_egress_update(self.db, info)
        service.apply_egress_update(self.db, api.EgressInfo(egress_id="EG_test", status=api.EGRESS_ACTIVE))
        self.assertEqual(self.db.scalar(select(func.count()).select_from(FileAttachment)), 1)
        self.assert_saved(recording)

    def test_missing_s3_object_is_not_marked_saved(self):
        recording = self.start()
        self.metadata.side_effect = S3ObjectNotFoundError("not found")
        with self.assertRaises(S3ObjectNotFoundError):
            service.apply_egress_update(self.db, self.complete(recording, legacy=True))
        self.assertEqual(recording.status, Status.PROCESSING)
        self.assertIsNone(recording.file_attachment_id)

    def test_backup_storage_is_not_reported_as_an_s3_upload(self):
        recording = self.start()
        service.apply_egress_update(self.db, self.complete(recording, backup_storage_used=True))
        self.assertEqual(recording.status, Status.FAILED)
        self.metadata.assert_not_called()

    def test_completion_can_arrive_before_start_response_is_saved(self):
        recording = self.start()
        recording.provider_recording_id = None
        self.db.commit()
        service.apply_egress_update(self.db, self.complete(recording, legacy=True))
        self.assertEqual(recording.provider_recording_id, "EG_test")
        self.assert_saved(recording)

    def test_unknown_egress_cannot_claim_a_recording(self):
        recording = self.start()
        recording.provider_recording_id = None
        self.db.commit()
        info = self.complete(recording)
        info.file_results[0].filename = "unrelated.mp4"
        self.assertIsNone(service.apply_egress_update(self.db, info))
        self.metadata.assert_not_called()

    def test_missed_webhook_is_recovered_by_status_poll(self):
        recording = self.start()
        self.client.egress.list_egress.return_value = api.ListEgressResponse(items=[self.complete(recording, legacy=True)])
        result = asyncio.run(service.get_live_class_recording_status(self.db, "class"))
        self.assertEqual(result["state"], "SAVED")
        self.assert_saved(recording)

    def request(self, body, valid=True):
        digest = base64.b64encode(hashlib.sha256(body).digest()).decode()
        token = api.AccessToken("webhook-key", "webhook-secret-that-is-at-least-32-characters").with_ttl(
            timedelta(minutes=1),
        ).with_sha256(digest).to_jwt()
        async def receive():
            return {"type": "http.request", "body": body}
        return Request({"type": "http", "headers": [(b"authorization", token.encode() if valid else b"invalid")]}, receive)

    def webhook(self, event, valid=True):
        body = json.dumps(event).encode()
        with patch("app.api.livekit_webhook_router.get_livekit_config", return_value=(
            "wss://example.test", "webhook-key", "webhook-secret-that-is-at-least-32-characters",
        )):
            return asyncio.run(livekit_webhook(self.request(body, valid), self.db))

    def test_signed_legacy_completion_webhook_saves_recording(self):
        from google.protobuf.json_format import MessageToDict
        recording = self.start()
        response = self.webhook({"event": "egress_ended", "egressInfo": MessageToDict(self.complete(recording, legacy=True))})
        self.assertTrue(response["processed"])
        self.assert_saved(recording)

    def test_unsigned_egress_cannot_update_recordings(self):
        self.start()
        with self.assertRaises(HTTPException) as caught:
            self.webhook({"event": "egress_ended"}, valid=False)
        self.assertEqual(caught.exception.status_code, 401)
        self.metadata.assert_not_called()

    def test_signed_teacher_join_starts_automatic_recording_once(self):
        event = {"event": "participant_joined", "room": {"name": "room"}, "participant": {"identity": "teacher-user"}}
        self.webhook(event)
        self.webhook(event)
        self.client.egress.start_room_composite_egress.assert_awaited_once()
        self.assertEqual(self.db.scalar(select(LiveClassRecording)).trigger_type, Trigger.AUTOMATIC)


class EgressCredentialsTests(unittest.TestCase):
    def setUp(self):
        for name, value in {
            "AWS_EGRESS_ACCESS_KEY_ID": "", "AWS_EGRESS_SECRET_ACCESS_KEY": "",
            "AWS_EGRESS_SESSION_TOKEN": "", "AWS_EGRESS_S3_BUCKET": "", "AWS_EGRESS_REGION": "",
            "AWS_ACCESS_KEY_ID": "normal-key", "AWS_SECRET_ACCESS_KEY": "normal-secret",
            "AWS_SESSION_TOKEN": "normal-token", "AWS_S3_BUCKET_NAME": "normal-bucket",
            "AWS_REGION": "ap-southeast-2", "SECRET_NAME": None,
        }.items():
            self.enterContext(patch.object(service.settings, name, value))

    def test_existing_s3_configuration_is_used_without_dedicated_egress_settings(self):
        self.assertEqual(S3Service().get_livekit_egress_credentials(), {
            "access_key": "normal-key", "secret": "normal-secret", "session_token": "normal-token",
            "bucket": "normal-bucket", "region": "ap-southeast-2",
        })

    def test_dedicated_credentials_take_precedence(self):
        with patch.object(service.settings, "AWS_EGRESS_ACCESS_KEY_ID", "egress-key"), patch.object(
            service.settings, "AWS_EGRESS_SECRET_ACCESS_KEY", "egress-secret",
        ):
            result = S3Service().get_livekit_egress_credentials()
            self.assertEqual(result["access_key"], "egress-key")
            self.assertNotIn("session_token", result)

    def test_partial_dedicated_credentials_do_not_silently_fall_back(self):
        with patch.object(service.settings, "AWS_EGRESS_ACCESS_KEY_ID", "partial"):
            with self.assertRaises(S3ConfigError):
                S3Service().get_livekit_egress_credentials()


class RecordingErrorTests(unittest.TestCase):
    def test_errors_distinguish_room_access_storage_and_service_problems(self):
        cases = [
            ("not_found", "", "Rejoin"),
            ("permission_denied", "", "recording permissions"),
            ("permission_denied", "access denied", "recording permissions"),
            ("unavailable", "", "service is unavailable"),
            ("deadline_exceeded", "", "before retrying"),
            ("invalid_argument", "", "recording configuration"),
            ("", "NoSuchBucket", "bucket or region"),
            ("", "S3 InvalidAccessKeyId", "credentials were rejected"),
        ]
        for code, message, expected in cases:
            with self.subTest(code=code, message=message):
                self.assertIn(expected, service._recording_failure_message(code, message))

    def test_raw_provider_messages_are_not_exposed(self):
        private_value = "private-secret-from-provider"
        for code in ("unknown", "invalid_argument", "permission_denied"):
            with self.subTest(code=code):
                self.assertNotIn(private_value, service._recording_failure_message(code, private_value))


if __name__ == "__main__":
    unittest.main()
