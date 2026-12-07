
import logging
from datetime import datetime, timezone

from fastapi import HTTPException, status
from livekit import api
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.file_attachment_model import FileAttachment, FileAttachmentScope, UploadedFileType
from app.models.live_class_model import LiveClass
from app.models.live_class_recording_model import (
    LiveClassRecording,
    LiveClassRecordingStatus,
    LiveClassRecordingTrigger,
)
from app.models.live_class_session_model import (
    LiveClassSession,
    LiveClassSessionStatus,
)
from app.services.s3_service import S3Service, S3ConfigError
from app.services.live_class_services.livekit_service import get_livekit_config

logger = logging.getLogger(__name__)


def _recording_failure_message(code: str = "", message: str = "") -> str:
    """Explain provider failures without exposing credentials or raw requests."""
    reason = message.lower()
    if any(value in reason for value in (
        "expiredtoken", "invalidaccesskeyid", "signaturedoesnotmatch",
        "invalidtoken", "security token included in the request is invalid",
    )):
        return "Recording storage credentials were rejected. Update the backend's AWS recording credentials and retry."
    if any(value in reason for value in ("nosuchbucket", "permanentredirect", "authorizationheadermalformed")):
        return "The recording storage bucket or region is incorrect. Check the backend's S3 recording settings."
    if "s3" in reason or "accessdenied" in reason:
        return "Recording storage access was denied or unavailable. Check S3 write permissions and the bucket configuration."
    if code == "resource_exhausted" or any(value in reason for value in ("quota", "billing", "credits", "egress limit")):
        return "LiveKit's recording quota or billing limit has been reached. Check the project's recording limits before retrying."
    if code == "not_found":
        return "LiveKit could not find the active classroom. Rejoin the class before starting a recording."
    if code in {"unauthenticated", "permission_denied"}:
        return "LiveKit rejected recording access. Check the backend's LiveKit project credentials and recording permissions."
    if code in {"unavailable", "unimplemented"}:
        return "LiveKit's recording service is unavailable. Check Egress availability for this deployment and retry."
    if code in {"deadline_exceeded", "canceled"}:
        return "LiveKit did not confirm the recording in time. Check the project's Egress jobs before retrying."
    if code in {"invalid_argument", "failed_precondition"}:
        return "LiveKit rejected the recording configuration. Check the room, Egress configuration and recording storage settings."
    return "LiveKit recording failed. Check the backend logs and the project's Egress jobs for the cause."


