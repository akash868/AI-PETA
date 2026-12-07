import logging
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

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
    remove_participant_and_check_room,
)

logger = logging.getLogger(__name__)


def _utc_now_naive() -> datetime:
    
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _as_utc_naive(value: datetime) -> datetime:
    
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    return value


def _http_error(code: int, message: str):
    raise HTTPException(status_code=code, detail=message)


def _role_name(user) -> str:
    
    role = getattr(user, "role", None)

    if isinstance(role, str):
        return role.lower()

    return str(
        getattr(role, "name", None)
        or getattr(role, "value", None)
        or ""
    ).lower()


def _get_leave_participant(
    db: Session,
    live_class: LiveClass,
    current_user,
) -> LiveClassParticipant:
    
    role_name = _role_name(current_user)
    participant = None

    if role_name == "teacher":
        teacher = db.scalar(
            select(TeacherProfile).where(
                TeacherProfile.user_id == current_user.id
            )
        )

        if teacher is None:
            _http_error(
                status.HTTP_403_FORBIDDEN,
                "Teacher profile not found for the current user",
            )

        if str(teacher.id) != str(live_class.teacher_profile_id):
            _http_error(
                status.HTTP_403_FORBIDDEN,
                "You are not the assigned teacher for this class",
            )

        participant = db.scalar(
            select(LiveClassParticipant)
            .where(
                LiveClassParticipant.live_class_id == live_class.id,
                LiveClassParticipant.teacher_profile_id == teacher.id,
                LiveClassParticipant.role
                == LiveClassParticipantRole.TEACHER,
            )
            .with_for_update()
        )

    elif role_name == "student":
        student = db.scalar(
            select(StudentProfile).where(
                StudentProfile.user_id == current_user.id
            )
        )

        if student is None:
            _http_error(
                status.HTTP_403_FORBIDDEN,
                "Student profile not found for the current user",
            )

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

        if (
            participant is not None
            and participant.status == LiveClassParticipantStatus.ABSENT
        ):
            _http_error(
                status.HTTP_403_FORBIDDEN,
                "You are marked absent and cannot leave this class",
            )

    else:
        _http_error(
            status.HTTP_403_FORBIDDEN,
            "Only the assigned teacher or an assigned student can leave",
        )

    if participant is None:
        _http_error(
            status.HTTP_403_FORBIDDEN,
            "You are not assigned to this live class",
        )

    return participant


def _close_active_connection(
    connection: LiveClassParticipantSession,
    now: datetime,
) -> None:
    
    if connection.status != ParticipantConnectionStatus.ACTIVE:
        return

    joined_at = _as_utc_naive(connection.joined_at)

    connection.status = ParticipantConnectionStatus.LEFT
    connection.left_at = now
    connection.duration_seconds = max(
        0,
        int((now - joined_at).total_seconds()),
    )


