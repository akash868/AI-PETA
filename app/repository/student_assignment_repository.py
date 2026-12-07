from datetime import datetime

from sqlalchemy import and_, exists, func, or_
from sqlalchemy.orm import Session,selectinload

from app.models.assignment_model import (
    Assignment,
    AssignmentStatus,
)
from app.models.assignment_submission_model import (
    AssignmentSubmission,AssignmentSubmissionStatus
)
from app.models.course_model import Course,CourseStatus
from app.models.entitlement_model import (
    Entitlement,
    EntitlementStatus,
)
from app.models.assignment_recipient_model import AssignmentRecipient
from app.models.group_member_model import GroupMember
from app.models.student_course_assessment_model import (
    StudentCourseAssessment,
    EnrollmentStatus,
)
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User


def get_student_profile(current_user: User, db: Session):
    return (
        db.query(StudentProfile)
        .filter(StudentProfile.user_id == current_user.id)
        .first()
    )

def _student_is_assignment_recipient(
    student_profile_id: str,
):
    direct_recipient = exists().where(
        and_(
            AssignmentRecipient.assignment_id == Assignment.id,
            AssignmentRecipient.student_profile_id == student_profile_id,
        )
    )

    group_recipient = exists().where(
        and_(
            AssignmentRecipient.assignment_id == Assignment.id,
            AssignmentRecipient.group_id == GroupMember.group_id,
            GroupMember.student_profile_id == student_profile_id,
            GroupMember.is_active.is_(True),
        )
    )

    return or_(
        direct_recipient,
        group_recipient,
    )


def get_student_assignments(
    student_profile_id: str,
    db: Session,
):
    now = datetime.now()

    valid_entitlement = exists().where(
        and_(
            Entitlement.course_id == Assignment.course_id,
            Entitlement.student_id == student_profile_id,
            Entitlement.status == EntitlementStatus.ACTIVE,
            Entitlement.access_start_at <= now,
            or_(
                Entitlement.access_expires_at.is_(None),
                Entitlement.access_expires_at >= now,
            ),
        )
    )

    return (
        db.query(
            Assignment,
            Course,
            AssignmentSubmission,
        )
        .join(
            Course,
            Course.id == Assignment.course_id,
        )
        .join(
            StudentCourseAssessment,
            and_(
                StudentCourseAssessment.course_id == Assignment.course_id,
                StudentCourseAssessment.student_profile_id
                == student_profile_id,
            ),
        )
        .outerjoin(
            AssignmentSubmission,
            and_(
                AssignmentSubmission.assignment_id == Assignment.id,
                AssignmentSubmission.student_profile_id == student_profile_id,
            ),
        )
        .filter(
            StudentCourseAssessment.enrollment_status
            == EnrollmentStatus.ACTIVE,

            valid_entitlement,

            Assignment.status
            == AssignmentStatus.PUBLISHED,

            Course.is_active.is_(True),
            Course.status == CourseStatus.PUBLISHED,

            _student_is_assignment_recipient(student_profile_id),
            

            or_(
                AssignmentSubmission.id.is_(None),
                AssignmentSubmission.status
                != AssignmentSubmissionStatus.EVALUATING,
            ),
            
        )
        .order_by(
            Assignment.due_at.asc(),
        )
        .all()
    )

def get_student_assignment_detail(
    assignment_id: str,
    student_profile_id: str,
    db: Session,
):
    now = datetime.now()

    valid_entitlement = exists().where(
        and_(
            Entitlement.course_id == Assignment.course_id,
            Entitlement.student_id == student_profile_id,
            Entitlement.status == EntitlementStatus.ACTIVE,
            Entitlement.access_start_at <= now,
            or_(
                Entitlement.access_expires_at.is_(None),
                Entitlement.access_expires_at >= now,
            ),
        )
    )

    return (
        db.query(Assignment)
        .join(
            Course,
            Course.id == Assignment.course_id,
        )
        .join(
            User,
            User.id == Assignment.created_by,
        )
        .join(
            StudentCourseAssessment,
            and_(
                StudentCourseAssessment.course_id == Assignment.course_id,
                StudentCourseAssessment.student_profile_id
                == student_profile_id,
            ),
        )
        .options(
            selectinload(Assignment.resources),
            selectinload(Assignment.course),
            selectinload(Assignment.creator),
        )
        .filter(
            Assignment.id == assignment_id,

            StudentCourseAssessment.enrollment_status
            == EnrollmentStatus.ACTIVE,

            valid_entitlement,

            Assignment.status == AssignmentStatus.PUBLISHED,

            Course.is_active.is_(True),
            Course.status == CourseStatus.PUBLISHED,

            _student_is_assignment_recipient(
                student_profile_id
            ),
        )
        .first()
    )


def get_student_assignment_assigned_at(
    assignment_id: str,
    student_profile_id: str,
    db: Session,
):
    direct_assigned_at = (
        db.query(
            func.min(AssignmentRecipient.assigned_at)
        )
        .filter(
            AssignmentRecipient.assignment_id == assignment_id,
            AssignmentRecipient.student_profile_id == student_profile_id,
        )
        .scalar()
    )

    group_assigned_at = (
        db.query(
            func.min(AssignmentRecipient.assigned_at)
        )
        .join(
            GroupMember,
            AssignmentRecipient.group_id == GroupMember.group_id,
        )
        .filter(
            AssignmentRecipient.assignment_id == assignment_id,
            GroupMember.student_profile_id == student_profile_id,
            GroupMember.is_active.is_(True),
        )
        .scalar()
    )

    assigned_dates = [
        assigned_at
        for assigned_at in (
            direct_assigned_at,
            group_assigned_at,
        )
        if assigned_at is not None
    ]

    if not assigned_dates:
        return None

    return min(assigned_dates)
