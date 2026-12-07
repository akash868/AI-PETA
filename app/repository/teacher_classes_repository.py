
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.group_model import Group
from app.models.group_member_model import GroupMember
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User
from app.models.course_model import Course
from app.models.course_subject_model import CourseSubject


def get_teacher_classes_repository(
    db: Session,
    teacher_id: str,
):
    """
    Fetch all active classes created by the logged-in teacher.

    Includes:
    - Course details
    - Course subjects
    - Class schedules
    """

    return (
        db.query(Group)
        .options(
            joinedload(Group.course)
            .selectinload(Course.course_subjects)
            .joinedload(CourseSubject.subject),

            selectinload(Group.schedules),
        )
        .filter(
            Group.created_by == teacher_id,
            Group.is_active.is_(True),
        )
        .all()
    )


def get_class_students_repository(
    db: Session,
    group_ids: list[str],
):
    """
    Fetch active students belonging to the supplied groups.

    Includes:
    - Group membership
    - Student profile
    - Student user details
    """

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