async def leave_live_class(
    db: Session,
    class_id: str,
    current_user,
):
    
    now = _utc_now_naive()

    try:
        # Lock the class row to reduce conflicts between simultaneous
        # leave requests.
        live_class = db.scalar(
            select(LiveClass)
            .where(LiveClass.id == class_id)
            .with_for_update()
        )

        if live_class is None:
            _http_error(
                status.HTTP_404_NOT_FOUND,
                "Live class not found",
            )

        # Do not change an already completed or cancelled class.
        if live_class.status in (
            LiveClassStatus.COMPLETED,
            LiveClassStatus.CANCELLED,
        ):
            return {
                "live_class_id": live_class.id,
                "status": live_class.status.value,
                "session_status": None,
                "room_empty": None,
                "completed": (
                    live_class.status == LiveClassStatus.COMPLETED
                ),
                "ended_at": live_class.ended_at,
                "message": (
                    "Live class is already completed"
                    if live_class.status == LiveClassStatus.COMPLETED
                    else "Live class has been cancelled"
                ),
            }

        participant = _get_leave_participant(
            db=db,
            live_class=live_class,
            current_user=current_user,
        )

        # Find the latest meeting session.
        live_session = db.scalar(
            select(LiveClassSession)
            .where(
                LiveClassSession.live_class_id == live_class.id
            )
            .order_by(LiveClassSession.created_at.desc())
            .limit(1)
            .with_for_update()
        )

        if live_session is None or not live_session.provider_room_name:
            db.commit()

            return {
                "live_class_id": live_class.id,
                "status": live_class.status.value,
                "session_status": (
                    live_session.status.value
                    if live_session is not None
                    else None
                ),
                "room_empty": None,
                "completed": False,
                "ended_at": live_class.ended_at,
                "message": (
                    "No LiveKit room was found. "
                    "Class completion was not changed."
                ),
            }

        room_name = live_session.provider_room_name
        identity = str(current_user.id)

        # Find the participant's active connection in this session.
        connection = db.scalar(
            select(LiveClassParticipantSession)
            .where(
                LiveClassParticipantSession.participant_id
                == participant.id,
                LiveClassParticipantSession.live_class_session_id
                == live_session.id,
                LiveClassParticipantSession.status
                == ParticipantConnectionStatus.ACTIVE,
            )
            .order_by(
                LiveClassParticipantSession.joined_at.desc()
            )
            .limit(1)
            .with_for_update()
        )

        if connection is not None:
            _close_active_connection(connection, now)
            db.flush()

        # Do not change participant attendance if another active
        # connection for this participant remains in this session.
        other_active_connection_id = db.scalar(
            select(LiveClassParticipantSession.id)
            .where(
                LiveClassParticipantSession.participant_id
                == participant.id,
                LiveClassParticipantSession.live_class_session_id
                == live_session.id,
                LiveClassParticipantSession.status
                == ParticipantConnectionStatus.ACTIVE,
            )
            .limit(1)
        )

        if other_active_connection_id is None:
            scheduled_end_at = _as_utc_naive(live_class.end_at)
            if now < scheduled_end_at:
                participant.status = (
                    LiveClassParticipantStatus.LEFT_EARLY
                )
            else:
                participant.status = LiveClassParticipantStatus.LEFT

            participant.left_at = now
            participant.is_present = False

        # Save departure information before checking LiveKit.
        db.flush()

        try:
            room_empty, remaining_count = (
                await remove_participant_and_check_room(
                    room_name=room_name,
                    identity=identity,
                )
            )

        except Exception:
            # An API/network error does not prove the room is empty.
            logger.exception(
                "Failed to verify LiveKit room occupancy: "
                "class_id=%s room=%s identity=%s",
                live_class.id,
                room_name,
                identity,
            )

            db.commit()

            return {
                "live_class_id": live_class.id,
                "status": live_class.status.value,
                "session_status": live_session.status.value,
                "room_empty": None,
                "remaining_participants": None,
                "completed": False,
                "ended_at": live_class.ended_at,
                "message": (
                    "Departure saved, but room occupancy could not "
                    "be verified. Class completion is deferred."
                ),
            }

        completed = False

        if room_empty and now >= _as_utc_naive(live_class.end_at):
            # An empty room during the scheduled session is temporary: both
            # teachers and students must be able to rejoin it.
            live_session.status = LiveClassSessionStatus.ENDED

            if live_session.ended_at is None:
                live_session.ended_at = now

            # Do not complete a class that never actually started.
            class_was_started = live_class.started_at is not None

            if (
                class_was_started
                and live_class.status == LiveClassStatus.LIVE
            ):
                live_class.status = LiveClassStatus.COMPLETED

                if live_class.ended_at is None:
                    live_class.ended_at = now

                completed = True

        db.commit()
        db.refresh(live_class)
        db.refresh(live_session)

        return {
            "live_class_id": live_class.id,
            "status": live_class.status.value,
            "session_status": live_session.status.value,
            "room_empty": room_empty,
            "remaining_participants": remaining_count,
            "completed": completed,
            "ended_at": live_class.ended_at,
            "message": (
                "All participants have left; live class completed"
                if completed
                else (
                    "Room is empty, but the class was not marked "
                    "completed; you can rejoin while the session is active"
                    if room_empty
                    else (
                        "You have left the class; "
                        "other participants remain"
                    )
                )
            ),
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Failed to leave live class: class_id=%s user_id=%s",
            class_id,
            getattr(current_user, "id", None),
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to leave the live class",
        ) from exc
