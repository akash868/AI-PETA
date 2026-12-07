
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import boto3
from botocore.exceptions import ClientError
from fastapi import HTTPException
from sqlalchemy import and_
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.live_class_model import LiveClass, LiveClassStatus
from app.models.live_class_participant_model import (
    LiveClassParticipant,
    LiveClassParticipantStatus,
)
from app.models.live_class_recording_model import (
    LiveClassRecording,
    LiveClassRecordingStatus,
)
from app.models.live_class_reminder_model import (
    LiveClassReminder,
    LiveClassReminderStatus,
)
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User

from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from fastapi import HTTPException, status

from app.models.live_class_model import LiveClass
from app.models.live_class_recording_model import (
    LiveClassRecording,
    LiveClassRecordingStatus,
)
from app.models.teacher_profile_model import TeacherProfile
from app.models.user_model import User
from app.models.teacher_profile_model import TeacherProfile
# ---------------------------------------------------------
# Common helpers
# ---------------------------------------------------------

def get_student_profile(db: Session, user: User) -> StudentProfile:
    student = (
        db.query(StudentProfile)
        .filter(StudentProfile.user_id == user.id)
        .first()
    )

    if student is None:
        raise HTTPException(
            status_code=404,
            detail="Student profile not found.",
        )

    return student


def get_utc_now() -> datetime:
    """Return current UTC time as a naive datetime."""
    return datetime.now(ZoneInfo("UTC")).replace(tzinfo=None)


# ---------------------------------------------------------
# 1. List student live classes
# ---------------------------------------------------------

def get_student_live_classes(
    db: Session,
    user: User,
    filter_by: str = "all",
) -> dict:
    student = get_student_profile(db, user)
    now = get_utc_now()

    # A scheduled class can expire without ever being started by its teacher.
    # Derive its display status without changing the persisted class lifecycle.
    expired_scheduled = and_(
        LiveClass.status == LiveClassStatus.SCHEDULED,
        LiveClass.end_at <= now,
    )

    query = (
        db.query(LiveClass)
        .join(
            LiveClassParticipant,
            LiveClassParticipant.live_class_id == LiveClass.id,
        )
        
.options(
    joinedload(LiveClass.teacher_profile).joinedload(
        TeacherProfile.user
    ),
    joinedload(LiveClass.course),
    joinedload(LiveClass.recordings).joinedload(
        LiveClassRecording.file_attachment
    ),
)

        .filter(
            LiveClassParticipant.student_profile_id == student.id,
            LiveClass.status != LiveClassStatus.DRAFT,
            LiveClass.status != LiveClassStatus.CANCELLED,
        )
        .distinct()
    )

    if filter_by == "live_now":
        query = query.filter(
            LiveClass.status == LiveClassStatus.LIVE
        )

    elif filter_by == "upcoming":
        query = query.filter(
            LiveClass.status == LiveClassStatus.SCHEDULED,
            LiveClass.end_at > now,
        )

    elif filter_by == "completed":
        query = query.filter(
            or_(
                LiveClass.status == LiveClassStatus.COMPLETED,
                expired_scheduled,
            )
        )

    elif filter_by == "recordings":
        query = query.filter(
            LiveClass.recordings.any(
                and_(
                    LiveClassRecording.status
                    == LiveClassRecordingStatus.SAVED,
                    LiveClassRecording.deleted_at.is_(None),
                    LiveClassRecording.file_attachment_id.isnot(None),
                )
            )
        )

    elif filter_by != "all":
        raise HTTPException(
            status_code=422,
            detail=(
                "Invalid filter. Use all, live_now, upcoming, "
                "completed, or recordings."
            ),
        )

    classes = query.order_by(LiveClass.start_at.desc()).all()

    previously_joined = {
        class_id
        for (class_id,) in db.query(LiveClassParticipant.live_class_id)
        .filter(
            LiveClassParticipant.student_profile_id == student.id,
            LiveClassParticipant.joined_at.isnot(None),
            LiveClassParticipant.status != LiveClassParticipantStatus.ABSENT,
        )
        .all()
    }

    saved_reminders = (
    db.query(LiveClassReminder)
    .filter(
        LiveClassReminder.student_profile_id == student.id,
        LiveClassReminder.status
        == LiveClassReminderStatus.SCHEDULED,
    )
    .all()
)

    reminders_by_class = {
        reminder.live_class_id: reminder
        for reminder in saved_reminders
    }

    items = []

    for live_class in classes:
        display_status = live_class.status
        if (
            display_status == LiveClassStatus.SCHEDULED
            and live_class.end_at <= now
        ):
            display_status = LiveClassStatus.COMPLETED

        available_recording = next(
            (
                recording
                for recording in live_class.recordings
                if recording.status == LiveClassRecordingStatus.SAVED
                and recording.deleted_at is None
                and recording.file_attachment is not None
                and not recording.file_attachment.is_deleted
            ),
            None,
        )

        teacher_name = None
        if live_class.teacher_profile and live_class.teacher_profile.user:
            teacher_name = live_class.teacher_profile.user.full_name

        reminder = reminders_by_class.get(live_class.id)
        reminder_set = reminder is not None
        remind_before_minutes = (
            max(
                0,
                round(
                    (live_class.start_at - reminder.remind_at).total_seconds() / 60
                ),
            )
            if reminder is not None
            else None
        )

        items.append(
            {
                "id": live_class.id,
                "title": live_class.title,
                "description": live_class.description,

                # Course details
                "course_id": str(live_class.course_id),
                "course_name": (
                    live_class.course.title
                    if live_class.course
                    else None
                ),

                "start_at": live_class.start_at,
                "end_at": live_class.end_at,
                "status": display_status.value,
                "can_rejoin": (
                    display_status == LiveClassStatus.LIVE
                    and live_class.id in previously_joined
                ),
                "teacher_name": teacher_name,
                "recording_available": available_recording is not None,
                "recording_id": (
                    available_recording.id if available_recording is not None else None
                ),
                "reminder_set": reminder_set,
                "remind_before_minutes": remind_before_minutes,
            }
        )

    return {
        "filter": filter_by,
        "total": len(items),
        "items": items,
    }


