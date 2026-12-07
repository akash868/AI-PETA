from typing import Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.course_subject_model import CourseSubject
from app.models.role_model import Role
from app.models.subject_model import Subject
from app.models.country_model import Country
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User
from app.models.course_model import Course
from app.models.course_category_model import CourseCategory
from app.models.topic_model import Topic
from app.models.group_model import Group
from app.models.group_member_model import GroupMember

def get_roles(db: Session):

    roles = (
        db.query(Role)
        .filter(Role.name != "admin") # Admin role should not be available in the dropdown
        .order_by(Role.name)
        .all()
    )
    return [
        {
            "id": role.id,
            "name": role.name
        }
        for role in roles
    ]


def get_subjects(
    db: Session,
    search: Optional[str] = None,
):
    query = (
        db.query(Subject)
        .order_by(Subject.name)
    )

    if search and search.strip():
        search_term = f"%{search.strip()}%"

        query = query.filter(
            Subject.name.ilike(search_term)
        )

    subjects = query.all()

    return [
        {
            "id": subject.id,
            "name": subject.name,
        }
        for subject in subjects
    ]

def get_course_subjects(db: Session, course_id: str):
    subjects = (
        db.query(Subject)
        .join(CourseSubject, CourseSubject.subject_id == Subject.id)
        .filter(CourseSubject.course_id == course_id)
        .order_by(Subject.name)
        .all()
    )
    return [
        {
            "id": subject.id,
            "name": subject.name,
        }
        for subject in subjects
    ]

def get_countries(db: Session):

    countries = (
        db.query(Country)
        .filter(Country.is_active == True)
        .order_by(Country.name)
        .all()
    )
    return [
        {
            "id": country.id,
            "name": country.name,
            "iso_code": country.iso_code,
            "phone_code": country.phone_code
        }
        for country in countries
    ]


def get_student_details(db):
    results = (
        db.query(User, StudentProfile)
        .join(StudentProfile, User.id == StudentProfile.user_id)
        .filter(User.role.has(name="student"))
        .all()
    )
    
    return [
        {
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email if user.email else "",
            "phone_number": user.phone_number if user.phone_number else "",
            "student_profile_id": profile.id if profile else ""
        }
        for user, profile in results
    ]
    
def get_course_categories_service(db):
    categories = (
        db.query(CourseCategory)
        .order_by(CourseCategory.name)
        .all()
    )
    return [
        {
            "id": category.id,
            "name": category.name
        }
        for category in categories
    ]
    
def get_topics(
    db: Session,
    search: Optional[str] = None,
    course_id: Optional[str] = None,
):
    query = (
        db.query(Topic)
        .order_by(Topic.name)
    )

    if course_id:
        query = query.filter(Topic.course_id == course_id)

        if not search or not search.strip():
            existing_topic = query.first()

            if existing_topic is None:
                course = (
                    db.query(Course)
                    .filter(Course.id == course_id)
                    .first()
                )

                if course is not None:
                    topic = Topic(
                        course_id=course.id,
                        name=course.title,
                        description=course.description,
                        display_order=1,
                        is_active=True,
                    )
                    db.add(topic)
                    db.commit()
                    db.refresh(topic)

                    return [
                        {
                            "id": topic.id,
                            "name": topic.name,
                        }
                    ]

    if search and search.strip():
        search_term = f"%{search.strip()}%"

        query = query.filter(
            Topic.name.ilike(search_term)
        )

    topics = query.all()

    return [
        {
            "id": topic.id,
            "name": topic.name,
        }
        for topic in topics
    ]

def get_group_list(db: Session):
    results = (
        db.query(
            Group.id.label("id"),
            Group.name.label("name"),
            func.count(GroupMember.student_profile_id.distinct()).label(
                "student_count"
            ),
        )
        .outerjoin(
            GroupMember,
            GroupMember.group_id == Group.id,
        )
        .group_by(Group.id, Group.name)
        .order_by(Group.name)
        .all()
    )

    return [
        {
            "id": row.id,
            "name": row.name,
            "student_count": row.student_count,
        }
        for row in results
    ]