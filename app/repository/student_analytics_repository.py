
from sqlalchemy.orm import Session

from app.models.group_model import Group
from app.models.group_member_model import GroupMember
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User
from app.models.course_progress_model import CourseProgress
from app.models.assessment_model import Assessment, AssessmentStatus
from app.models.assessment_submission_model import AssessmentSubmission
from app.models.assessment_result_model import AssessmentResult


# 1. Get classes created by the logged-in teacher
def get_teacher_groups(
    db: Session,
    teacher_id: str,
    class_id: str | None = None,
):
    query = db.query(Group).filter(
        Group.created_by == teacher_id,
        Group.is_active.is_(True),
    )

    if class_id:
        query = query.filter(Group.id == class_id)

    return query.all()


# 2. Get active students belonging to teacher's classes
def get_group_members(
    db: Session,
    group_ids: list[str],
):
    if not group_ids:
        return []

    return (
        db.query(
            GroupMember,
            StudentProfile,
            User,
        )
        .join(
            StudentProfile,
            GroupMember.student_profile_id == StudentProfile.id,
        )
        .join(
            User,
            StudentProfile.user_id == User.id,
        )
        .filter(
            GroupMember.group_id.in_(group_ids),
            GroupMember.is_active.is_(True),
        )
        .all()
    )


# 3. Get student course progress
def get_student_course_progress(
    db: Session,
    student_ids: list[str],
    course_ids: list[str],
):
    if not student_ids or not course_ids:
        return []

    return (
        db.query(CourseProgress)
        .filter(
            CourseProgress.student_profile_id.in_(student_ids),
            CourseProgress.course_id.in_(course_ids),
        )
        .all()
    )


# 4. Get student assessment submissions and results
def get_course_assessment_results(
    db: Session,
    student_ids: list[str],
    course_ids: list[str],
):
    if not student_ids or not course_ids:
        return []

    return (
        db.query(
            AssessmentSubmission,
            Assessment,
            AssessmentResult,
        )
        .join(
            Assessment,
            AssessmentSubmission.assessment_id == Assessment.id,
        )
        .join(
            AssessmentResult,
            AssessmentResult.submission_id == AssessmentSubmission.id,
        )
        .filter(
            AssessmentSubmission.student_profile_id.in_(student_ids),
            Assessment.course_id.in_(course_ids),
            Assessment.status == AssessmentStatus.PUBLISHED,
        )
        .all()
    )


# 5. Get published assessments for selected courses
def get_course_assessments(
    db: Session,
    course_ids: list[str],
):
    if not course_ids:
        return []

    return (
        db.query(Assessment)
        .filter(
            Assessment.course_id.in_(course_ids),
            Assessment.status == AssessmentStatus.PUBLISHED,
        )
        .all()
    )
