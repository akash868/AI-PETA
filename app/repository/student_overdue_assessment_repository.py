from datetime import datetime

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.models.course_model import Course, CourseStatus
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.assessment_model import (
    Assessment,
    AssessmentStatus,
)
from app.models.assessment_question_model import AssessmentQuestion
from app.models.assessment_submission_model import AssessmentSubmission
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User


def _filter_student_accessible_courses(
    query,
    db: Session,
    student_profile_id: str,
):
    now = datetime.utcnow()

    # Students can only access courses they have purchased.
    query = query.join(Course, Course.id == Assessment.course_id).join(
        Entitlement,
        and_(
            Entitlement.course_id == Course.id,
            Entitlement.student_id == student_profile_id,
            Entitlement.status == EntitlementStatus.ACTIVE,
            Entitlement.access_start_at <= now,
            or_(
                Entitlement.access_expires_at.is_(None),
                Entitlement.access_expires_at >= now,
            ),
        ),
    )

    return query.filter(
        Course.is_active.is_(True),
        Course.status == CourseStatus.PUBLISHED,
    )


def get_student_profile_by_user_id(
    db: Session,
    user_id: str,
):
    return (
        db.query(StudentProfile)
        .filter(
            StudentProfile.user_id == user_id
        )
        .first()
    )


def get_overdue_assessments(
    db: Session,
    student_profile_id: str,
    current_time: datetime,
):
    query = (
        db.query(Assessment, User)
        .join(
            User,
            User.id == Assessment.created_by,
        )
        .outerjoin(
            AssessmentSubmission,
            (
                AssessmentSubmission.assessment_id
                == Assessment.id
            )
            & (
                AssessmentSubmission.student_profile_id
                == student_profile_id
            ),
        )
    )

    return (
        _filter_student_accessible_courses(query, db, student_profile_id)
        .filter(
            Assessment.status == AssessmentStatus.PUBLISHED,
            Assessment.due_date.isnot(None),
            Assessment.due_date < current_time,
            AssessmentSubmission.id.is_(None),
        )
        .order_by(
            Assessment.due_date.desc()
        )
        .all()
    )


def get_overdue_assessment_for_view(
    db: Session,
    assessment_id: str,
    student_profile_id: str,
    current_time: datetime,
):
    query = (
        db.query(Assessment, User)
        .join(
            User,
            User.id == Assessment.created_by,
        )
        .outerjoin(
            AssessmentSubmission,
            (
                AssessmentSubmission.assessment_id
                == Assessment.id
            )
            & (
                AssessmentSubmission.student_profile_id
                == student_profile_id
            ),
        )
    )

    return (
        _filter_student_accessible_courses(query, db, student_profile_id)
        .filter(
            Assessment.id == assessment_id,
            Assessment.status == AssessmentStatus.PUBLISHED,
            Assessment.due_date.isnot(None),
            Assessment.due_date < current_time,
            AssessmentSubmission.id.is_(None),
        )
        .first()
    )


def get_questions_for_overdue_assessment(
    db: Session,
    assessment_id: str,
):
    return (
        db.query(AssessmentQuestion)
        .filter(
            AssessmentQuestion.assessment_id
            == assessment_id
        )
        .order_by(
            AssessmentQuestion.display_order
        )
        .all()
    )