def _utc_now_naive() -> datetime:
    """Return UTC time without timezone information for MySQL DateTime."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _livekit_api_url() -> str:
    """Convert the LiveKit WebSocket URL into its HTTP API URL."""
    url = get_livekit_config()[0].rstrip("/")

    if url.startswith("wss://"):
        return "https://" + url[len("wss://"):]

    if url.startswith("ws://"):
        return "http://" + url[len("ws://"):]

    return url


def _get_livekit_client() -> api.LiveKitAPI:
    return api.LiveKitAPI(
        url=_livekit_api_url(),
        api_key=settings.LIVEKIT_API_KEY,
        api_secret=settings.LIVEKIT_API_SECRET,
    )


def _recording_object_key(recording: LiveClassRecording) -> str:
    """Build a deterministic S3 key from the persisted recording ID."""
    return (
        f"live-class-recordings/"
        f"{recording.live_class_id}/"
        f"{recording.id}.mp4"
    )


async def start_live_class_recording(
    db: Session,
    live_class_id: str,
    trigger_type: LiveClassRecordingTrigger,
) -> LiveClassRecording:
    """
    Start recording an active LiveKit room.

    Call only after teacher/admin authorization.
    Never call this function from the student join/leave flow.
    """

    # Lock the active session to help prevent concurrent start requests.
    live_session = db.scalar(
        select(LiveClassSession)
        .where(
            LiveClassSession.live_class_id == live_class_id,
            LiveClassSession.status == LiveClassSessionStatus.LIVE,
        )
        .order_by(LiveClassSession.started_at.desc())
        .with_for_update()
    )

    if live_session is None or not live_session.provider_room_name:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The live class does not have an active LiveKit session.",
        )

    if trigger_type == LiveClassRecordingTrigger.AUTOMATIC:
        # Reconnects and repeated webhooks must not start another recording.
        previous = db.scalar(
            select(LiveClassRecording).where(
                LiveClassRecording.live_class_session_id == live_session.id,
                LiveClassRecording.status != LiveClassRecordingStatus.FAILED,
            ).limit(1)
        )
        if previous is not None:
            db.commit()
            return previous

    existing_recording = db.scalar(
        select(LiveClassRecording)
        .where(
            LiveClassRecording.live_class_id == live_class_id,
            LiveClassRecording.status == LiveClassRecordingStatus.PROCESSING,
        )
        .with_for_update()
    )

    if existing_recording is not None:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A recording is already processing for this live class.",
        )

    try:
        egress_credentials = S3Service().get_livekit_egress_credentials()
    except Exception as exc:
        db.rollback()
        logger.error("LiveKit Egress S3 configuration is incomplete.")
        raise HTTPException(
            status_code=500,
            detail="LiveKit recording storage is not configured.",
        ) from exc

    # Reserve the recording row before calling LiveKit.
    # The ID must exist before we construct the S3 object key.
    recording = LiveClassRecording(
        live_class_id=live_class_id,
        live_class_session_id=live_session.id,
        provider_recording_id=None,
        status=LiveClassRecordingStatus.PROCESSING,
        trigger_type=trigger_type,
        started_at=_utc_now_naive(),
    )

    try:
        db.add(recording)
        db.commit()
        db.refresh(recording)
    except Exception:
        db.rollback()
        logger.exception(
            "Could not reserve recording row for live class %s",
            live_class_id,
        )
        raise

    object_key = _recording_object_key(recording)

    s3_upload_kwargs = {
        "bucket": egress_credentials["bucket"],
        "region": egress_credentials["region"],
        "access_key": egress_credentials["access_key"],
        "secret": egress_credentials["secret"],
    }

    if egress_credentials.get("session_token"):
        s3_upload_kwargs["session_token"] = (
            egress_credentials["session_token"]
        )

    try:
        async with _get_livekit_client() as lkapi:
            egress_info = await lkapi.egress.start_room_composite_egress(
                api.RoomCompositeEgressRequest(
                    room_name=live_session.provider_room_name,
                    layout="speaker",
                    file_outputs=[
                        api.EncodedFileOutput(
                            file_type=api.EncodedFileType.MP4,
                            filepath=object_key,
                            s3=api.S3Upload(**s3_upload_kwargs),
                        )
                    ],
                )
            )
            if not egress_info.egress_id:
                raise RuntimeError("LiveKit did not return an Egress ID.")
            if egress_info.status in {api.EGRESS_FAILED, api.EGRESS_ABORTED}:
                # Some Egress failures are returned as a job instead of an API
                # exception. Preserve its ID so support can find the failed job.
                recording.provider_recording_id = egress_info.egress_id
                raise RuntimeError(egress_info.error or "LiveKit returned a failed recording job.")
    except Exception as exc:
        error_message = _recording_failure_message(
            getattr(exc, "code", ""), getattr(exc, "message", str(exc)),
        )
        logger.exception(
            "LiveKit failed to start recording for class %s",
            live_class_id,
        )

        try:
            failed_recording = db.get(
                LiveClassRecording,
                recording.id,
            )

            if failed_recording is not None:
                failed_recording.status = LiveClassRecordingStatus.FAILED
                failed_recording.error_message = error_message
                failed_recording.ended_at = _utc_now_naive()
                db.commit()
        except Exception:
            db.rollback()
            logger.exception(
                "Could not update failed recording %s",
                recording.id,
            )

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=error_message,
        ) from exc

    # Egress has started. Persist its ID so it can be stopped later.
    try:
        recording.provider_recording_id = egress_info.egress_id
        db.commit()
        db.refresh(recording)
    except Exception as exc:
        db.rollback()
        logger.exception(
            "Egress started, but its ID could not be saved for class %s. "
            "Egress ID: %s",
            live_class_id,
            egress_info.egress_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "LiveKit started recording, but the recording ID could "
                "not be saved. Check LiveKit Egress before retrying."
            ),
        ) from exc

    return recording


async def stop_live_class_recording(
    db: Session,
    live_class_id: str,
) -> LiveClassRecording:
    """
    Request that LiveKit stop recording.

    The recording remains PROCESSING until completion is confirmed,
    the S3 object is verified, and its FileAttachment is created.
    """

    recording = db.scalar(
        select(LiveClassRecording)
        .where(
            LiveClassRecording.live_class_id == live_class_id,
            LiveClassRecording.status == LiveClassRecordingStatus.PROCESSING,
        )
        .order_by(LiveClassRecording.started_at.desc())
        .with_for_update()
    )

    if recording is None:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active recording was found for this live class.",
        )

    if recording.ended_at is not None:
        db.commit()
        return recording

    if not recording.provider_recording_id:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The recording has not received a LiveKit Egress ID yet.",
        )

    try:
        async with _get_livekit_client() as lkapi:
            await lkapi.egress.stop_egress(
                api.StopEgressRequest(
                    egress_id=recording.provider_recording_id
                )
            )

        recording.ended_at = _utc_now_naive()
        # Egress still needs to finish the MP4 and upload it to S3.
        db.commit()
        db.refresh(recording)

        return recording

    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.exception(
            "Failed to request recording stop for class %s",
            live_class_id,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="LiveKit could not stop the recording.",
        ) from exc


def _provider_time(value: int) -> datetime | None:
    return datetime.fromtimestamp(value / 1_000_000_000, timezone.utc).replace(tzinfo=None) if value else None


def _file_results(info: api.EgressInfo) -> list:
    # LiveKit servers can return the original singular result even with a
    # current Python SDK. Protobuf does not copy it into file_results.
    results = list(info.file_results)
    if info.HasField("file"):
        results.append(info.file)
    return results


def apply_egress_update(db: Session, info: api.EgressInfo) -> LiveClassRecording | None:
    """Reconcile signed webhook/API results; only expose files verified in S3."""
    if not info.egress_id:
        return None
    recording = db.scalar(select(LiveClassRecording).where(
        LiveClassRecording.provider_recording_id == info.egress_id,
    ).with_for_update())
    if recording is None and info.room_name:
        # A webhook can arrive before the start API response is persisted.
        candidate = db.scalar(select(LiveClassRecording).join(
            LiveClassSession, LiveClassRecording.live_class_session_id == LiveClassSession.id,
        ).where(
            LiveClassSession.provider_room_name == info.room_name,
            LiveClassRecording.provider_recording_id.is_(None),
            LiveClassRecording.status == LiveClassRecordingStatus.PROCESSING,
        ).with_for_update())
        paths = [item.filename for item in _file_results(info)]
        paths.extend(item.filepath for item in info.room_composite.file_outputs)
        if candidate is not None and _recording_object_key(candidate) in paths:
            recording = candidate
            recording.provider_recording_id = info.egress_id
    if recording is None or recording.deleted_at is not None:
        return None
    # Ignore duplicate/delayed updates after reaching a terminal state.
    if recording.status == LiveClassRecordingStatus.SAVED:
        return recording
    if recording.status == LiveClassRecordingStatus.FAILED and info.status not in {
        api.EGRESS_COMPLETE, api.EGRESS_LIMIT_REACHED,
    }:
        return recording

    if info.started_at:
        recording.started_at = _provider_time(info.started_at)
    if info.status in {api.EGRESS_FAILED, api.EGRESS_ABORTED}:
        recording.status = LiveClassRecordingStatus.FAILED
        recording.error_message = _recording_failure_message(message=info.error)
        recording.ended_at = _provider_time(info.ended_at) or _utc_now_naive()
    elif info.status in {api.EGRESS_COMPLETE, api.EGRESS_LIMIT_REACHED}:
        object_key = _recording_object_key(recording)
        file_result = next((item for item in _file_results(info) if item.filename == object_key), None)
        if file_result is None or info.backup_storage_used:
            recording.status = LiveClassRecordingStatus.FAILED
            recording.error_message = "LiveKit did not upload the recording to the configured S3 location."
            recording.ended_at = _provider_time(info.ended_at) or _utc_now_naive()
            return recording
        bucket = settings.AWS_EGRESS_S3_BUCKET or settings.AWS_S3_BUCKET_NAME
        region = settings.AWS_EGRESS_REGION or settings.AWS_REGION
        metadata = S3Service(bucket_name=bucket, region_name=region).get_file_metadata(object_key)
        if metadata.get("ContentLength", 0) <= 0:
            raise S3ConfigError("The uploaded recording is empty.")
        live_class = db.get(LiveClass, recording.live_class_id)
        attachment = db.scalar(select(FileAttachment).where(FileAttachment.s3_key == object_key))
        if attachment is None:
            attachment = FileAttachment(
                scope=FileAttachmentScope.LIVE_CLASS_RECORDING,
                owner_id=recording.id,
                course_id=live_class.course_id,
                uploaded_by=live_class.teacher_profile.user_id,
                file_name=f"{recording.id}.mp4",
                original_file_name=f"{recording.id}.mp4",
                file_type=UploadedFileType.VIDEO,
                mime_type="video/mp4",
                s3_bucket=bucket,
                s3_key=object_key,
                file_size=metadata["ContentLength"],
            )
            db.add(attachment)
            db.flush()
        recording.file_attachment_id = attachment.id
        recording.file_attachment = attachment
        recording.started_at = _provider_time(file_result.started_at) or recording.started_at
        recording.ended_at = _provider_time(file_result.ended_at or info.ended_at) or _utc_now_naive()
        recording.duration_seconds = max(0, int(file_result.duration / 1_000_000_000))
        recording.available_at = _utc_now_naive()
        recording.error_message = None
        recording.status = LiveClassRecordingStatus.SAVED
    elif info.status == api.EGRESS_ENDING and recording.ended_at is None:
        recording.ended_at = _utc_now_naive()
    return recording


async def get_live_class_recording_status(db: Session, live_class_id: str) -> dict:
    """Polling also recovers completion when a webhook was missed."""
    recording = db.scalar(select(LiveClassRecording).where(
        LiveClassRecording.live_class_id == live_class_id,
        LiveClassRecording.deleted_at.is_(None),
    ).order_by(LiveClassRecording.created_at.desc(), LiveClassRecording.started_at.desc()).limit(1))
    if recording is None:
        return {"recording": None, "state": "IDLE"}
    state = str(recording.status)
    if recording.status in {LiveClassRecordingStatus.PROCESSING, LiveClassRecordingStatus.FAILED}:
        if recording.status == LiveClassRecordingStatus.PROCESSING:
            state = "STOPPING" if recording.ended_at else "STARTING"
        if recording.provider_recording_id:
            try:
                async with _get_livekit_client() as client:
                    result = await client.egress.list_egress(api.ListEgressRequest(
                        egress_id=recording.provider_recording_id,
                    ))
                if result.items:
                    info = result.items[0]
                    recording = apply_egress_update(db, info)
                    db.commit()
                    state = str(recording.status) if recording.status != LiveClassRecordingStatus.PROCESSING else {
                        api.EGRESS_STARTING: "STARTING",
                        api.EGRESS_ACTIVE: "ACTIVE",
                        api.EGRESS_ENDING: "STOPPING",
                    }.get(info.status, str(recording.status))
                    if recording.ended_at and state == "ACTIVE":
                        state = "STOPPING"
            except Exception as exc:
                db.rollback()
                logger.exception("Unable to reconcile recording for class %s", live_class_id)
                raise HTTPException(502, "Unable to verify recording status. Please retry.") from exc
    return {"recording": recording, "state": state}
