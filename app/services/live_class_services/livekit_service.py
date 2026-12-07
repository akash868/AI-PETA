from datetime import timedelta
from uuid import uuid4
import logging
import json
from fastapi import HTTPException, status
from livekit import api
 
from app.core.config import settings
from app.services.s3_service import S3ConfigError
logger = logging.getLogger(__name__)

def get_livekit_egress_credentials(self) -> dict[str, str]:
        """
        Return credentials for LiveKit Egress.
        Keep the returned values in memory only; never log them.
        """
        try:
            import boto3
        except ImportError as exc:
            raise S3ConfigError(
                "The boto3 package is required for S3 storage."
            ) from exc

        credentials = self._load_credentials(boto3)

        access_key = credentials.get("aws_access_key_id")
        secret_key = credentials.get("aws_secret_access_key")
        session_token = credentials.get("aws_session_token")

        if not access_key or not secret_key:
            raise S3ConfigError(
                "Explicit AWS access and secret keys are required "
                "for this LiveKit Egress configuration."
            )

        result = {
            "access_key": access_key,
            "secret": secret_key,
        }

        if session_token:
            result["session_token"] = session_token

        return result

def get_livekit_config() -> tuple[str, str, str]:
    livekit_url = (settings.LIVEKIT_URL or "").strip()
    api_key = (settings.LIVEKIT_API_KEY or "").strip()
    api_secret = (settings.LIVEKIT_API_SECRET or "").strip()
 
    if not livekit_url or not api_key or not api_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LiveKit is not configured on the server",
        )
 
    # Do not print the API key or secret.
    return livekit_url, api_key, api_secret
 
 
def generate_join_token(
    *,
    identity: str,
    display_name: str,
    room_name: str,
    can_publish: bool = True,
    is_teacher: bool = False,
) -> str:
    _, api_key, api_secret = get_livekit_config()
 
    token = (
        api.AccessToken(api_key, api_secret)
        .with_identity(identity)
        .with_name(display_name)
        # Server-issued role used by classroom clients to accept instructor
        # whiteboard updates. Do not grant can_update_own_metadata to clients.
        .with_metadata(json.dumps({"classroom_role": "instructor" if is_teacher else "student"}))
        .with_ttl(timedelta(minutes=15))
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room_name,
                can_publish=can_publish,
                can_subscribe=True,
                can_publish_data=True,
                can_update_own_metadata=False,
                room_admin=is_teacher,
                room_create=False,
                room_list=False,
                room_record=False,
            )
        )
    )
 
    return token.to_jwt()
 
 
async def create_livekit_room(room_name: str) -> dict:
    livekit_url, api_key, api_secret = get_livekit_config()
 
    # The server API uses HTTPS; browser clients use WSS.
    api_url = livekit_url.replace("wss://", "https://", 1)
 
    client = api.LiveKitAPI(
        api_url,
        api_key=api_key,
        api_secret=api_secret,
    )
 
    try:
        room = await client.room.create_room(
            api.CreateRoomRequest(
                name=room_name,
                empty_timeout=300,
                max_participants=100,
            )
        )
 
        return {
            "room_name": room.name,
            "room_sid": room.sid,
        }
    finally:
        await client.aclose()
 
async def remove_participant_and_check_room(
    room_name: str,
    identity: str,
) -> tuple[bool, int]:
    livekit_url, api_key, api_secret = get_livekit_config()
 
    api_url = livekit_url.replace("wss://", "https://", 1)
 
    client = api.LiveKitAPI(
        url=api_url,
        api_key=api_key,
        api_secret=api_secret,
    )
 
    try:
        # First, get the actual participants in the room.
        before = await client.room.list_participants(
            api.ListParticipantsRequest(room=room_name)
        )
 
        before_identities = [
            participant.identity
            for participant in before.participants
        ]
 
        logger.info(
            "Before leave: room=%s, requested_identity=%s, "
            "room_identities=%s",
            room_name,
            identity,
            before_identities,
        )
 
        # Remove only if the participant is actually present.
        if identity in before_identities:
            try:
                await client.room.remove_participant(
                    api.RoomParticipantIdentity(
                        room=room_name,
                        identity=identity,
                    )
                )
            except Exception:
                logger.exception(
                    "Could not remove participant. "
                    "room=%s, identity=%s",
                    room_name,
                    identity,
                )
 
        # Verify actual occupancy after the removal attempt.
        after = await client.room.list_participants(
            api.ListParticipantsRequest(room=room_name)
        )
 
        remaining_count = len(after.participants)
 
        logger.info(
            "After leave: room=%s, remaining_count=%s, "
            "room_identities=%s",
            room_name,
            remaining_count,
            [p.identity for p in after.participants],
        )
 
        return remaining_count == 0, remaining_count
 
    finally:
        await client.aclose()

