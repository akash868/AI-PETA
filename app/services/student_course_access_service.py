from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.course_model import Course
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.lesson_model import Lesson
from app.models.user_model import User
from app.core.enums import AINotificationType
from app.services.ai_notification_service import notify_teacher
from app.repository.student_course_access_repository import (
    get_assigned_course_by_id,
    get_assigned_course_count,
    get_assigned_course_summaries,
    get_assigned_lesson_by_id,
    get_completed_lesson_ids,
    get_course_duration,
    get_lesson_progress_by_course_id,
    get_ordered_lessons_by_course_id,
    get_student_profile_by_user_id,
    save_course_progress,
    save_lesson_progress,
)
from app.schemas.student_course_access_schema import (
    UpdateLessonProgressRequest,
)
from app.services.content_url_service import resolve_secure_content_url
from app.services.course_access_activation_service import (
    validate_course_access,
    validate_lesson_access,
)

def _notify_if_module_completed(db, current_user, lesson, ordered_lessons, completed_lesson_ids) -> None:
    """Tell the course's teacher when this newly completed lesson was the module's last one."""
    if not all(
        item.id in completed_lesson_ids
        for item in ordered_lessons
        if item.module_id == lesson.module_id
    ):
        return
    course = lesson.module.course
    notify_teacher(
        db,
        course.created_by,
        AINotificationType.STUDENT_ACTIVITY,
        "Student Activity",
        f'Student {current_user.full_name} completed {lesson.module.module_name} in "{course.title}".',
        target_route="/teacher/student-analytics/students",
    )


def get_student_profile_id(
    db: Session,
    current_user: User,
) -> str:
    student_profile = get_student_profile_by_user_id(
        db,
        current_user.id,
    )

    if student_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found.",
        )

    return student_profile.id


def get_instructor_name(
    course: Course,
) -> str | None:
    instructor = getattr(course, "instructor", None)
    instructor_user = getattr(instructor, "user", None)

    return getattr(instructor_user, "full_name", None)


def get_lesson_type_value(
    lesson: Lesson,
) -> str:
    return lesson.lesson_type.value


def get_course_progress_data(
    db: Session,
    student_profile_id: str,
    course_id: str,
):
    ordered_lessons = get_ordered_lessons_by_course_id(
        db,
        course_id,
    )

    completed_lesson_ids = get_completed_lesson_ids(
        db,
        student_profile_id,
        course_id,
    )

    course_progress = save_course_progress(
        db,
        student_profile_id,
        course_id,
        ordered_lessons,
        completed_lesson_ids,
    )

    return (
        ordered_lessons,
        completed_lesson_ids,
        course_progress,
    )


def get_next_lesson_title(
    ordered_lessons: list[Lesson],
    next_lesson_id: str | None,
) -> str | None:
    if next_lesson_id is None:
        return None

    next_lesson = next(
        (
            lesson
            for lesson in ordered_lessons
            if lesson.id == next_lesson_id
        ),
        None,
    )

    return next_lesson.lesson_title if next_lesson else None


def get_my_courses_service(
    db: Session,
    current_user: User,
) -> list[dict]:
    student_profile_id = get_student_profile_id(
        db,
        current_user,
    )

    summaries = get_assigned_course_summaries(
        db,
        student_profile_id,
    )

    for summary in summaries:
        summary["thumbnail_url"] = resolve_secure_content_url(
            summary["thumbnail_url"]
        )

    return summaries


def get_my_course_count_service(
    db: Session,
    current_user: User,
) -> dict:
    student_profile_id = get_student_profile_id(
        db,
        current_user,
    )

    return {
        "count": get_assigned_course_count(db, student_profile_id),
    }


