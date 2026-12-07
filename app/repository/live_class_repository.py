from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.live_class_model import LiveClass
from app.models.live_class_recording_model import (
    LiveClassRecording,
    LiveClassRecordingStatus,
)
from app.models.live_class_participant_model import (
    LiveClassParticipant,
)
from app.models.live_class_participant_session_model import (
    LiveClassParticipantSession,
)
from app.models.student_course_assessment_model import (
    StudentCourseAssessment,
    EnrollmentStatus,
)
from app.models.student_profile_model import StudentProfile
from app.models.subject_model import Subject
from app.models.teacher_profile_model import TeacherProfile
from app.models.user_model import User


def get_completed_live_class(
    class_id: str,
    current_user: User,
    db: Session,
):
    role_name = current_user.role.name.strip().lower() if current_user.role else ""
    query = (
        db.query(LiveClass)
        .filter(
            LiveClass.id == class_id,
            LiveClass.status == "COMPLETED",
        )
    )
    if role_name != "admin":
        query = query.join(
            TeacherProfile, TeacherProfile.id == LiveClass.teacher_profile_id
        ).filter(TeacherProfile.user_id == current_user.id)
    return query.first()


def get_course_student_count(
    course_id: str,
    db: Session,
):
    return (
        db.query(func.count(StudentCourseAssessment.id))
        .filter(
            StudentCourseAssessment.course_id == course_id,
            StudentCourseAssessment.enrollment_status
            == EnrollmentStatus.ACTIVE,
        )
        .scalar()
        or 0
    )


def get_recording_statistics(
    class_id: str,
    db: Session,
):
    return (
        db.query(
            func.coalesce(
                func.sum(LiveClassRecording.duration_seconds), 0
            ),
            func.coalesce(
                func.sum(LiveClassRecording.view_count), 0
            ),
        )
        .filter(
            LiveClassRecording.live_class_id == class_id,
            LiveClassRecording.status
            == LiveClassRecordingStatus.SAVED,
            LiveClassRecording.deleted_at.is_(None),
        )
        .first()
    )


def get_class_participants(
    class_id: str,
    course_id: str,
    db: Session,
):
    return (
        db.query(
            StudentProfile,
            User,
            LiveClassParticipant,
        )
        .join(
            StudentCourseAssessment,
            StudentCourseAssessment.student_profile_id
            == StudentProfile.id,
        )
        .join(
            User,
            User.id == StudentProfile.user_id,
        )
        .outerjoin(
            LiveClassParticipant,
            (
                LiveClassParticipant.student_profile_id
                == StudentProfile.id
            )
            & (
                LiveClassParticipant.live_class_id
                == class_id
            ),
        )
        .filter(
            StudentCourseAssessment.course_id == course_id,
            StudentCourseAssessment.enrollment_status
            == EnrollmentStatus.ACTIVE,
        )
        .all()
    )

def get_participant_sessions(
    participant_ids: list[str],
    db: Session,
):
    if not participant_ids:
        return []

    return (
        db.query(LiveClassParticipantSession)
        .filter(
            LiveClassParticipantSession.participant_id.in_(
                participant_ids
            )
        )
        .all()
    )


def get_class_subject_and_teacher(
    live_class: LiveClass,
    db: Session,
):
    subject = (
        db.query(Subject)
        .filter(Subject.id == live_class.subject_id)
        .first()
    )

    teacher_profile = (
        db.query(TeacherProfile)
        .filter(
            TeacherProfile.id == live_class.teacher_profile_id
        )
        .first()
    )

    teacher = None

    if teacher_profile:
        teacher = (
            db.query(User)
            .filter(User.id == teacher_profile.user_id)
            .first()
        )

    return subject, teacher