# ---------------------------------------------------------
# 2. Get recording details and S3 playback URL
# ---------------------------------------------------------


def get_recording_details(
    db: Session,
    user: User,
    recording_id: str,
) -> dict:
    from app.models.teacher_profile_model import TeacherProfile

    user_role = (
        user.role.name.strip().lower()
        if user.role is not None
        else ""
    )

    # Load the recording and its related class/file.
    recording = (
        db.query(LiveClassRecording)
        .options(
            joinedload(LiveClassRecording.live_class),
            joinedload(LiveClassRecording.file_attachment),
        )
        .filter(
            LiveClassRecording.id == recording_id,
            LiveClassRecording.status == LiveClassRecordingStatus.SAVED,
            LiveClassRecording.deleted_at.is_(None),
        )
        .first()
    )

    if recording is None:
        raise HTTPException(
            status_code=404,
            detail="Recording not found or unavailable.",
        )

    # Authorize according to the user's role.
    if user_role == "student":
        student = get_student_profile(db, user)

        participant = (
            db.query(LiveClassParticipant.id)
            .filter(
                LiveClassParticipant.live_class_id
                == recording.live_class_id,
                LiveClassParticipant.student_profile_id
                == student.id,
            )
            .first()
        )

        if participant is None:
            raise HTTPException(
                status_code=403,
                detail="You are not authorized to access this recording.",
            )

    elif user_role == "teacher":
        teacher = (
            db.query(TeacherProfile)
            .filter(TeacherProfile.user_id == user.id)
            .first()
        )

        if teacher is None:
            raise HTTPException(
                status_code=403,
                detail="Teacher profile not found.",
            )

        # Confirm that this teacher owns the associated live class.
        if recording.live_class.teacher_profile_id != teacher.id:
            raise HTTPException(
                status_code=403,
                detail="You are not authorized to access this recording.",
            )

    else:
        raise HTTPException(
            status_code=403,
            detail="Only students and teachers can access recordings.",
        )

    attachment = recording.file_attachment

    if attachment is None or attachment.is_deleted:
        raise HTTPException(
            status_code=404,
            detail="Recording file is unavailable.",
        )

    scope_value = getattr(
        attachment.scope,
        "value",
        attachment.scope,
    )

    if scope_value != "live_class_recording":
        raise HTTPException(
            status_code=404,
            detail="Recording file is unavailable.",
        )

    if not attachment.s3_bucket or not attachment.s3_key:
        raise HTTPException(
            status_code=404,
            detail="Recording file location is unavailable.",
        )

    try:
        s3_client = boto3.client(
            "s3",
            region_name=settings.AWS_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            aws_session_token=settings.AWS_SESSION_TOKEN,
        )

        s3_client.head_object(
            Bucket=attachment.s3_bucket,
            Key=attachment.s3_key,
        )

        playback_url = s3_client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": attachment.s3_bucket,
                "Key": attachment.s3_key,
            },
            ExpiresIn=settings.AWS_S3_PRESIGNED_URL_EXPIRE_SECONDS,
        )

    except ClientError as exc:
        error_code = exc.response.get("Error", {}).get("Code", "")

        if error_code in ("404", "NoSuchKey", "NotFound"):
            raise HTTPException(
                status_code=404,
                detail="Recording object was not found in S3.",
            ) from exc

        if error_code in ("403", "AccessDenied"):
            raise HTTPException(
                status_code=502,
                detail="The server cannot access the recording in S3.",
            ) from exc

        raise HTTPException(
            status_code=502,
            detail="Unable to access the recording in S3.",
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Unable to generate the recording playback URL.",
        ) from exc

    return {
        "recording_id": recording.id,
        "live_class_id": recording.live_class_id,
        "live_class_title": recording.live_class.title,
        "file_name": attachment.original_file_name,
        "duration_seconds": recording.duration_seconds,
        "available_at": recording.available_at,
        "playback_url": playback_url,
    }