def get_course_details_service(
    db: Session,
    current_user: User,
    course_id: str,
) -> dict:
    student_profile_id = get_student_profile_id(
        db,
        current_user,
    )

    course = get_assigned_course_by_id(
        db,
        student_profile_id,
        course_id,
    )

    if course is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assigned course not found.",
        )

    validate_course_access(
        db,
        current_user,
        course_id=course.id,
    )

    (
        ordered_lessons,
        completed_lesson_ids,
        course_progress,
    ) = get_course_progress_data(
        db,
        student_profile_id,
        course.id,
    )

    lesson_positions = {
        lesson.id: index
        for index, lesson in enumerate(ordered_lessons)
    }
    progress_by_lesson_id = get_lesson_progress_by_course_id(
        db,
        student_profile_id,
        course.id,
    )

    modules_response = []

    for module in sorted(
        course.modules,
        key=lambda item: item.display_order,
    ):
        lessons_response = []

        for lesson in sorted(
            module.lessons,
            key=lambda item: item.display_order,
        ):
            lesson_position = lesson_positions[lesson.id]
            lesson_progress = progress_by_lesson_id.get(lesson.id)
            watch_percentage = (
                lesson_progress.watch_percentage
                if lesson_progress
                else 0
            )
            time_spent_seconds = (
                lesson_progress.time_spent_seconds
                if lesson_progress
                else 0
            )
            is_completed = lesson.id in completed_lesson_ids

            is_locked = any(
                previous_lesson.id not in completed_lesson_ids
                for previous_lesson in ordered_lessons[
                    :lesson_position
                ]
            )

            lessons_response.append(
                {
                    "id": lesson.id,
                    "title": lesson.lesson_title,
                    "description": lesson.lesson_description,
                    "lesson_type": get_lesson_type_value(lesson),
                    "duration_seconds": lesson.duration_seconds,
                    "display_order": lesson.display_order,
                    "watch_percentage": watch_percentage,
                    "time_spent_seconds": time_spent_seconds,
                    "progress_percentage": (
                        100 if is_completed else watch_percentage
                    ),
                    "is_completed": is_completed,
                    "is_locked": is_locked,
                    "is_preview": lesson.is_preview,
                }
            )

        total_module_lessons = len(lessons_response)
        completed_module_lessons = sum(
            1
            for lesson in lessons_response
            if lesson["is_completed"]
        )

        modules_response.append(
            {
                "id": module.id,
                "module_name": module.module_name,
                "description": module.description,
                "display_order": module.display_order,
                "completed_lessons": completed_module_lessons,
                "total_lessons": total_module_lessons,
                "progress_percentage": (
                    round(
                        (
                            completed_module_lessons
                            / total_module_lessons
                        )
                        * 100
                    )
                    if total_module_lessons > 0
                    else 0
                ),
                "lessons": lessons_response,
            }
        )

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    course_duration = get_course_duration(
    db,
    course.id,
    )

    return {
        "id": course.id,
        "title": course.title,
        "description": course.description,
        "thumbnail_url": resolve_secure_content_url(course.thumbnail_url),
        "difficulty_level": course.difficulty_level.value,
        "instructor_name": get_instructor_name(course),
        "duration": course_duration, 
        "completed_lessons": course_progress.completed_lessons,
        "total_lessons": course_progress.total_lessons,
        "progress_percentage": (
            course_progress.progress_percentage
        ),
        "is_completed": course_progress.is_completed,
        "completed_at": course_progress.completed_at,
        "last_accessed_lesson_id": (
            course_progress.last_accessed_lesson_id
        ),
        "last_accessed_lesson_title": get_next_lesson_title(
            ordered_lessons,
            course_progress.last_accessed_lesson_id,
        ),
        "next_lesson_id": course_progress.next_lesson_id,
        "next_lesson_title": get_next_lesson_title(
            ordered_lessons,
            course_progress.next_lesson_id,
        ),
        "modules": modules_response,
    }


def get_lesson_content_service(
    db: Session,
    current_user: User,
    lesson_id: str,
) -> dict:
    student_profile_id = get_student_profile_id(
        db,
        current_user,
    )

    lesson = get_assigned_lesson_by_id(
        db,
        student_profile_id,
        lesson_id,
    )

    if lesson is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lesson not found in your assigned courses.",
        )

    validate_course_access(
        db,
        current_user,
        course_id=lesson.module.course_id,
    )

    (
        ordered_lessons,
        completed_lesson_ids,
        _,
    ) = get_course_progress_data(
        db,
        student_profile_id,
        lesson.module.course_id,
    )

    lesson_index = next(
        index
        for index, item in enumerate(ordered_lessons)
        if item.id == lesson.id
    )

    is_locked = any(
        previous_lesson.id not in completed_lesson_ids
        for previous_lesson in ordered_lessons[:lesson_index]
    )

    validate_lesson_access(
        db,
        current_user,
        lesson,
    )

    lesson_progress = save_lesson_progress(
        db,
        student_profile_id,
        lesson.id,
    )

    save_course_progress(
        db,
        student_profile_id,
        lesson.module.course_id,
        ordered_lessons,
        completed_lesson_ids,
        last_accessed_lesson_id=lesson.id,
    )

    try:
        db.commit()
        db.refresh(lesson_progress)
    except Exception:
        db.rollback()
        raise

    content = lesson.lesson_content

    return {
        "lesson_id": lesson.id,
        "title": lesson.lesson_title,
        "description": lesson.lesson_description,
        "lesson_type": get_lesson_type_value(lesson),
        "duration_seconds": lesson.duration_seconds,
        "content_url": (
            resolve_secure_content_url(content.content_url)
            if content
            else None
        ),
        "text_content": content.text_content if content else None,
        "original_file_name": (
            content.original_file_name
            if content
            else None
        ),
        "file_size": content.file_size if content else None,
        "mime_type": content.mime_type if content else None,
        "watch_percentage": lesson_progress.watch_percentage,
        "time_spent_seconds": (
            lesson_progress.time_spent_seconds
        ),
        "is_completed": lesson_progress.is_completed,
    }


