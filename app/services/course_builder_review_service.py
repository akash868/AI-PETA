"""Course-builder review pipeline: submit for review, admin review, publish.

Split out of course_service.py, which had grown past 1,000 lines by carrying two
separate concerns. This module owns the course-builder workflow — the stage
where a teacher's draft builder is reviewed and turned into a real Course; the
plain course CRUD/lifecycle stays in course_service.py.
"""

from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.enums import CourseBuilderStatus, CourseLevel, LectureContentType
from app.models.course_builder_model import CourseBuilder
from app.models.course_builder_section_model import CourseBuilderSection
from app.models.course_model import Course, CourseStatus
from app.models.course_model import CourseDifficulty as CourseModelDifficulty
from app.models.course_progress_model import CourseProgress
from app.models.coursemodule_model import CourseModule
from app.models.lesson_content_model import LessonContent
from app.models.lesson_model import Lesson, LessonType
from app.models.user_model import User
from app.repository.course_repository import get_teacher_profile_by_user_id
from app.services.content_url_service import resolve_secure_content_url
from app.schemas.course_schema import (
    CourseBuilderPublishResponse,
    CourseBuilderReviewLessonResponse,
    CourseBuilderReviewModuleResponse,
    CourseBuilderReviewResponse,
    CourseBuilderSubmitResponse,
)


def _is_admin(current_user: User) -> bool:
    return current_user.role.name.lower() == "admin"


def _get_course_builder_for_review(
    db: Session,
    course_builder_id: str,
) -> CourseBuilder | None:
    return (
        db.query(CourseBuilder)
        .options(
            joinedload(CourseBuilder.teacher_profile),
            joinedload(CourseBuilder.sections).joinedload(
                CourseBuilderSection.lectures
            ),
        )
        .filter(CourseBuilder.id == course_builder_id)
        .first()
    )


def _ensure_course_builder_access(
    db: Session,
    current_user: User,
    course_builder: CourseBuilder,
) -> None:
    if _is_admin(current_user):
        return

    teacher_profile = get_teacher_profile_by_user_id(
        db,
        current_user.id,
    )

    if (
        teacher_profile is None
        or course_builder.teacher_profile_id != teacher_profile.id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this course builder.",
        )


def _map_builder_level_to_course_difficulty(
    level: CourseLevel | None,
) -> CourseModelDifficulty:
    if level == CourseLevel.INTERMEDIATE:
        return CourseModelDifficulty.INTERMEDIATE

    if level == CourseLevel.EXPERT:
        return CourseModelDifficulty.ADVANCED

    return CourseModelDifficulty.BEGINNER


def _map_builder_lecture_type(
    lecture_type: LectureContentType,
) -> LessonType:
    if lecture_type == LectureContentType.PDF:
        return LessonType.PDF

    if lecture_type == LectureContentType.VIDEO:
        return LessonType.VIDEO

    return LessonType.TEXT


def _clear_published_course_modules(
    db: Session,
    course: Course,
) -> None:
    lesson_ids: list[str] = [
        lesson.id
        for module in course.modules
        for lesson in module.lessons
    ]
    lesson_id_set = set(lesson_ids)

    if lesson_ids:
        course_progress_records = (
            db.query(CourseProgress)
            .filter(
                or_(
                    CourseProgress.last_accessed_lesson_id.in_(lesson_ids),
                    CourseProgress.next_lesson_id.in_(lesson_ids),
                )
            )
            .all()
        )

        for progress in course_progress_records:
            if progress.last_accessed_lesson_id in lesson_id_set:
                progress.last_accessed_lesson_id = None
            if progress.next_lesson_id in lesson_id_set:
                progress.next_lesson_id = None

    for module in list(course.modules):
        for activity in list(module.learning_activities):
            activity.module_id = None

        for module_topic in list(module.module_topics):
            db.delete(module_topic)

        for lesson in list(module.lessons):
            for recommendation in list(lesson.ai_recommendations):
                recommendation.lesson_id = None

        db.delete(module)

    db.flush()


def get_course_builder_review_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> CourseBuilderReviewResponse:
    course_builder = _get_course_builder_for_review(
        db,
        course_builder_id,
    )

    if course_builder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course builder not found.",
        )

    _ensure_course_builder_access(
        db,
        current_user,
        course_builder,
    )

    sections = sorted(
        course_builder.sections,
        key=lambda section: section.display_order,
    )

    return CourseBuilderReviewResponse(
        id=course_builder.id,
        course_id=course_builder.course_id,
        title=course_builder.course_title,
        description=course_builder.course_description,
        category_id=course_builder.category_id,
        thumbnail_url=resolve_secure_content_url(course_builder.thumbnail_url),
        difficulty_level=(
            course_builder.level.value
            if course_builder.level
            else None
        ),
        status=course_builder.status.value,
        modules=[
            CourseBuilderReviewModuleResponse(
                id=section.id,
                module_name=section.section_title,
                description=section.section_description,
                display_order=section.display_order,
                lessons=[
                    CourseBuilderReviewLessonResponse(
                        id=lecture.id,
                        lesson_title=lecture.lecture_title,
                        lesson_type=lecture.lecture_type.value,
                        display_order=lecture.display_order,
                        has_content=lecture.content is not None,
                    )
                    for lecture in sorted(
                        section.lectures,
                        key=lambda item: item.display_order,
                    )
                ],
            )
            for section in sections
        ],
    )


