
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.teacher_profile_model import TeacherProfile
from app.models.course_model import Course
from app.models.subject_model import Subject

from app.schemas.live_class_schema import (
    LiveClassCreateRequest,
    LiveClassUpdateRequest,
)
from app.models.live_class_model import LiveClass, LiveClassStatus
from app.models.live_class_participant_model import (
    LiveClassParticipant,
    LiveClassParticipantRole,
    LiveClassParticipantStatus,
)

from app.models.student_profile_model import StudentProfile
from app.services.ai_notification_service import create_notification
from app.core.enums import AINotificationType
from apscheduler.schedulers.background import BackgroundScheduler
from app.core.database import SessionLocal

from app.models.student_course_assessment_model import (
    StudentCourseAssessment,
    EnrollmentStatus,
)
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.models.live_class_participant_model import (LiveClassParticipantStatus)
from app.models.user_model import User
from app.repository.live_class_repository import (get_completed_live_class,get_course_student_count,get_recording_statistics,get_class_participants,get_participant_sessions,get_class_subject_and_teacher,)
from app.schemas.live_class_schema import (
    AttendanceSummaryResponse,
    LiveClassAttendanceHeaderResponse,
    StudentAttendanceResponse,
    TeacherLiveClassAttendanceResponse,)

def _http_error(code: int, message: str):
    raise HTTPException(status_code=code, detail=message)


def _ensure_future_start(start_at: datetime) -> None:
    """Reject a start time in the past, for drafts as well as scheduled classes.

    Times are stored as naive UTC; an offset-aware value is converted first so
    the comparison can't raise on naive-vs-aware.
    """
    if start_at.tzinfo is not None:
        start_at = start_at.astimezone(timezone.utc).replace(tzinfo=None)
    if start_at <= datetime.utcnow():
        _http_error(
            status.HTTP_400_BAD_REQUEST,
            "Live class date and start time cannot be in the past",
        )


def _is_admin(user) -> bool:
    role = getattr(user, "role", None)

    if isinstance(role, str):
        role_name = role
    else:
        role_name = getattr(role, "name", None) or getattr(role, "value", None)

    return str(role_name or "").lower() == "admin"


def _get_teacher_profile(db: Session, user):
    profile = db.scalar(
        select(TeacherProfile).where(
            TeacherProfile.user_id == user.id
        )
    )

    if profile is None:
        _http_error(
            status.HTTP_403_FORBIDDEN,
            "Teacher profile not found for the current user",
        )

    return profile


def _get_class(db: Session, class_id: str) -> LiveClass:
    live_class = db.scalar(
        select(LiveClass)
        .options(
            selectinload(LiveClass.sessions),
            selectinload(LiveClass.participants),
            selectinload(LiveClass.recordings),
        )
        .where(LiveClass.id == class_id)
    )

    if live_class is None:
        _http_error(
            status.HTTP_404_NOT_FOUND,
            "Live class not found",
        )

    return live_class


def _ensure_class_access(live_class: LiveClass, user):
    if _is_admin(user):
        return

    teacher_profile = live_class.teacher_profile

    if (
        teacher_profile is None
        or str(teacher_profile.user_id) != str(user.id)
    ):
        _http_error(
            status.HTTP_403_FORBIDDEN,
            "You are not authorized to manage this live class",
        )



def _validate_course_and_subject(
    db: Session,
    course_id: str,
    subject_id: str,
):
    course = db.get(Course, course_id)

    if course is None:
        _http_error(
            status.HTTP_404_NOT_FOUND,
            "Course not found",
        )

    subject = db.get(Subject, subject_id)

    if subject is None:
        _http_error(
            status.HTTP_404_NOT_FOUND,
            "Subject not found",
        )

    return course, subject


# def _validate_teacher_course(course: Course, teacher_profile_id: str):
#     # If a course has an assigned instructor, only that instructor
#     # can be selected for the live class.
#     if (
#         course.instructor_teacher_profile_id is not None
#         and course.instructor_teacher_profile_id != teacher_profile_id
#     ):
#         _http_error(
#             status.HTTP_400_BAD_REQUEST,
#             "The selected teacher is not the course instructor",
#         )


