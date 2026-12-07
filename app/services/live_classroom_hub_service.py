from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, true
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.dependencies import get_current_role_name
from app.models.live_class_model import LiveClass, LiveClassStatus
from app.models.live_class_participant_model import (
    LiveClassParticipant,
    LiveClassParticipantRole,
    LiveClassParticipantStatus,
)
from app.models.live_class_recording_model import (
    LiveClassRecording,
    LiveClassRecordingStatus,
)
from app.models.student_profile_model import StudentProfile
from app.models.teacher_profile_model import TeacherProfile
from app.models.user_model import User

API_PREFIX = "/v1"
APP_TIMEZONE = ZoneInfo("Asia/Kolkata")
HUB_ROLES = {"student", "teacher", "admin"}
CREATOR_ROLES = {"teacher", "admin"}

# There is no quotes table in the project, so the daily quote is a
# fixed list that rotates by day of year (same quote all day).
DAILY_QUOTES = [
    ("Continuous learning is the minimum requirement for success in any field.", "Brian Tracy"),
    ("The beautiful thing about learning is that no one can take it away from you.", "B.B. King"),
    ("Live as if you were to die tomorrow. Learn as if you were to live forever.", "Mahatma Gandhi"),
    ("An investment in knowledge pays the best interest.", "Benjamin Franklin"),
    ("Education is the passport to the future.", "Malcolm X"),
    ("The more that you read, the more things you will know.", "Dr. Seuss"),
    ("Tell me and I forget. Teach me and I remember. Involve me and I learn.", "Benjamin Franklin"),
]


# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------

def _scope_filter(db: Session, user: User, role: str):
    """Restrict classes to the ones this user is allowed to see."""
    if role == "student":
        student = (
            db.query(StudentProfile.id)
            .filter(StudentProfile.user_id == user.id)
            .first()
        )
        if student is None:
            raise HTTPException(404, "Student profile not found.")
        return LiveClass.participants.any(
            LiveClassParticipant.student_profile_id == student.id
        )

    if role == "teacher":
        teacher = (
            db.query(TeacherProfile.id)
            .filter(TeacherProfile.user_id == user.id)
            .first()
        )
        if teacher is None:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, "Teacher profile not found."
            )
        return LiveClass.teacher_profile_id == teacher.id

    return true()  # admin sees everything


def _base_query(db: Session, scope):
    return (
        db.query(LiveClass)
        .options(
            joinedload(LiveClass.course),
            joinedload(LiveClass.subject),
            joinedload(LiveClass.teacher_profile).joinedload(
                TeacherProfile.user
            ),
        )
        .filter(scope)
    )


def _daily_quote(now: datetime) -> dict:
    text, author = DAILY_QUOTES[now.timetuple().tm_yday % len(DAILY_QUOTES)]
    return {"text": text, "author": author}


def _teacher_name(live_class: LiveClass) -> str | None:
    tp = live_class.teacher_profile
    return tp.user.full_name if tp and tp.user else None