def submit_course_builder_for_review_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> CourseBuilderSubmitResponse:
    course_builder = _get_course_builder_for_review(
        db,
        course_builder_id,
    )

    if course_builder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course builder not found.",
        )

    _ensure_course_builder_access(
        db,
        current_user,
        course_builder,
    )

    if not course_builder.course_title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course title is required before submitting for review.",
        )

    if not course_builder.course_description:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course description is required before submitting for review.",
        )

    if not course_builder.category_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course category is required before submitting for review.",
        )

    course_builder.status = CourseBuilderStatus.UNDER_REVIEW
    course_builder.is_submitted = True
    course_builder.submitted_at = datetime.utcnow()
    course_builder.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(course_builder)

    return CourseBuilderSubmitResponse(
        message="Course submitted for review successfully.",
        course_builder_id=course_builder.id,
        status=course_builder.status.value,
    )


def publish_course_builder_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> CourseBuilderPublishResponse:
    course_builder = _get_course_builder_for_review(
        db,
        course_builder_id,
    )

    if course_builder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course builder not found.",
        )

    if not _is_admin(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an admin can publish reviewed course builders.",
        )

    if not course_builder.course_title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course title is required before publishing.",
        )

    if not course_builder.course_description:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course description is required before publishing.",
        )

    if not course_builder.category_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course category is required before publishing.",
        )

    teacher_profile = course_builder.teacher_profile

    if teacher_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found.",
        )

    course = (
        db.query(Course)
        .options(
            joinedload(Course.modules).joinedload(CourseModule.lessons)
        )
        .filter(Course.id == course_builder.course_id)
        .first()
        if course_builder.course_id
        else None
    )

    published_at = datetime.utcnow()

    if course is None:
        course = Course(
            created_by=teacher_profile.user_id,
            instructor_teacher_profile_id=teacher_profile.id,
            category_id=course_builder.category_id,
            title=course_builder.course_title,
            description=course_builder.course_description,
            thumbnail_url=course_builder.thumbnail_url,
            difficulty_level=_map_builder_level_to_course_difficulty(
                course_builder.level
            ),
            status=CourseStatus.PUBLISHED,
            published_at=published_at,
            is_active=True,
        )
        db.add(course)
        db.flush()
        course_builder.course_id = course.id
    else:
        course.category_id = course_builder.category_id
        course.title = course_builder.course_title
        course.description = course_builder.course_description
        course.thumbnail_url = course_builder.thumbnail_url
        course.difficulty_level = _map_builder_level_to_course_difficulty(
            course_builder.level
        )
        course.status = CourseStatus.PUBLISHED
        course.published_at = published_at
        course.updated_at = published_at

        _clear_published_course_modules(db, course)

    for section in sorted(
        course_builder.sections,
        key=lambda item: item.display_order,
    ):
        module = CourseModule(
            course_id=course.id,
            module_name=section.section_title,
            description=section.section_description,
            display_order=section.display_order,
        )
        db.add(module)
        db.flush()

        for lecture in sorted(
            section.lectures,
            key=lambda item: item.display_order,
        ):
            lesson = Lesson(
                module_id=module.id,
                lesson_title=lecture.lecture_title,
                lesson_description=lecture.lecture_description,
                lesson_type=_map_builder_lecture_type(
                    lecture.lecture_type
                ),
                duration_seconds=lecture.duration_seconds,
                display_order=lecture.display_order,
                is_preview=lecture.is_preview,
            )
            db.add(lesson)
            db.flush()

            if lecture.content:
                db.add(
                    LessonContent(
                        lesson_id=lesson.id,
                        content_url=lecture.content.content_url,
                        text_content=lecture.content.text_content,
                        original_file_name=lecture.content.original_file_name,
                        file_size=lecture.content.file_size,
                        mime_type=lecture.content.mime_type,
                        page_count=lecture.content.page_count,
                    )
                )

    course_builder.status = CourseBuilderStatus.PUBLISHED
    course_builder.is_published = True
    course_builder.published_at = published_at
    course_builder.updated_at = published_at

    db.commit()
    db.refresh(course)
    db.refresh(course_builder)

    return CourseBuilderPublishResponse(
        message="Course published successfully.",
        course_id=course.id,
    )