def create_live_class(
    db: Session,
    payload: LiveClassCreateRequest,
    current_user,
) -> LiveClass:
    try:
        if _is_admin(current_user):
            if not payload.teacher_profile_id:
                _http_error(
                    status.HTTP_400_BAD_REQUEST,
                    "teacher_profile_id is required when an admin "
                    "creates a live class",
                )

            teacher_profile = db.get(
                TeacherProfile,
                payload.teacher_profile_id,
            )

            if teacher_profile is None:
                _http_error(
                    status.HTTP_404_NOT_FOUND,
                    "Teacher profile not found",
                )

        else:
            teacher_profile = _get_teacher_profile(
                db,
                current_user,
            )

            if (
                payload.teacher_profile_id is not None
                and str(payload.teacher_profile_id)
                != str(teacher_profile.id)
            ):
                _http_error(
                    status.HTTP_403_FORBIDDEN,
                    "You can only create a live class for your "
                    "own teacher profile",
                )

        _ensure_future_start(payload.start_at)

        course, _ = _validate_course_and_subject(
            db,
            payload.course_id,
            payload.subject_id,
        )

        live_class = LiveClass(
            created_by=current_user.id,
            teacher_profile_id=teacher_profile.id,
            course_id=payload.course_id,
            subject_id=payload.subject_id,
            title=payload.title.strip(),
            description=payload.description,
            start_at=payload.start_at,
            end_at=payload.end_at,
            class_type=payload.class_type,
            status=LiveClassStatus.DRAFT,
            record_automatically=payload.record_automatically,
            interactive_chat_enabled=payload.interactive_chat_enabled,
            mute_participants_on_entry=payload.mute_participants_on_entry,
        )

        db.add(live_class)
        db.flush()

        teacher_participant = LiveClassParticipant(
            live_class_id=live_class.id,
            teacher_profile_id=teacher_profile.id,
            student_profile_id=None,
            role=LiveClassParticipantRole.TEACHER,
            status=LiveClassParticipantStatus.REGISTERED,
            is_present=False,
        )

        db.add(teacher_participant)

        student_profile_ids = db.scalars(
            select(StudentCourseAssessment.student_profile_id).where(
                StudentCourseAssessment.course_id == payload.course_id,
                StudentCourseAssessment.enrollment_status
                == EnrollmentStatus.ACTIVE,
            )
        ).all()

        student_participants = [
            LiveClassParticipant(
                live_class_id=live_class.id,
                teacher_profile_id=None,
                student_profile_id=student_profile_id,
                role=LiveClassParticipantRole.STUDENT,
                status=LiveClassParticipantStatus.REGISTERED,
                is_present=False,
            )
            for student_profile_id in student_profile_ids
        ]

        if student_participants:
            db.add_all(student_participants)
            
        db.commit()
        db.refresh(live_class)

        return live_class

    except HTTPException as http_exc:
        db.rollback()
        print(f"HTTPException occurred: {http_exc.detail}")
        raise

    except Exception as exc:
        db.rollback()
        print(f"Unexpected error occurred: {exc}")
        raise


def list_live_classes(
    db: Session,
    current_user,
    status_filter: LiveClassStatus | None = None,
):
    query = select(LiveClass)

    if not _is_admin(current_user):
        teacher_profile = _get_teacher_profile(db, current_user)
        query = query.where(
            LiveClass.teacher_profile_id == teacher_profile.id
        )

    if status_filter is not None:
        query = query.where(LiveClass.status == status_filter)

    query = query.order_by(LiveClass.start_at.desc())

    return list(db.scalars(query).all())


def get_live_class(
    db: Session,
    class_id: str,
    current_user,
) -> LiveClass:
    live_class = _get_class(db, class_id)
    _ensure_class_access(live_class, current_user)
    return live_class


def update_live_class(
    db: Session,
    class_id: str,
    payload: LiveClassUpdateRequest,
    current_user,
) -> LiveClass:
    live_class = _get_class(db, class_id)
    _ensure_class_access(live_class, current_user)

    if live_class.status in (
        LiveClassStatus.LIVE,
        LiveClassStatus.COMPLETED,
        LiveClassStatus.CANCELLED,
    ):
        _http_error(
            status.HTTP_400_BAD_REQUEST,
            "Only draft or scheduled live classes can be updated",
        )

    changes = payload.model_dump(exclude_unset=True)

    # Validate the final schedule, including a one-field update.
    final_start = changes.get("start_at", live_class.start_at)
    final_end = changes.get("end_at", live_class.end_at)

    if final_end <= final_start:
        _http_error(
            status.HTTP_400_BAD_REQUEST,
            "end_at must be later than start_at",
        )

    # Only when the start moves: editing just the title of a draft whose time
    # has since passed shouldn't be blocked here (scheduling still rejects it).
    if "start_at" in changes:
        _ensure_future_start(final_start)

    final_course_id = changes.get("course_id", live_class.course_id)
    final_subject_id = changes.get("subject_id", live_class.subject_id)

    course, _ = _validate_course_and_subject(
        db,
        final_course_id,
        final_subject_id,
    )
    # _validate_teacher_course(course, live_class.teacher_profile_id)

    for field, value in changes.items():
        setattr(live_class, field, value.strip() if field == "title" and value else value)

    db.commit()
    db.refresh(live_class)

    return live_class


