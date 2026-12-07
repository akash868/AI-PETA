from sqlalchemy.orm import Session

from app.models.group_model import Group
from app.models.course_model import Course
from app.models.group_member_model import GroupMember
from app.models.student_course_assessment_model import StudentCourseAssessment,EnrollmentStatus
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User
from sqlalchemy import or_


def get_group_by_id(group_id: str, db: Session):
    return db.query(Group).filter(
        Group.id == group_id,
        Group.is_active == True,
    ).first()


def verify_course_owner(course_id: str, current_user: User, db: Session):
    return db.query(Course).filter(
        Course.id == course_id,
        Course.created_by == current_user.id,
    ).first()

def get_available_students_list(group_id: str,course_id: str,db: Session,search: str | None = None):

    query = db.query(StudentProfile, User).join(
        User,
        StudentProfile.user_id == User.id,
    ).join(
        StudentCourseAssessment,
        StudentCourseAssessment.student_profile_id == StudentProfile.id,
    ).filter(
        StudentCourseAssessment.course_id == course_id,
        StudentCourseAssessment.enrollment_status == EnrollmentStatus.ACTIVE,
    ).filter(
        ~StudentProfile.id.in_(
            db.query(GroupMember.student_profile_id).filter(
                GroupMember.group_id == group_id,
                GroupMember.is_active == True,
            )
        )
    )

    if search and search.strip():
        search = f"%{search.strip()}%"

        query = query.filter(
            or_(
                User.full_name.ilike(search),
                User.email.ilike(search),
                User.phone_number.ilike(search),
            )
        )

    return query.all()


def get_enrolled_student_profile_ids(course_id: str, student_profile_ids: list[str], db: Session):
    return db.query(StudentCourseAssessment.student_profile_id).filter(
        StudentCourseAssessment.course_id == course_id,
        StudentCourseAssessment.enrollment_status == EnrollmentStatus.ACTIVE,
        StudentCourseAssessment.student_profile_id.in_(student_profile_ids),
    ).all()