async def get_livekit_room_participant_count(
    room_name: str,
) -> int:
    
    if not room_name:
        raise ValueError("LiveKit room name is required")

    livekit_url, api_key, api_secret = get_livekit_config()

    if livekit_url.startswith("wss://"):
        api_url = livekit_url.replace("wss://", "https://", 1)
    elif livekit_url.startswith("ws://"):
        api_url = livekit_url.replace("ws://", "http://", 1)
    else:
        api_url = livekit_url

    client = api.LiveKitAPI(
        url=api_url,
        api_key=api_key,
        api_secret=api_secret,
    )

    try:
        try:
            response = await client.room.list_participants(
                api.ListParticipantsRequest(room=room_name)
            )
        except Exception as exc:
            error_code = str(getattr(exc, "code", "")).lower()
            error_message = str(
                getattr(exc, "message", str(exc))
            ).lower()

            confirmed_missing = (
                "not_found" in error_code
                or "room does not exist" in error_message
                or "requested room" in error_message
            )

            if confirmed_missing:
                return 0

            raise

        participants = getattr(response, "participants", None)

        if participants is None:
            raise RuntimeError(
                "LiveKit did not return a participant list"
            )

        return len(participants)

    finally:
        await client.aclose()
 
async def start_livekit_recording(
    room_name: str,
    s3_bucket: str,
    s3_region: str,
    s3_access_key: str,
    s3_secret_key: str,
) -> dict:
    """
    Start recording a LiveKit room as MP4 directly into S3.

    The caller must ensure the room exists and that the teacher
    is authorized to start recording.
    """
    if not room_name:
        raise HTTPException(
            status_code=400,
            detail="LiveKit room name is required.",
        )

    if not all(
        [
            s3_bucket,
            s3_region,
            s3_access_key,
            s3_secret_key,
        ]
    ):
        raise HTTPException(
            status_code=500,
            detail="LiveKit recording storage configuration is incomplete.",
        )

    object_key = (
        f"live-class-recordings/{uuid4().hex}.mp4"
    )

    livekit_url = settings.LIVEKIT_URL
    api_url = livekit_url.replace("wss://", "https://", 1).replace(
        "ws://", "http://", 1
    )

    try:
        async with api.LiveKitAPI(
            url=api_url,
            api_key=settings.LIVEKIT_API_KEY,
            api_secret=settings.LIVEKIT_API_SECRET,
        ) as lkapi:
            result = await lkapi.egress.start_egress(
                api.StartEgressRequest(
                    room_name=room_name,
                    template=api.TemplateSource(layout="grid"),
                    outputs=[
                        api.Output(
                            file=api.FileOutput(
                                file_type=api.EncodedFileType.MP4,
                                filepath=object_key,
                            )
                        )
                    ],
                    storage=api.StorageConfig(
                        s3=api.S3Upload(
                            bucket=s3_bucket,
                            region=s3_region,
                            access_key=s3_access_key,
                            secret=s3_secret_key,
                        )
                    ),
                )
            )

        if not result.egress_id:
            raise RuntimeError(
                "LiveKit did not return an Egress ID."
            )

        logger.info(
            "LiveKit recording started: room=%s egress_id=%s",
            room_name,
            result.egress_id,
        )

        return {
            "egress_id": result.egress_id,
            "room_name": room_name,
            "object_key": object_key,
            "status": str(result.status),
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(
            "Failed to start LiveKit recording for room %s",
            room_name,
        )
        raise HTTPException(
            status_code=502,
            detail="Unable to start the LiveKit recording.",
        ) from exc


async def stop_livekit_recording(
    egress_id: str,
) -> dict:
    """
    Request that LiveKit stop an active recording.

    This does not itself guarantee that the final S3 object
    is already available.
    """
    if not egress_id:
        raise HTTPException(
            status_code=400,
            detail="Egress ID is required.",
        )

    livekit_url = settings.LIVEKIT_URL
    api_url = livekit_url.replace("wss://", "https://", 1).replace(
        "ws://", "http://", 1
    )

    try:
        async with api.LiveKitAPI(
            url=api_url,
            api_key=settings.LIVEKIT_API_KEY,
            api_secret=settings.LIVEKIT_API_SECRET,
        ) as lkapi:
            result = await lkapi.egress.stop_egress(
                api.StopEgressRequest(
                    egress_id=egress_id,
                )
            )

        logger.info(
            "LiveKit recording stop requested: egress_id=%s",
            egress_id,
        )

        return {
            "egress_id": result.egress_id,
            "status": str(result.status),
        }

    except Exception as exc:
        logger.exception(
            "Failed to stop LiveKit recording: egress_id=%s",
            egress_id,
        )
        raise HTTPException(
            status_code=502,
            detail="Unable to stop the LiveKit recording.",
        ) from exc