# ---------------------------------------------------------
# 3. Schedule or update a student live-class reminder
# ---------------------------------------------------------

def create_live_class_reminder(
    db: Session,
    user: User,
    class_id: str,
    remind_before_minutes: int = 10,
) -> dict:
    student = get_student_profile(db, user)
    now = get_utc_now()

    if remind_before_minutes <= 0:
        raise HTTPException(
            status_code=422,
            detail="Reminder interval must be greater than zero.",
        )

    live_class = (
        db.query(LiveClass)
        .join(
            LiveClassParticipant,
            LiveClassParticipant.live_class_id == LiveClass.id,
        )
        .filter(
            LiveClass.id == class_id,
            LiveClassParticipant.student_profile_id == student.id,
            LiveClass.status == LiveClassStatus.SCHEDULED,
            LiveClass.start_at > now,
        )
        .first()
    )

    if live_class is None:
        raise HTTPException(
            status_code=404,
            detail="Upcoming live class not found.",
        )

    remind_at = live_class.start_at - timedelta(
        minutes=remind_before_minutes
    )

    if remind_at <= now:
        raise HTTPException(
            status_code=400,
            detail=(
                "The selected reminder time has already passed. "
                "Choose a shorter reminder interval."
            ),
        )

    existing = (
        db.query(LiveClassReminder)
        .filter(
            LiveClassReminder.live_class_id == live_class.id,
            LiveClassReminder.student_profile_id == student.id,
        )
        .first()
    )

    if existing:
        existing.remind_at = remind_at
        existing.status = LiveClassReminderStatus.SCHEDULED
        existing.sent_at = None
        existing.cancelled_at = None

        reminder = existing
        message = "Reminder rescheduled successfully."
    else:
        reminder = LiveClassReminder(
            live_class_id=live_class.id,
            student_profile_id=student.id,
            remind_at=remind_at,
            status=LiveClassReminderStatus.SCHEDULED,
        )
        db.add(reminder)
        message = "Reminder scheduled successfully."

    try:
        db.commit()
        db.refresh(reminder)
    except Exception:
        db.rollback()
        raise

    return {
        "reminder_id": reminder.id,
        "live_class_id": live_class.id,
        "remind_at": reminder.remind_at,
        "message": message,
    }


def cancel_live_class_reminder(
    db: Session,
    user: User,
    class_id: str,
) -> dict:
    student = get_student_profile(db, user)

    reminder = (
        db.query(LiveClassReminder)
        .join(
            LiveClass,
            LiveClass.id == LiveClassReminder.live_class_id,
        )
        .join(
            LiveClassParticipant,
            LiveClassParticipant.live_class_id == LiveClass.id,
        )
        .filter(
            LiveClassReminder.live_class_id == class_id,
            LiveClassReminder.student_profile_id == student.id,
            LiveClassParticipant.student_profile_id == student.id,
        )
        .first()
    )

    if reminder is None:
        raise HTTPException(
            status_code=404,
            detail="Reminder not found.",
        )

    if reminder.status == LiveClassReminderStatus.SENT:
        raise HTTPException(
            status_code=409,
            detail="This reminder has already been sent and cannot be cancelled.",
        )

    if reminder.status == LiveClassReminderStatus.CANCELLED:
        return {
            "live_class_id": class_id,
            "message": "Reminder is already cancelled.",
        }

    reminder.status = LiveClassReminderStatus.CANCELLED
    reminder.cancelled_at = get_utc_now()

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "live_class_id": class_id,
        "message": "Reminder cancelled successfully.",
    }


def delete_teacher_recording(db: Session, user: User, recording_id: str) -> dict:
    """Remove an owned recording from playback and lists, preserving attendance."""
    role_name = user.role.name.strip().lower() if user.role else ""
    if role_name != "teacher":
        raise HTTPException(status_code=403, detail="Only teachers can delete recordings.")

    recording = (
        db.query(LiveClassRecording)
        .join(LiveClass, LiveClass.id == LiveClassRecording.live_class_id)
        .join(TeacherProfile, TeacherProfile.id == LiveClass.teacher_profile_id)
        .filter(
            LiveClassRecording.id == recording_id,
            TeacherProfile.user_id == user.id,
        )
        .with_for_update()
        .first()
    )
    if recording is None:
        raise HTTPException(status_code=404, detail="Recording not found.")
    if recording.deleted_at is not None:
        return {"message": "Recording deleted successfully."}
    if recording.status == LiveClassRecordingStatus.PROCESSING:
        raise HTTPException(
            status_code=409,
            detail="Wait for the recording to finish processing before deleting it.",
        )

    recording.deleted_at = get_utc_now()
    if recording.file_attachment is not None:
        recording.file_attachment.is_deleted = True
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"message": "Recording deleted successfully."}


