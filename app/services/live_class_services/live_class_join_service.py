import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4
 
from fastapi import HTTPException, status
from livekit import api
from sqlalchemy import select
from sqlalchemy.orm import Session
 
from app.models.live_class_model import (
    LiveClass,
    LiveClassStatus,
)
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
from app.models.entitlement_model import (
    Entitlement,
    EntitlementStatus,
)
 
from app.services.live_class_services.livekit_service import (
    create_livekit_room,
    generate_join_token,
    get_livekit_config,
)
 
logger = logging.getLogger(__name__)
 
 
# --------------------------------------------------
# COMMON HELPERS
# --------------------------------------------------
 
def _http_error(code: int, message: str):
    raise HTTPException(status_code=code, detail=message)
 
 
def _utc_now_naive() -> datetime:
    """Return UTC time without timezone information."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
 
 
def _to_utc_naive(value: datetime | None) -> datetime | None:
    """Normalize a datetime to UTC-naive."""
    if value is None:
        return None
 
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
 
    return value
 
 
def _role_name(user) -> str:
    role = getattr(user, "role", None)
 
    if isinstance(role, str):
        return role.lower()
 
    return str(
        getattr(role, "name", None)
        or getattr(role, "value", None)
        or ""
    ).lower()
 
 
# --------------------------------------------------
# STUDENT HELPERS
# --------------------------------------------------
 
def _get_student_profile(
    db: Session,
    user,
) -> StudentProfile:
    student = db.scalar(
        select(StudentProfile).where(
            StudentProfile.user_id == user.id
        )
    )
 
    if student is None:
        _http_error(
            status.HTTP_403_FORBIDDEN,
            "Student profile not found",
        )
 
    return student
 
 
def _validate_student_access(
    db: Session,
    student: StudentProfile,
    live_class: LiveClass,
    now: datetime,
) -> None:
    entitlement = db.scalar(
        select(Entitlement).where(
            Entitlement.student_id == student.id,
            Entitlement.course_id == live_class.course_id,
            Entitlement.status == EntitlementStatus.ACTIVE,
            Entitlement.access_start_at <= now,
        )
    )
 
    if entitlement is None:
        _http_error(
            status.HTTP_403_FORBIDDEN,
            "You do not have active access to this course",
        )
 
    expires_at = _to_utc_naive(entitlement.access_expires_at)
 
    if expires_at is not None and expires_at <= now:
        _http_error(
            status.HTTP_403_FORBIDDEN,
            "Your course access has expired",
        )
 
 
# --------------------------------------------------
# SCHEDULE VALIDATION
# --------------------------------------------------
 
def _validate_join_window(
    live_class: LiveClass,
    now: datetime,
) -> None:
    start_at = _to_utc_naive(live_class.start_at)
    end_at = _to_utc_naive(live_class.end_at)
 
    if start_at is None or end_at is None:
        _http_error(
            status.HTTP_400_BAD_REQUEST,
            "The class schedule is incomplete",
        )
 
    if end_at <= start_at:
        _http_error(
            status.HTTP_400_BAD_REQUEST,
            "The class end time must be after its start time",
        )
 
    if now < start_at - timedelta(minutes=15):
        _http_error(
            status.HTTP_403_FORBIDDEN,
            "The class can be joined starting 15 minutes "
            "before its scheduled start time",
        )
 
    # Apply the end-time check to BOTH SCHEDULED and LIVE classes.
    if (
        live_class.status == LiveClassStatus.SCHEDULED
        and now >= live_class.end_at
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The scheduled class end time has passed",
        )
 
 
# --------------------------------------------------
# PARTICIPANT HELPERS
# --------------------------------------------------
 
def _get_teacher_participant(
    db: Session,
    live_class: LiveClass,
    teacher_profile,
) -> LiveClassParticipant:
    participant = db.scalar(
        select(LiveClassParticipant)
        .where(
            LiveClassParticipant.live_class_id == live_class.id,
            LiveClassParticipant.teacher_profile_id
            == teacher_profile.id,
            LiveClassParticipant.role
            == LiveClassParticipantRole.TEACHER,
        )
        .with_for_update()
    )
 
    if participant is None:
        _http_error(
            status.HTTP_403_FORBIDDEN,
            "The assigned teacher has no participation record "
            "for this class",
        )
 
    return participant
 
 
def _get_student_participant(
    db: Session,
    live_class: LiveClass,
    student: StudentProfile,
) -> LiveClassParticipant:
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
 
    if participant is None:
        _http_error(
            status.HTTP_403_FORBIDDEN,
            "You are not registered for this live class",
        )
 
    if participant.status == LiveClassParticipantStatus.ABSENT:
        _http_error(
            status.HTTP_403_FORBIDDEN,
            "You are marked absent and cannot join this class",
        )
 
    return participant
 
 
# --------------------------------------------------
# LIVEKIT ROOM HELPERS
# --------------------------------------------------
 
def _get_latest_livekit_session(
    db: Session,
    live_class: LiveClass,
) -> LiveClassSession | None:
    return db.scalar(
        select(LiveClassSession)
        .where(
            LiveClassSession.live_class_id == live_class.id
        )
        .order_by(LiveClassSession.created_at.desc())
        .with_for_update()
    )
 
 
async def _livekit_room_exists(room_name: str) -> bool:
  
    livekit_url, api_key, api_secret = get_livekit_config()
 
    api_url = livekit_url.replace("wss://", "https://", 1)
 
    client = api.LiveKitAPI(
        url=api_url,
        api_key=api_key,
        api_secret=api_secret,
    )
 
    try:
        await client.room.list_participants(
            api.ListParticipantsRequest(room=room_name)
        )
        return True
 
    except Exception as exc:
        error_code = str(getattr(exc, "code", "")).lower()
        error_message = str(
            getattr(exc, "message", str(exc))
        ).lower()
 
        if (
            error_code == "not_found"
            and (
                "room does not exist" in error_message
                or "requested room" in error_message
            )
        ):
            logger.info(
                "LiveKit room does not exist: %s",
                room_name,
            )
            return False
 
        logger.exception(
            "Could not check LiveKit room: %s",
            room_name,
        )
        raise
 
    finally:
        await client.aclose()
 
 
async def _create_livekit_session(
    db: Session,
    live_class: LiveClass,
    now: datetime,
) -> LiveClassSession:
    
    room_info = await create_livekit_room(
        f"lc-{uuid4().hex}"
    )
 
    room_name = room_info.get("room_name")
    room_sid = room_info.get("room_sid")
 
    if not room_name or not room_sid:
        _http_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "LiveKit did not return a valid room name and SID",
        )
 
    livekit_url, _, _ = get_livekit_config()
 
    session = LiveClassSession(
        live_class_id=live_class.id,
        provider_name="livekit",
        provider_session_id=room_sid,
        provider_room_name=room_name,
        join_url=livekit_url,
        status=LiveClassSessionStatus.LIVE,
        started_at=now,
    )
 
    db.add(session)
    db.flush()
 
    logger.info(
        "Created LiveKit session: class_id=%s, session_id=%s, "
        "room_name=%s",
        live_class.id,
        session.id,
        room_name,
    )
 
    return session
 
 
# --------------------------------------------------
# MAIN JOIN SERVICE
# --------------------------------------------------
 
async def join_live_class(
    db: Session,
    class_id: str,
    current_user,
):
    role = _role_name(current_user)

    if role not in {"teacher", "student"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only teachers and students can join live classes",
        )

    try:
        # 1. Lock the class record to prevent concurrent state changes.
        live_class = db.scalar(
            select(LiveClass)
            .where(LiveClass.id == class_id)
            .with_for_update()
        )

        if live_class is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Live class not found",
            )

        if live_class.status not in (
            LiveClassStatus.SCHEDULED,
            LiveClassStatus.LIVE,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This class is completed or cancelled and cannot be joined",
            )

        now = _utc_now_naive()

        # 2. Validate the scheduled joining window.
        _validate_join_window(live_class, now)

        # 3. Authorize the assigned teacher or registered student.
        if role == "teacher":
            teacher_profile = live_class.teacher_profile

            if (
                teacher_profile is None
                or str(teacher_profile.user_id) != str(current_user.id)
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only the assigned teacher can join this class",
                )

            participant = _get_teacher_participant(
                db=db,
                live_class=live_class,
                teacher_profile=teacher_profile,
            )

        else:
            student = _get_student_profile(db, current_user)

            # Verify that the student has active course access.
            _validate_student_access(
                db=db,
                student=student,
                live_class=live_class,
                now=now,
            )

            # Verify that the student is registered for this class
            # and is not marked absent.
            participant = _get_student_participant(
                db=db,
                live_class=live_class,
                student=student,
            )

        # Both the assigned teacher and an authorized registered
        # student can establish the first session.

        # 4. Find the latest LiveKit session.
        session = _get_latest_livekit_session(
            db=db,
            live_class=live_class,
        )

        # 5. Determine whether to reuse or recreate the session.
        create_new_session = session is None

        if session is not None:
            terminal_statuses = (
                LiveClassSessionStatus.ENDED,
                LiveClassSessionStatus.FAILED,
                LiveClassSessionStatus.CANCELLED,
            )

            if session.status in terminal_statuses:
                create_new_session = True

            elif not session.provider_room_name:
                create_new_session = True

            else:
                # Do not recreate an existing room merely because
                # it currently has no participants.
                room_exists = await _livekit_room_exists(
                    session.provider_room_name
                )

                if not room_exists:
                    create_new_session = True

        if create_new_session:
            session = await _create_livekit_session(
                db=db,
                live_class=live_class,
                now=now,
            )

        if session is None or not session.provider_room_name:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Unable to establish a LiveKit session",
            )

        # 6. Mark the class as started.
        # A registered student is also permitted to start the class.
        if live_class.status == LiveClassStatus.SCHEDULED:
            live_class.status = LiveClassStatus.LIVE

        # Important: do not nest this condition inside the SCHEDULED
        # check. A LIVE class can still have a missing started_at value.
        if live_class.started_at is None:
            live_class.started_at = now

        # 7. Find existing ACTIVE connections for this participant.
        active_connections = db.scalars(
            select(LiveClassParticipantSession)
            .where(
                LiveClassParticipantSession.participant_id
                == participant.id,
                LiveClassParticipantSession.status
                == ParticipantConnectionStatus.ACTIVE,
            )
            .order_by(
                LiveClassParticipantSession.joined_at.desc()
            )
            .with_for_update()
        ).all()

        active_connection = None

        for old_connection in active_connections:
            # Reuse an existing ACTIVE connection for the same session.
            if (
                str(old_connection.live_class_session_id)
                == str(session.id)
                and active_connection is None
            ):
                active_connection = old_connection
                continue

            # Close stale or duplicate ACTIVE connection records.
            old_connection.status = (
                ParticipantConnectionStatus.DISCONNECTED
            )
            old_connection.left_at = now

            joined_at = _to_utc_naive(old_connection.joined_at)

            if joined_at is not None:
                old_connection.duration_seconds = max(
                    0,
                    int((now - joined_at).total_seconds()),
                )

        db.flush()

        # 8. Create a connection if the participant does not already
        # have an ACTIVE connection for this LiveKit session.
        if active_connection is None:
            connection = LiveClassParticipantSession(
                participant_id=participant.id,
                live_class_session_id=session.id,
                status=ParticipantConnectionStatus.ACTIVE,
                joined_at=now,
            )
            db.add(connection)

        scheduled_start_at = _to_utc_naive(live_class.start_at)
        late_threshold = scheduled_start_at + timedelta(minutes=5)
        print(f"Scheduled start time: {scheduled_start_at}, Current time: {now}")
        if now > late_threshold:
            participant.status = LiveClassParticipantStatus.LATE
        else:
            participant.status = LiveClassParticipantStatus.JOINED

        if participant.joined_at is None:
            participant.joined_at = now

        participant.left_at = None
        participant.is_present = True

        # 10. Generate the user's LiveKit token.
        livekit_url, _, _ = get_livekit_config()

        token = generate_join_token(
            identity=str(current_user.id),
            display_name=(
                getattr(current_user, "full_name", None)
                or "Class participant"
            ),
            room_name=session.provider_room_name,
            can_publish=True,
            is_teacher=(role == "teacher"),
        )

        # 11. Commit the class, session, and participant changes.
        db.commit()

        db.refresh(live_class)
        db.refresh(session)

        logger.info(
            "Live class join token issued: class_id=%s, "
            "user_id=%s, role=%s, session_id=%s",
            live_class.id,
            current_user.id,
            role,
            session.id,
        )

        return {
            "live_class_id": str(live_class.id),
            "provider": "livekit",
            "server_url": livekit_url,
            "room_name": session.provider_room_name,
            "token": token,
            "token_expires_in_seconds": 900,
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Unexpected error joining live class: "
            "class_id=%s, user_id=%s",
            class_id,
            getattr(current_user, "id", None),
        )

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to join the live class. Please try again",
        ) from exc