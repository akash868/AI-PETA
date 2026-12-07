import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from livekit import api
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.live_class_model import LiveClass, LiveClassStatus
from app.models.live_class_session_model import (
    LiveClassSession,
    LiveClassSessionStatus,
)
from app.models.live_class_participant_model import (
    LiveClassParticipant,
    LiveClassParticipantRole,
    LiveClassParticipantStatus,
)
from app.models.live_class_participant_session_model import (
    LiveClassParticipantSession,
    ParticipantConnectionStatus,
)
from app.models.student_profile_model import StudentProfile
from app.models.teacher_profile_model import TeacherProfile
from app.services.live_class_services.livekit_service import (
    get_livekit_config,
    get_livekit_room_participant_count,
)
from app.models.live_class_recording_model import LiveClassRecordingTrigger
from app.services.live_class_services.live_class_recording_service import (
    apply_egress_update,
    start_live_class_recording,
)

router = APIRouter(
    prefix="/livekit",
    tags=["LiveKit Webhooks"],
)

logger = logging.getLogger(__name__)


def utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def normalize_utc_naive(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def finish_connection(
    connection: LiveClassParticipantSession,
    now: datetime,
    disconnected: bool = False,
) -> None:
    """Close an active connection exactly once."""
    if connection.status != ParticipantConnectionStatus.ACTIVE:
        return

    connection.status = (
        ParticipantConnectionStatus.DISCONNECTED
        if disconnected
        else ParticipantConnectionStatus.LEFT
    )
    connection.left_at = now

    joined_at = normalize_utc_naive(connection.joined_at)
    connection.duration_seconds = max(
        0,
        int((now - joined_at).total_seconds()),
    )


async def complete_class_if_room_empty(
    db: Session,
    session: LiveClassSession,
    now: datetime,
) -> bool:
    """
    Complete an empty class after its scheduled end, allowing earlier re-entry.
    """
    live_class = db.scalar(
        select(LiveClass)
        .where(LiveClass.id == session.live_class_id)
        .with_for_update()
    )

    if live_class is None:
        return False

    if live_class.status in (
        LiveClassStatus.COMPLETED,
        LiveClassStatus.CANCELLED,
    ):
        return live_class.status == LiveClassStatus.COMPLETED

    # Do not complete a class that has never actually started.
    if live_class.started_at is None:
        return False

    # A participant leaving (or LiveKit closing an idle room) must not end
    # the scheduled class while teachers and students can still return.
    if now < normalize_utc_naive(live_class.end_at):
        return False

    # A room may have been recreated when someone rejoined. A delayed event
    # from the old room must not complete the replacement meeting.
    latest_session_id = db.scalar(
        select(LiveClassSession.id)
        .where(LiveClassSession.live_class_id == live_class.id)
        .order_by(LiveClassSession.created_at.desc())
        .limit(1)
    )
    if latest_session_id != session.id:
        return False

    participant_count = await get_livekit_room_participant_count(
        session.provider_room_name
    )

    if participant_count != 0:
        return False

    # Lock and close this specific meeting session.
    locked_session = db.scalar(
        select(LiveClassSession)
        .where(LiveClassSession.id == session.id)
        .with_for_update()
    )

    if locked_session is None:
        return False

    locked_session.status = LiveClassSessionStatus.ENDED

    if locked_session.ended_at is None:
        locked_session.ended_at = now

    # End any stale ACTIVE connection rows associated with this session.
    active_connections = db.scalars(
        select(LiveClassParticipantSession)
        .where(
            LiveClassParticipantSession.live_class_session_id
            == locked_session.id,
            LiveClassParticipantSession.status
            == ParticipantConnectionStatus.ACTIVE,
        )
        .with_for_update()
    ).all()

    for connection in active_connections:
        finish_connection(
            connection=connection,
            now=now,
            disconnected=True,
        )

    live_class.status = LiveClassStatus.COMPLETED

    if live_class.ended_at is None:
        live_class.ended_at = now

    logger.info(
        "Live class completed after room became empty: class_id=%s",
        live_class.id,
    )

    return True


@router.post("/webhook")
async def livekit_webhook(
    request: Request,
    db: Session = Depends(get_db),
):
    body = await request.body()
    auth_header = request.headers.get("Authorization")

    if not auth_header:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing LiveKit webhook authorization header",
        )

    _, api_key, api_secret = get_livekit_config()

    try:
        receiver = api.WebhookReceiver(
            api.TokenVerifier(api_key, api_secret)
        )
        event = receiver.receive(
            body.decode("utf-8"),
            auth_header,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid LiveKit webhook signature",
        ) from exc

    event_type = getattr(event, "event", None)

    if event_type in {"egress_started", "egress_updated", "egress_ended"}:
        try:
            recording = apply_egress_update(db, event.egress_info)
            db.commit()
            return {"received": True, "processed": recording is not None, "event": event_type}
        except Exception as exc:
            db.rollback()
            logger.exception("Failed to reconcile LiveKit recording webhook")
            # Non-2xx requests are retried by LiveKit, including temporary S3 failures.
            raise HTTPException(503, "Unable to finalize recording. Retry delivery.") from exc

    if event_type not in {
        "participant_joined",
        "participant_left",
        "room_finished",
    }:
        return {
            "received": True,
            "processed": False,
            "event": event_type,
        }

    room = getattr(event, "room", None)
    participant_info = getattr(event, "participant", None)
    room_name = getattr(room, "name", None)
    identity = getattr(participant_info, "identity", None)

    if not room_name:
        return {"received": True, "processed": False}

    try:
        session = db.scalar(
            select(LiveClassSession)
            .where(
                LiveClassSession.provider_room_name == room_name
            )
            .with_for_update()
        )

        if session is None:
            return {
                "received": True,
                "processed": False,
                "reason": "No matching live-class session",
            }

        live_class = db.scalar(
            select(LiveClass)
            .where(LiveClass.id == session.live_class_id)
            .with_for_update()
        )

        if live_class is None:
            return {"received": True, "processed": False}

        now = utc_now_naive()

        if event_type == "room_finished":
            # A room-finished event is useful, but reconcile against
            # LiveKit's current room state before completing the class.
            completed = await complete_class_if_room_empty(
                db=db,
                session=session,
                now=now,
            )
            db.commit()

            return {
                "received": True,
                "processed": True,
                "event": event_type,
                "completed": completed,
            }

        if not identity:
            return {"received": True, "processed": False}

        # Map the LiveKit identity (application user ID) to a class
        # participant. Never create attendance for an unknown identity.
        student = db.scalar(
            select(StudentProfile).where(
                StudentProfile.user_id == identity
            )
        )

        participant = None

        if student is not None:
            participant = db.scalar(
                select(LiveClassParticipant)
                .where(
                    LiveClassParticipant.live_class_id == live_class.id,
                    LiveClassParticipant.student_profile_id == student.id,
                    LiveClassParticipant.role
                    == LiveClassParticipantRole.STUDENT,
                )
                .with_for_update()
            )
        else:
            teacher = db.scalar(
                select(TeacherProfile).where(
                    TeacherProfile.user_id == identity
                )
            )

            if teacher is not None:
                participant = db.scalar(
                    select(LiveClassParticipant)
                    .where(
                        LiveClassParticipant.live_class_id
                        == live_class.id,
                        LiveClassParticipant.teacher_profile_id
                        == teacher.id,
                        LiveClassParticipant.role
                        == LiveClassParticipantRole.TEACHER,
                    )
                    .with_for_update()
                )

        if participant is None:
            return {
                "received": True,
                "processed": False,
                "reason": "Participant is not assigned to this class",
            }

        if event_type == "participant_joined":
            # A delayed join event must not revive a completed class.
            if live_class.status in (
                LiveClassStatus.COMPLETED,
                LiveClassStatus.CANCELLED,
            ):
                return {
                    "received": True,
                    "processed": False,
                    "reason": "Class is already terminal",
                }

            active_connection = db.scalar(
                select(LiveClassParticipantSession)
                .where(
                    LiveClassParticipantSession.participant_id
                    == participant.id,
                    LiveClassParticipantSession.live_class_session_id
                    == session.id,
                    LiveClassParticipantSession.status
                    == ParticipantConnectionStatus.ACTIVE,
                )
                .order_by(
                    LiveClassParticipantSession.joined_at.desc()
                )
                .with_for_update()
            )

            # The join API normally creates this row before the client
            # connects. Create it here only if the webhook arrived first.
            if active_connection is None:
                db.add(
                    LiveClassParticipantSession(
                        participant_id=participant.id,
                        live_class_session_id=session.id,
                        status=ParticipantConnectionStatus.ACTIVE,
                        joined_at=now,
                    )
                )

            participant.status = LiveClassParticipantStatus.JOINED
            participant.is_present = True
            participant.left_at = None

            if participant.joined_at is None:
                participant.joined_at = now

            # The first successful authorized join starts the class.
            if live_class.status == LiveClassStatus.SCHEDULED:
                live_class.status = LiveClassStatus.LIVE

            if live_class.started_at is None:
                live_class.started_at = now

            if session.status in (
                LiveClassSessionStatus.CREATED,
                LiveClassSessionStatus.READY,
            ):
                session.status = LiveClassSessionStatus.LIVE

            if session.started_at is None:
                session.started_at = now

            db.commit()

            if (
                live_class.record_automatically
                and live_class.teacher_profile is not None
                and str(live_class.teacher_profile.user_id) == str(identity)
            ):
                await start_live_class_recording(
                    db, live_class.id, LiveClassRecordingTrigger.AUTOMATIC,
                )

            return {
                "received": True,
                "processed": True,
                "event": event_type,
            }

        # participant_left: update only an ACTIVE connection. This
        # makes duplicate leave events idempotent.
        connection = db.scalar(
            select(LiveClassParticipantSession)
            .where(
                LiveClassParticipantSession.participant_id
                == participant.id,
                LiveClassParticipantSession.live_class_session_id
                == session.id,
                LiveClassParticipantSession.status
                == ParticipantConnectionStatus.ACTIVE,
            )
            .order_by(
                LiveClassParticipantSession.joined_at.desc()
            )
            .with_for_update()
        )

        if connection is not None:
            finish_connection(
                connection=connection,
                now=now,
                disconnected=True,
            )

        # Don't overwrite a newer ACTIVE connection on a duplicate or
        # delayed event. Only change the participant if no connection
        # remains active for them in this meeting session.
        still_active = db.scalar(
            select(LiveClassParticipantSession.id)
            .where(
                LiveClassParticipantSession.participant_id
                == participant.id,
                LiveClassParticipantSession.live_class_session_id
                == session.id,
                LiveClassParticipantSession.status
                == ParticipantConnectionStatus.ACTIVE,
            )
            .limit(1)
        )

        if still_active is None:
            participant.status = LiveClassParticipantStatus.LEFT
            participant.left_at = now
            participant.is_present = False

        db.flush()

        completed = False

        try:
            completed = await complete_class_if_room_empty(
                db=db,
                session=session,
                now=now,
            )
        except Exception:
            # Save the disconnect information, but never complete a
            # class when the room's occupancy is unknown.
            logger.exception(
                "Unable to verify LiveKit room after participant_left: "
                "class_id=%s room=%s",
                live_class.id,
                room_name,
            )

        db.commit()

        return {
            "received": True,
            "processed": True,
            "event": event_type,
            "completed": completed,
        }

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        logger.exception(
            "LiveKit webhook processing failed: event=%s room=%s",
            event_type,
            room_name,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process LiveKit webhook",
        )