def get_teacher_recorded_classes(
    db: Session,
    user: User,
    filter_by: str = "all",
    search: str | None = None,
) -> dict:
    """
    Fetch recorded live classes for the authenticated teacher,
    including dashboard summary statistics.
    """

    # 1. Find the teacher profile
    teacher = (
        db.query(TeacherProfile)
        .filter(TeacherProfile.user_id == user.id)
        .first()
    )

    if teacher is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Teacher profile not found.",
        )

    # 2. Base query: only recordings belonging to this teacher
    base_query = (
        db.query(LiveClassRecording)
        .join(
            LiveClass,
            LiveClass.id == LiveClassRecording.live_class_id,
        )
        .filter(
            LiveClass.teacher_profile_id == teacher.id,
            LiveClassRecording.deleted_at.is_(None),
        )
    )

    # 3. Calculate summary statistics across all recordings
    summary = (
        db.query(
            func.count(LiveClassRecording.id).label("total_recordings"),
            func.coalesce(
                func.sum(LiveClassRecording.total_watch_time_seconds), 0
            ).label("total_watch_time_seconds"),
            func.coalesce(
                func.sum(LiveClassRecording.students_reached), 0
            ).label("students_reached"),
            func.coalesce(
                func.sum(LiveClassRecording.view_count), 0
            ).label("total_views"),
        )
        .join(
            LiveClass,
            LiveClass.id == LiveClassRecording.live_class_id,
        )
        .filter(
            LiveClass.teacher_profile_id == teacher.id,
            LiveClassRecording.deleted_at.is_(None),
        )
        .first()
    )

    # 4. Apply search to the recording list
    if search and search.strip():
        search_term = f"%{search.strip()}%"

        base_query = base_query.filter(
            or_(
                LiveClass.title.ilike(search_term),
                LiveClass.subject.has(
                    # Subject model must have a `name` field.
                    # Change this to its actual field if different.
                    __import__(
                        "app.models.subject_model",
                        fromlist=["Subject"],
                    ).Subject.name.ilike(search_term)
                ),
            )
        )

    # 5. Apply the selected tab's sorting
    if filter_by == "recent":
        base_query = base_query.order_by(
            LiveClassRecording.available_at.desc(),
            LiveClassRecording.created_at.desc(),
        )
    elif filter_by == "most_viewed":
        base_query = base_query.order_by(
            LiveClassRecording.view_count.desc(),
            LiveClassRecording.available_at.desc(),
        )
    elif filter_by == "all":
        base_query = base_query.order_by(
            LiveClassRecording.created_at.desc()
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filter. Use all, recent, or most_viewed.",
        )

    recordings = (
        base_query
        .options(
            joinedload(LiveClassRecording.live_class)
            .joinedload(LiveClass.subject),
            joinedload(LiveClassRecording.file_attachment),
        )
        .all()
    )

    # 6. Format the recording cards
    recording_items = []

    for recording in recordings:
        live_class = recording.live_class
        attachment = recording.file_attachment

        file_available = (
            attachment is not None
            and not getattr(attachment, "is_deleted", False)
            and bool(getattr(attachment, "s3_bucket", None))
            and bool(getattr(attachment, "s3_key", None))
        )

        playback_available = (
            recording.status == LiveClassRecordingStatus.SAVED
            and file_available
        )

        subject_name = (
            getattr(live_class.subject, "name", None)
            if live_class.subject
            else None
        )

        recording_items.append(
            {
                "id": recording.id,
                "live_class_id": live_class.id,
                "title": live_class.title,
                "subject": subject_name,
                "recorded_at": (
                    recording.available_at.isoformat()
                    if recording.available_at
                    else None
                ),
                "duration_seconds": recording.duration_seconds,
                "students_reached": recording.students_reached,
                "view_count": recording.view_count,
                "status": recording.status.value,
                "thumbnail_url": None,
                "playback_available": playback_available,
            }
        )

    # 7. Return the dashboard summary and recording list
    return {
        "summary": {
            "total_recordings": summary.total_recordings or 0,
            "total_watch_time_seconds": (
                summary.total_watch_time_seconds or 0
            ),
            "students_reached": summary.students_reached or 0,
            "total_views": summary.total_views or 0,
        },
        "recordings": recording_items,
        "total": len(recording_items),
    }