def _minutes(delta: timedelta) -> int:
    return max(0, int(delta.total_seconds() // 60))


def _utc_now_naive() -> datetime:
    """Current UTC time, matching UTC-naive datetimes stored in MySQL."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _as_utc_naive(value: datetime | None) -> datetime | None:
    """Normalize stored timestamps to UTC-naive before doing arithmetic."""
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    # Live-class datetime inputs are converted to UTC by the frontend before
    # being sent to the API, so naive DB values represent UTC.
    return value


def _local_now(now_utc: datetime) -> datetime:
    """Convert a UTC-naive instant to the app's display/business timezone."""
    return now_utc.replace(tzinfo=timezone.utc).astimezone(APP_TIMEZONE)


def _today_bounds_utc_naive(now_utc: datetime) -> tuple[datetime, datetime]:
    """Return the current India-local day as UTC-naive DB boundaries."""
    local_now = _local_now(now_utc)
    local_day_start = local_now.replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    local_day_end = local_day_start + timedelta(days=1)
    day_start_utc = local_day_start.astimezone(timezone.utc).replace(tzinfo=None)
    day_end_utc = local_day_end.astimezone(timezone.utc).replace(tzinfo=None)
    return day_start_utc, day_end_utc


# ---------------------------------------------------------
# Sections
# ---------------------------------------------------------

def _get_live_now(db: Session, scope, now: datetime, user: User, role: str) -> dict | None:
    if now.tzinfo is not None:
        now = now.astimezone(timezone.utc).replace(tzinfo=None)

    upcoming_limit = now + timedelta(minutes=10)

    # Keep LIVE classes visible even after their scheduled end time.
    live = (
        _base_query(db, scope)
        .filter(LiveClass.status == LiveClassStatus.LIVE)
        .order_by(LiveClass.start_at.asc())
        .first()
    )

    # Only use the 10-minute window for scheduled classes.
    if live is None:
        live = (
            _base_query(db, scope)
            .filter(
                LiveClass.status == LiveClassStatus.SCHEDULED,
                LiveClass.start_at >= now,
                LiveClass.start_at <= upcoming_limit,
            )
            .order_by(LiveClass.start_at.asc())
            .first()
        )

    if live is None:
        return None

    # Lecture number = position of this class within its course.
    lecture_number = (
        db.query(func.count(LiveClass.id))
        .filter(
            LiveClass.course_id == live.course_id,
            LiveClass.status.notin_(
                [LiveClassStatus.DRAFT, LiveClassStatus.CANCELLED]
            ),
            LiveClass.start_at <= live.start_at,
        )
        .scalar()
        or 1
    )

    participant_count = (
        db.query(func.count(LiveClassParticipant.id))
        .filter(
            LiveClassParticipant.live_class_id == live.id,
            LiveClassParticipant.role == LiveClassParticipantRole.STUDENT,
            LiveClassParticipant.status == LiveClassParticipantStatus.JOINED,
        )
        .scalar()
        or 0
    )

    started = _as_utc_naive(live.started_at or live.start_at)
    end_at = _as_utc_naive(live.end_at)
    tp = live.teacher_profile

    participant_scope = (
        LiveClassParticipant.teacher_profile.has(TeacherProfile.user_id == user.id)
        if role == "teacher"
        else LiveClassParticipant.student_profile.has(StudentProfile.user_id == user.id)
    )
    can_rejoin = role in {"teacher", "student"} and live.status == LiveClassStatus.LIVE and (
        db.query(LiveClassParticipant.id)
        .filter(
            LiveClassParticipant.live_class_id == live.id,
            participant_scope,
            LiveClassParticipant.joined_at.isnot(None),
            LiveClassParticipant.status != LiveClassParticipantStatus.ABSENT,
        )
        .first() is not None
    )

    return {
        "can_rejoin": can_rejoin,
        "id": live.id,
        "class_title": live.title,
        "status": live.status.value,
        "course_id": live.course_id,
        "course_title": live.course.title,
        "subject": live.subject.name if live.subject else None,
        "lecture_number": lecture_number,
        "title": live.title,
        "description": live.description,
        "instructor": {
            "id": tp.id if tp else None,
            "name": _teacher_name(live),
            "department": tp.school_name if tp else None,
        },
        "start_at": live.start_at,
        "end_at": live.end_at,
        "minutes_elapsed": _minutes(now - started) if started else 0,
        "minutes_remaining": _minutes(end_at - now) if end_at else 0,
        "participant_count": participant_count,
        "join_endpoint": f"{API_PREFIX}/live-classes/{live.id}/join",
    }


def _get_today_schedule(db: Session, scope, now: datetime) -> list[dict]:
    # `now` is UTC-naive; calculate the India-local day first, then convert
    # its boundaries back to UTC-naive to compare against DB timestamps.
    day_start, day_end = _today_bounds_utc_naive(now)

    rows = (
        _base_query(db, scope)
        .filter(
            LiveClass.status.in_(
                [LiveClassStatus.LIVE, LiveClassStatus.SCHEDULED]
            ),
            LiveClass.start_at >= day_start,
            LiveClass.start_at < day_end,
        )
        .order_by(LiveClass.start_at.asc())
        .all()
    )
    return [
        {
            "id": r.id,
            "course_title": r.course.title,
            "class_title": r.title,
            "teacher_name": _teacher_name(r),
            "start_at": r.start_at,
            "end_at": r.end_at,
            "status": r.status.value,
        }
        for r in rows
    ]


def _get_upcoming(db: Session, scope, now: datetime, limit: int) -> dict:
    q = _base_query(db, scope).filter(
        LiveClass.status == LiveClassStatus.SCHEDULED,
        LiveClass.start_at > now,
    )
    total = q.with_entities(func.count(LiveClass.id)).order_by(None).scalar() or 0
    rows = q.order_by(LiveClass.start_at.asc()).limit(limit).all()

    return {
        "total": total,
        "items": [
            {
                "id": r.id,
                "course_title": r.course.title,
                "class_title": r.title,
                "description": r.description,
                "teacher_name": _teacher_name(r),
                "start_at": r.start_at,
                "end_at": r.end_at,
            }
            for r in rows
        ],
    }


def _get_completed(db: Session, scope, limit: int) -> dict:
    q = _base_query(db, scope).filter(
        LiveClass.status == LiveClassStatus.COMPLETED
    )
    total = q.with_entities(func.count(LiveClass.id)).order_by(None).scalar() or 0
    rows = (
        q.options(
            selectinload(LiveClass.recordings).joinedload(
                LiveClassRecording.file_attachment
            )
        )
        .order_by(LiveClass.end_at.desc())
        .limit(limit)
        .all()
    )

    items = []
    for r in rows:
        saved = [
            rec
            for rec in r.recordings
            if rec.status == LiveClassRecordingStatus.SAVED
            and rec.deleted_at is None
            and rec.file_attachment is not None
            and not rec.file_attachment.is_deleted
        ]
        latest = max(
            saved,
            key=lambda rec: rec.available_at or rec.created_at,
            default=None,
        )

        recorded_seconds = sum(rec.duration_seconds or 0 for rec in saved)
        scheduled_seconds = int((r.end_at - r.start_at).total_seconds())

        items.append(
            {
                "id": r.id,
                "course_title": r.course.title,
                "description": r.description,
                "class_title": r.title,
                "teacher_name": _teacher_name(r),
                "completed_at": r.ended_at or r.end_at,
                "duration_seconds": recorded_seconds or scheduled_seconds,
                "view_count": sum(rec.view_count or 0 for rec in saved),
                "recording_id": latest.id if latest else None,
                "recording_available": latest is not None,
            }
        )

    return {"total": total, "items": items}


# ---------------------------------------------------------
# Entry point
# ---------------------------------------------------------

def get_live_classroom_hub(
    db: Session,
    user: User,
    upcoming_limit: int = 3,
    completed_limit: int = 3,
) -> dict:
    role = get_current_role_name(user)
    if role not in HUB_ROLES:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only students, teachers and admins can access the hub.",
        )

    # The database timestamps and live join/leave services use UTC-naive
    # datetimes. Use UTC for every comparison and duration calculation; only
    # convert to India time for the server_time payload and daily quote.
    now_utc = _utc_now_naive()
    now_local = _local_now(now_utc)
    scope = _scope_filter(db, user, role)

    return {
        "server_time": now_local.replace(tzinfo=None),
        "permissions": {"can_create_live_class": role in CREATOR_ROLES},
        "live_now": _get_live_now(db, scope, now_utc, user, role),
        "today_schedule": _get_today_schedule(db, scope, now_utc),
        "daily_quote": _daily_quote(now_local),
        "upcoming": _get_upcoming(db, scope, now_utc, upcoming_limit),
        "completed": _get_completed(db, scope, completed_limit),
    }