def update_lesson_progress_service(
    db: Session,
    current_user: User,
    lesson_id: str,
    payload: UpdateLessonProgressRequest,
) -> dict:
    student_profile_id = get_student_profile_id(
        db,
        current_user,
    )

    lesson = get_assigned_lesson_by_id(
        db,
        student_profile_id,
        lesson_id,
    )

    if lesson is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lesson not found.",
        )

    validate_course_access(
        db,
        current_user,
        course_id=lesson.module.course_id,
    )

    ordered_lessons = get_ordered_lessons_by_course_id(
        db,
        lesson.module.course_id,
    )
    completed_lesson_ids = get_completed_lesson_ids(
        db,
        student_profile_id,
        lesson.module.course_id,
    )
    lesson_index = next(
        index
        for index, item in enumerate(ordered_lessons)
        if item.id == lesson.id
    )
    is_locked = any(
        previous_lesson.id not in completed_lesson_ids
        for previous_lesson in ordered_lessons[:lesson_index]
    )

    validate_lesson_access(
        db,
        current_user,
        lesson,
    )

    progress = save_lesson_progress(
        db,
        student_profile_id,
        lesson.id,
        watch_percentage=payload.watch_percentage,
        time_spent_seconds=payload.time_spent_seconds,
        is_completed=payload.watch_percentage >= 100,
    )

    newly_completed = progress.is_completed and lesson.id not in completed_lesson_ids
    if progress.is_completed:
        completed_lesson_ids.add(lesson.id)

    course_progress = save_course_progress(
        db,
        student_profile_id,
        lesson.module.course_id,
        ordered_lessons,
        completed_lesson_ids,
        last_accessed_lesson_id=lesson.id,
    )

    try:
        db.commit()
        db.refresh(progress)
        db.refresh(course_progress)
    except Exception:
        db.rollback()
        raise

    if newly_completed:
        _notify_if_module_completed(db, current_user, lesson, ordered_lessons, completed_lesson_ids)

    return {
        "lesson_id": lesson.id,
        "watch_percentage": progress.watch_percentage,
        "time_spent_seconds": progress.time_spent_seconds,
        "is_completed": progress.is_completed,
        "course_progress_percentage": (
            course_progress.progress_percentage
        ),
        "completed_lessons": course_progress.completed_lessons,
        "total_lessons": course_progress.total_lessons,
        "next_lesson_id": course_progress.next_lesson_id,
        "next_lesson_title": get_next_lesson_title(
            ordered_lessons,
            course_progress.next_lesson_id,
        ),
    }


def complete_lesson_service(
    db: Session,
    current_user: User,
    lesson_id: str,
) -> dict:
    student_profile_id = get_student_profile_id(
        db,
        current_user,
    )

    lesson = get_assigned_lesson_by_id(
        db,
        student_profile_id,
        lesson_id,
    )

    if lesson is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lesson not found.",
        )

    validate_course_access(
        db,
        current_user,
        course_id=lesson.module.course_id,
    )

    (
        ordered_lessons,
        completed_lesson_ids,
        _,
    ) = get_course_progress_data(
        db,
        student_profile_id,
        lesson.module.course_id,
    )

    lesson_index = next(
        index
        for index, item in enumerate(ordered_lessons)
        if item.id == lesson.id
    )

    is_locked = any(
        previous_lesson.id not in completed_lesson_ids
        for previous_lesson in ordered_lessons[:lesson_index]
    )

    validate_lesson_access(
        db,
        current_user,
        lesson,
    )

    lesson_progress = save_lesson_progress(
        db,
        student_profile_id,
        lesson.id,
        is_completed=True,
    )

    newly_completed = lesson.id not in completed_lesson_ids
    completed_lesson_ids.add(lesson.id)

    course_progress = save_course_progress(
        db,
        student_profile_id,
        lesson.module.course_id,
        ordered_lessons,
        completed_lesson_ids,
        last_accessed_lesson_id=lesson.id,
    )

    try:
        db.commit()
        db.refresh(lesson_progress)
        db.refresh(course_progress)
    except Exception:
        db.rollback()
        raise

    if newly_completed:
        _notify_if_module_completed(db, current_user, lesson, ordered_lessons, completed_lesson_ids)

    return {
        "message": "Lesson marked as complete.",
        "lesson_id": lesson.id,
        "course_id": lesson.module.course_id,
        "completed_lessons": (
            course_progress.completed_lessons
        ),
        "total_lessons": course_progress.total_lessons,
        "progress_percentage": (
            course_progress.progress_percentage
        ),
        "next_lesson_id": course_progress.next_lesson_id,
        "next_lesson_title": get_next_lesson_title(
            ordered_lessons,
            course_progress.next_lesson_id,
        ),
        "is_course_completed": course_progress.is_completed,
        "completed_at": lesson_progress.completed_at,
    }