def schedule_live_class(
    db: Session,
    class_id: str,
    current_user,
) -> LiveClass:
    live_class = _get_class(db, class_id)
    _ensure_class_access(live_class, current_user)

    if live_class.status != LiveClassStatus.DRAFT:
        _http_error(
            status.HTTP_400_BAD_REQUEST,
            "Only draft live classes can be scheduled",
        )

    if live_class.start_at <= datetime.utcnow():
        _http_error(
            status.HTTP_400_BAD_REQUEST,
            "The scheduled start time must be in the future",
        )

    if live_class.end_at <= live_class.start_at:
        _http_error(
            status.HTTP_400_BAD_REQUEST,
            "end_at must be later than start_at",
        )

    try:
        # Existing scheduling logic
        live_class.status = LiveClassStatus.SCHEDULED
        live_class.scheduled_at = datetime.utcnow()

        # Added: create CLASS_SCHEDULED notifications
        student_profile_ids = set(
            db.scalars(
                select(
                    LiveClassParticipant.student_profile_id
                ).where(
                    LiveClassParticipant.live_class_id == live_class.id,
                    LiveClassParticipant.role
                    == LiveClassParticipantRole.STUDENT,
                    LiveClassParticipant.student_profile_id.is_not(None),
                )
            ).all()
        )

        notification_message = (
            f'Course: {live_class.course.title} ·\n\n'
            f'Live class: {live_class.title}.\n\n'
            f"Date: {live_class.start_at.strftime('%d %b %Y')}\n\n"
            f"Time: {live_class.start_at.strftime('%I:%M %p')} - "
            f"{live_class.end_at.strftime('%I:%M %p')}\n\n"
            "Status: Upcoming"
        )

        notification_ids = []

        for student_profile_id in student_profile_ids:
            student_profile = db.get(
                StudentProfile, student_profile_id
            )

            if student_profile is None:
                continue

            student_user = student_profile.user

            notification = create_notification(
                db=db,
                student_profile_id=str(student_profile.id),
                user_id=(
                    str(student_user.id)
                    if student_user is not None
                    else None
                ),
                notification_type=AINotificationType.CLASS_SCHEDULED,
                title=f"Upcoming Class: {live_class.title}",
                message=notification_message,
                live_class_id=str(live_class.id),
                commit=False,
            )

            if live_class.created_by:
                create_notification(
                    db=db,
                    student_profile_id=None,
                    user_id=str(live_class.created_by),
                    notification_type=AINotificationType.CLASS_SCHEDULED,
                    title=f"Upcoming Class: {live_class.title}",
                    message=notification_message,
                    live_class_id=str(live_class.id),
                    commit=False,
                )

            notification_ids.append(str(notification.id))

            print(
                f"[CLASS SCHEDULED] Notification created: "
                f"{notification.id}"
            )

        db.commit()
        db.refresh(live_class)

        live_class.notification_message = (
            "Live class scheduled successfully. "
            "Notifications created for enrolled students."
        )

        return live_class

    except Exception:
        db.rollback()
        raise


