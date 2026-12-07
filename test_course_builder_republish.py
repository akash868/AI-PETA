"""Self-check for re-publishing a course builder over an existing course."""

from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.database import Base
from app.core.enums import (
    AIGenerationSource,
    AIRecommendationStatus,
    AIRecommendationType,
    CourseBuilderStatus,
    LectureContentType,
    LearningActivityStatus,
    LearningActivityType,
)
from app.models.ai_recommendation_model import AIRecommendation
from app.models.course_builder_lecture_content_model import (
    CourseBuilderLectureContent,
)
from app.models.course_builder_lecture_model import CourseBuilderLecture
from app.models.course_builder_model import CourseBuilder
from app.models.course_builder_section_model import CourseBuilderSection
from app.models.course_category_model import CourseCategory
from app.models.course_progress_model import CourseProgress
from app.models.learning_activity_model import LearningActivity
from app.models.module_topic_mapping_model import ModuleTopic
from app.models.role_model import Role
from app.models.student_profile_model import StudentProfile
from app.models.teacher_profile_model import TeacherProfile
from app.models.topic_model import Topic
from app.models.user_model import User
from app.services.course_builder_review_service import (
    publish_course_builder_service,
)


def _user(user_id: str, role_id: str, name: str) -> User:
    return User(
        id=user_id,
        role_id=role_id,
        full_name=name,
        email=f"{user_id}@example.com",
        password_hash="hash",
        is_verified=True,
        agree_to_terms=True,
    )


def main():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()

    admin_role = Role(id="role-admin", name="admin")
    teacher_role = Role(id="role-teacher", name="teacher")
    student_role = Role(id="role-student", name="student")
    db.add_all([admin_role, teacher_role, student_role])

    admin = _user("admin-1", admin_role.id, "Admin")
    teacher = _user("teacher-1", teacher_role.id, "Teacher")
    student_user = _user("student-1", student_role.id, "Student")
    db.add_all([admin, teacher, student_user])
    db.add(TeacherProfile(id="teacher-profile-1", user_id=teacher.id, school_name="School"))
    db.add(StudentProfile(id="student-profile-1", user_id=student_user.id, grade="8"))
    db.add(CourseCategory(id="category-1", name="IT & Software"))

    builder = CourseBuilder(
        id="builder-1",
        teacher_profile_id="teacher-profile-1",
        course_title="Gen AI",
        course_description="Basics",
        category_id="category-1",
        status=CourseBuilderStatus.UNDER_REVIEW,
    )
    section = CourseBuilderSection(
        id="builder-section-1",
        course_builder_id=builder.id,
        section_title="Gen AI",
        display_order=1,
    )
    lecture = CourseBuilderLecture(
        id="builder-lecture-1",
        section_id=section.id,
        lecture_title="Introduction",
        lecture_type=LectureContentType.PDF,
        display_order=1,
    )
    content = CourseBuilderLectureContent(
        id="builder-content-1",
        lecture_id=lecture.id,
        content_url="s3://bucket/course-builder.pdf",
        original_file_name="course-builder.pdf",
        file_size=1024,
        mime_type="application/pdf",
        page_count=1,
    )
    db.add_all([builder, section, lecture, content])
    db.commit()

    first = publish_course_builder_service(db, admin, builder.id)
    old_topic = Topic(
        id="topic-1",
        course_id=first.course_id,
        name="Intro topic",
        display_order=1,
    )
    db.add(old_topic)
    db.flush()

    old_module = db.get(CourseBuilder, builder.id).production_course.modules[0]
    old_lesson = old_module.lessons[0]
    db.add(
        ModuleTopic(
            id="module-topic-1",
            module_id=old_module.id,
            topic_id=old_topic.id,
            display_order=1,
        )
    )
    db.add(
        LearningActivity(
            id="activity-1",
            student_profile_id="student-profile-1",
            activity_type=LearningActivityType.MODULE,
            status=LearningActivityStatus.IN_PROGRESS,
            module_id=old_module.id,
            started_at=datetime.utcnow(),
        )
    )
    db.add(
        CourseProgress(
            id="course-progress-1",
            student_profile_id="student-profile-1",
            course_id=first.course_id,
            total_lessons=1,
            last_accessed_lesson_id=old_lesson.id,
            next_lesson_id=old_lesson.id,
        )
    )
    db.add(
        AIRecommendation(
            id="recommendation-1",
            student_profile_id="student-profile-1",
            recommendation_type=AIRecommendationType.LESSON,
            course_id=first.course_id,
            lesson_id=old_lesson.id,
            title="Continue",
            status=AIRecommendationStatus.PENDING,
            generation_source=AIGenerationSource.STATIC,
            generated_at=datetime.utcnow(),
        )
    )
    db.commit()

    lecture.lecture_title = "Republished introduction"
    db.commit()

    second = publish_course_builder_service(db, admin, builder.id)
    assert second.course_id == first.course_id

    db.refresh(old_topic)
    progress = db.get(CourseProgress, "course-progress-1")
    activity = db.get(LearningActivity, "activity-1")
    recommendation = db.get(AIRecommendation, "recommendation-1")
    course = db.get(CourseBuilder, builder.id).production_course

    assert progress.last_accessed_lesson_id is None
    assert progress.next_lesson_id is None
    assert activity.module_id is None
    assert recommendation.lesson_id is None
    assert len(course.modules) == 1
    assert course.modules[0].lessons[0].lesson_title == "Republished introduction"

    print("OK")


if __name__ == "__main__":
    main()