def check_course_entitlement(
    db: Session,
    student_profile_id: str,
    course_id: str,
) -> Entitlement | None:

    now = datetime.utcnow()

    return (
        db.query(Entitlement)
        .filter(
            Entitlement.student_id == student_profile_id,
            Entitlement.course_id == course_id,
            Entitlement.status == EntitlementStatus.ACTIVE,
            Entitlement.access_start_at <= now,
            or_(
                Entitlement.access_expires_at.is_(None),
                Entitlement.access_expires_at >= now,
            ),
        )
        .first()
    )

def get_student_entitled_courses(
    db: Session,
    student_profile_id: str,
):
    """
    Return courses which the student has an active entitlement for.
    """

    now = datetime.utcnow()

    courses = (
        db.query(Course)
        .join(
            Entitlement,
            Entitlement.course_id == Course.id,
        )
        .filter(
            Entitlement.student_id == student_profile_id,
            Entitlement.status == EntitlementStatus.ACTIVE,
            Entitlement.access_start_at <= now,
            or_(
                Entitlement.access_expires_at.is_(None)
                | (Entitlement.access_expires_at >= now)
            ),
        )
        .distinct()
        .all()
    )

    return courses


def get_my_courses_purchased_service(
db: Session,
current_user: User,
search: str | None = None,
filter_status: str = "all",
) -> list[dict]:

    student_profile_id = get_student_profile_id(
        db,
        current_user,
    )

    courses = get_student_entitled_courses(
        db,
        student_profile_id,
    )

    response = []

    for course in courses:

        (
            ordered_lessons,
            completed_lesson_ids,
            course_progress,
        ) = get_course_progress_data(
            db,
            student_profile_id,
            course.id,
        )

        progress_percentage = (
            course_progress.progress_percentage
        )

        is_completed = course_progress.is_completed

        # -------------------------
        # Search
        # -------------------------

        if search:
            if search.lower() not in course.title.lower():
                continue

        # -------------------------
        # Filter
        # -------------------------

        normalized_filter = (
            filter_status.lower()
            if filter_status
            else "all"
        )

        if normalized_filter == "completed":
            if not is_completed:
                continue

        elif normalized_filter == "in_progress":
            if is_completed or progress_percentage == 0:
                continue

        elif normalized_filter != "all":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Invalid filter. "
                    "Use all, in_progress or completed."
                ),
            )

        course_duration = get_course_duration(
            db,
            course.id,
        )

        response.append(
            {
                "id": course.id,
                "title": course.title,
                "description": course.description,
                "thumbnail_url": resolve_secure_content_url(course.thumbnail_url),
                "difficulty_level": (
                    course.difficulty_level.value
                ),
                "instructor_name": get_instructor_name(
                    course
                ),
                "duration": course_duration,

                "progress_percentage": (
                    progress_percentage
                ),

                "completed_lessons": (
                    course_progress.completed_lessons
                ),

                "total_lessons": (
                    course_progress.total_lessons
                ),

                "remaining_lessons": max(
                    course_progress.total_lessons
                    - course_progress.completed_lessons,
                    0,
                ),

                "is_completed": is_completed,

                "last_accessed_lesson_id": (
                    course_progress.last_accessed_lesson_id
                ),
                "last_accessed_lesson_title": get_next_lesson_title(
                    ordered_lessons,
                    course_progress.last_accessed_lesson_id,
                ),

                "next_lesson_id": (
                    course_progress.next_lesson_id
                ),

                "next_lesson_title": (
                    get_next_lesson_title(
                        ordered_lessons,
                        course_progress.next_lesson_id,
                    )
                ),
            }
        )

    return response


def get_completed_courses_service(
    db: Session,
    current_user: User,
) -> list[dict]:

    return get_my_courses_purchased_service(
        db=db,
        current_user=current_user,
        filter_status="completed",
    )
    