def cancel_live_class(
    db: Session,
    class_id: str,
    current_user,
) -> LiveClass:
    live_class = _get_class(db, class_id)
    _ensure_class_access(live_class, current_user)

    if live_class.status not in (
        LiveClassStatus.DRAFT,
        LiveClassStatus.SCHEDULED,
    ):
        _http_error(
            status.HTTP_400_BAD_REQUEST,
            "Only draft or scheduled live classes can be cancelled",
        )

    try:
        # 1. Cancel the live class
        live_class.status = LiveClassStatus.CANCELLED
        live_class.cancelled_at = datetime.utcnow()
 
        # 2. Get all student participants
        student_profile_ids = set(
            db.scalars(
                select(
                    LiveClassParticipant.student_profile_id
                ).where(
                    LiveClassParticipant.live_class_id == live_class.id,
                    LiveClassParticipant.role
                    == LiveClassParticipantRole.STUDENT,
                    LiveClassParticipant.student_profile_id.is_not(None),
                )
            ).all()
        )
 
        # 3. Create a cancellation notification for each student
        message = (
            f'Live class "{live_class.title}" '
            "has been cancelled."
        )
 
        for student_profile_id in student_profile_ids:
            student_profile = db.get(
                StudentProfile,
                student_profile_id,
            )
 
            if student_profile is None:
                continue
 
            student_user = student_profile.user
 
            create_notification(
                db=db,
                student_profile_id=str(student_profile.id),
                user_id=(
                    str(student_user.id)
                    if student_user is not None
                    else None
                ),
                notification_type=AINotificationType.CLASS_CANCELLED,
                title="Live Class Cancelled",
                message=message,
                live_class_id=str(live_class.id),
                commit=False,
            )

            if live_class.created_by:
                create_notification(
                    db=db,
                    student_profile_id=None,
                    user_id=str(live_class.created_by),
                    notification_type=AINotificationType.CLASS_CANCELLED,
                    title="Live Class Cancelled",
                    message=message,
                    live_class_id=str(live_class.id),
                    commit=False,
                )
 
        # 4. Save the cancellation and notifications
        db.commit()
        db.refresh(live_class)

        live_class.notification_message = (
                    "Live class cancelled. "
                    "Notifications sent for enrolled students."
                )
 
        return live_class
 
    except Exception:
        db.rollback()
        raise
    


# def start_live_class(
#     db: Session,
#     class_id: str,
#     current_user,
# ) -> LiveClass:
#     live_class = _get_class(db, class_id)
#     _ensure_class_access(live_class, current_user)

#     if live_class.status != LiveClassStatus.SCHEDULED:
#         _http_error(
#             status.HTTP_400_BAD_REQUEST,
#             "Only scheduled live classes can be started",
#         )

#     live_class.status = LiveClassStatus.LIVE
#     live_class.started_at = datetime.utcnow()

#     db.commit()
#     db.refresh(live_class)

#     return live_class


# def end_live_class(
#     db: Session,
#     class_id: str,
#     current_user,
# ) -> LiveClass:
#     live_class = _get_class(db, class_id)
#     _ensure_class_access(live_class, current_user)

#     if live_class.status != LiveClassStatus.LIVE:
#         _http_error(
#             status.HTTP_400_BAD_REQUEST,
#             "Only live classes can be ended",
#         )

#     now = datetime.utcnow()

#     live_class.status = LiveClassStatus.COMPLETED
#     live_class.ended_at = now

#     # Keep the class timeline consistent if it ended earlier than planned.
#     # if live_class.end_at > now:
#     #     live_class.end_at = now

#     db.commit()
#     db.refresh(live_class)

#     return live_class


# class TeacherLiveClassAttendanceService:

def get_class_attendance_service(
    class_id: str,
    current_user: User,
    db: Session,
    search: str | None = None,
    attendance_status: str = "ALL",
    order: str = "asc",
) -> TeacherLiveClassAttendanceResponse:
    live_class = get_completed_live_class(class_id,current_user,db)
    if not live_class:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Completed live class not found.")
    allowed_statuses = {item.value for item in LiveClassParticipantStatus}
    if (attendance_status != "ALL" and attendance_status not in allowed_statuses):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Invalid attendance status.")
    if order not in {"asc", "desc"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Invalid sort order.")
    class_size = get_course_student_count(live_class.course_id,db)
    recording_duration, view_count = get_recording_statistics(live_class.id,db)
    subject, teacher = get_class_subject_and_teacher(live_class,db)
    participant_rows = get_class_participants(live_class.id,live_class.course_id,db)
    participant_ids = [] # from participant table 
    for student_profile, user, participant in participant_rows:
        if participant is not None:
            participant_ids.append(participant.id)
    sessions = get_participant_sessions(participant_ids,db)
    sessions_by_participant = {} # participant_id : [session_id1,session_id2]
    for session in sessions:
        participant_id = session.participant_id
        if participant_id not in sessions_by_participant:
            sessions_by_participant[participant_id] = []
        sessions_by_participant[participant_id].append(session)
    students = []
    attended_count = 0
    for student_profile, user, participant in participant_rows:
        if participant is None:
            student_status = LiveClassParticipantStatus.ABSENT
            joined_at = None
            left_at = None
            time_attended_seconds = 0
        else:
            student_status = participant.status
            joined_at = participant.joined_at
            left_at = participant.left_at
            if joined_at is None and not participant.is_present:
                student_status = LiveClassParticipantStatus.ABSENT
            time_attended_seconds = 0
            for session in sessions_by_participant.get(participant.id,[]):
                if session.duration_seconds is not None:
                    time_attended_seconds += max(0,session.duration_seconds)
                elif session.left_at is not None:
                    time_attended_seconds += max(0,
                        int((session.left_at - session.joined_at
                            ).total_seconds()))
            if not sessions_by_participant.get(participant.id):
                if joined_at is not None and left_at is not None:
                    time_attended_seconds = max(
                        0, int((left_at - joined_at).total_seconds())
                    )
        if participant is not None and (participant.is_present or joined_at is not None):
            attended_count += 1
        students.append(
            StudentAttendanceResponse(
                student_profile_id=student_profile.id,
                student_name=user.full_name,
                registration_number=user.registration_number,
                attendance_status=student_status,
                joined_at=joined_at,
                left_at=left_at,
                time_attended_seconds=time_attended_seconds))
    absent_count = max(0, class_size - attended_count)
    attendance_rate = (round((attended_count / class_size) * 100)if class_size > 0 else 0.0)
    if search and search.strip():
        search_value = search.strip().casefold()
        students = [
            student
            for student in students
            if search_value in student.student_name.casefold()
            or (
                student.registration_number is not None
                and search_value
                in student.registration_number.casefold()
            )
        ]
    if attendance_status != "ALL":
        students = [
            student
            for student in students
            if student.attendance_status == attendance_status
        ]
    students.sort(
        key=lambda student: student.student_name.casefold(),
        reverse=(order == "desc"))
    return TeacherLiveClassAttendanceResponse(
        class_info=LiveClassAttendanceHeaderResponse(
            class_id=live_class.id,
            title=live_class.title,
            subject_name=subject.name if subject else "",
            teacher_name=teacher.full_name if teacher else "",
            start_at=live_class.start_at,
            class_size=class_size,
            recording_duration_seconds=recording_duration,
            view_count=view_count,
        ),
        attendance_summary=AttendanceSummaryResponse(
            class_size=class_size,
            attended=attended_count,
            absent=absent_count,
            attendance_rate=attendance_rate,
        ),
        total_students=len(students),
        students=students,
    )



def generate_class_started_notifications(db: Session) -> None:
    # Assumes database timestamps and server local time are both IST,
    # stored as naive datetime values.
    now = datetime.utcnow()

    try:
        due_classes = db.scalars(
            select(LiveClass)
            .where(
                LiveClass.status == LiveClassStatus.SCHEDULED,
                LiveClass.start_at <= now,
                LiveClass.end_at > now,
            )
            .with_for_update()
        ).all()

        for live_class in due_classes:
            student_profile_ids = set(
                db.scalars(
                    select(
                        LiveClassParticipant.student_profile_id
                    ).where(
                        LiveClassParticipant.live_class_id == live_class.id,
                        LiveClassParticipant.role
                        == LiveClassParticipantRole.STUDENT,
                        LiveClassParticipant.student_profile_id.is_not(None),
                    )
                ).all()
            )

            message = f'Live class "{live_class.title}" has started!'

            for student_profile_id in student_profile_ids:
                student_profile = db.get(
                    StudentProfile, student_profile_id
                )

                if student_profile is None:
                    continue

                student_user = student_profile.user

                notification = create_notification(
                    db=db,
                    student_profile_id=str(student_profile.id),
                    user_id=(
                        str(student_user.id)
                        if student_user else None
                    ),
                    notification_type=AINotificationType.CLASS_STARTED,
                    title="Live Class Started",
                    message=message,
                    live_class_id=str(live_class.id),
                    commit=False,
                )

                if live_class.created_by:
                    create_notification(
                        db=db,
                        student_profile_id=None,
                        user_id=str(live_class.created_by),
                        notification_type=AINotificationType.CLASS_STARTED,
                        title="Live Class Started",
                        message=message,
                        live_class_id=str(live_class.id),
                        commit=False,
                    )

                print(
                    f"[Notification Sent to ] Student_id: {student_profile.id},"
                )

            live_class.status = LiveClassStatus.LIVE

            if live_class.started_at is None:
                live_class.started_at = now

        db.commit()

    except Exception:
        db.rollback()
        raise



scheduler = BackgroundScheduler()


def check_live_class_start_times():
    db = SessionLocal()

    try:
        generate_class_started_notifications(db)

    except Exception as exc:
        print(f"[SCHEDULER ERROR] {exc}")

    finally:
        db.close()


def start_class_started_scheduler():
    if not scheduler.running:
        scheduler.add_job(
            check_live_class_start_times,
            trigger="interval",
            seconds=10,
            id="live_class_start_notifications",
            replace_existing=True,
            max_instances=1,
        )
        scheduler.start()


def stop_class_started_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
