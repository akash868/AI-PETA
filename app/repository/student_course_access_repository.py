from datetime import datetime

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session, joinedload

from app.models.course_builder_model import CourseBuilder
from app.models.course_model import Course, CourseStatus
from app.models.coursemodule_model import CourseModule
from app.models.course_progress_model import CourseProgress
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.lesson_model import Lesson
from app.models.lesson_progress_model import LessonProgress
from app.models.student_profile_model import StudentProfile
from app.models.teacher_profile_model import TeacherProfile
from app.models.user_model import User


def _join_accessible_courses(
    query,
    db: Session,
    student_profile_id: str,
):
    now = datetime.utcnow()

    # Students can only access courses they have purchased.
    query = query.join(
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
) -> StudentProfile | None:
    return (
        db.query(StudentProfile)
        .filter(StudentProfile.user_id == user_id)
        .first()
    )


def get_assigned_courses_by_student_id(
    db: Session,
    student_profile_id: str,
) -> list[Course]:
    query = (
        db.query(Course)
        .options(joinedload(Course.instructor))
    )

    return (
        _join_accessible_courses(
            query,
            db,
            student_profile_id,
        )
        .order_by(Course.title.asc())
        .all()
    )


def get_assigned_course_summaries(
    db: Session,
    student_profile_id: str,
) -> list[dict]:
    query = (
        db.query(
            Course.id.label("id"),
            Course.title.label("title"),
            Course.description.label("description"),
            Course.thumbnail_url.label("thumbnail_url"),
            Course.difficulty_level.label("difficulty_level"),
            User.full_name.label("instructor_name"),
            func.count(func.distinct(Lesson.id)).label("total_lessons"),
            func.count(func.distinct(LessonProgress.lesson_id)).label(
                "completed_lessons"
            ),
        )
        .outerjoin(
            TeacherProfile,
            TeacherProfile.id == Course.instructor_teacher_profile_id,
        )
        .outerjoin(User, User.id == TeacherProfile.user_id)
        .outerjoin(CourseModule, CourseModule.course_id == Course.id)
        .outerjoin(Lesson, Lesson.module_id == CourseModule.id)
        .outerjoin(
            LessonProgress,
            and_(
                LessonProgress.lesson_id == Lesson.id,
                LessonProgress.student_profile_id == student_profile_id,
                LessonProgress.is_completed.is_(True),
            ),
        )
    )

    rows = (
        _join_accessible_courses(
            query,
            db,
            student_profile_id,
        )
        .group_by(
            Course.id,
            Course.title,
            Course.description,
            Course.thumbnail_url,
            Course.difficulty_level,
            User.full_name,
        )
        .order_by(Course.title.asc())
        .all()
    )

    summaries = []
    for row in rows:
        total_lessons = row.total_lessons or 0
        completed_lessons = row.completed_lessons or 0
        progress_percentage = (
            round((completed_lessons / total_lessons) * 100)
            if total_lessons > 0
            else 0
        )

        summaries.append(
            {
                "id": row.id,
                "title": row.title,
                "description": row.description,
                "thumbnail_url": row.thumbnail_url,
                "difficulty_level": row.difficulty_level.value,
                "instructor_name": row.instructor_name,
                "completed_lessons": completed_lessons,
                "total_lessons": total_lessons,
                "progress_percentage": progress_percentage,
                "is_completed": (
                    total_lessons > 0
                    and completed_lessons == total_lessons
                ),
            }
        )

    return summaries


def get_assigned_course_count(
    db: Session,
    student_profile_id: str,
) -> int:
    query = db.query(func.count(func.distinct(Course.id)))

    return (
        _join_accessible_courses(
            query,
            db,
            student_profile_id,
        )
        .scalar()
        or 0
    )


def get_assigned_course_by_id(
    db: Session,
    student_profile_id: str,
    course_id: str,
) -> Course | None:
    query = (
        db.query(Course)
        .options(
            joinedload(Course.instructor),
            joinedload(Course.modules).joinedload(
                CourseModule.lessons
            ),
        )
        .filter(Course.id == course_id)
    )

    return (
        _join_accessible_courses(
            query,
            db,
            student_profile_id,
        )
        .first()
    )


def get_assigned_lesson_by_id(
    db: Session,
    student_profile_id: str,
    lesson_id: str,
) -> Lesson | None:
    query = (
        db.query(Lesson)
        .join(CourseModule, CourseModule.id == Lesson.module_id)
        .join(Course, Course.id == CourseModule.course_id)
        .options(
            joinedload(Lesson.lesson_content),
            joinedload(Lesson.module),
        )
        .filter(Lesson.id == lesson_id)
    )

    return (
        _join_accessible_courses(
            query,
            db,
            student_profile_id,
        )
        .filter(
            Lesson.id == lesson_id
        )
        .first()
    )


def get_ordered_lessons_by_course_id(
    db: Session,
    course_id: str,
) -> list[Lesson]:
    return (
        db.query(Lesson)
        .join(CourseModule, CourseModule.id == Lesson.module_id)
        .filter(CourseModule.course_id == course_id)
        .order_by(
            CourseModule.display_order.asc(),
            Lesson.display_order.asc(),
        )
        .all()
    )


def get_completed_lesson_ids(
    db: Session,
    student_profile_id: str,
    course_id: str,
) -> set[str]:
    rows = (
        db.query(LessonProgress.lesson_id)
        .join(Lesson, Lesson.id == LessonProgress.lesson_id)
        .join(CourseModule, CourseModule.id == Lesson.module_id)
        .filter(
            LessonProgress.student_profile_id
            == student_profile_id,
            LessonProgress.is_completed.is_(True),
            CourseModule.course_id == course_id,
        )
        .all()
    )

    return {lesson_id for (lesson_id,) in rows}


def get_lesson_progress_by_course_id(
    db: Session,
    student_profile_id: str,
    course_id: str,
) -> dict[str, LessonProgress]:
    rows = (
        db.query(LessonProgress)
        .join(Lesson, Lesson.id == LessonProgress.lesson_id)
        .join(CourseModule, CourseModule.id == Lesson.module_id)
        .filter(
            LessonProgress.student_profile_id
            == student_profile_id,
            CourseModule.course_id == course_id,
        )
        .all()
    )

    return {progress.lesson_id: progress for progress in rows}


def get_lesson_progress(
    db: Session,
    student_profile_id: str,
    lesson_id: str,
) -> LessonProgress | None:
    return (
        db.query(LessonProgress)
        .filter(
            LessonProgress.student_profile_id
            == student_profile_id,
            LessonProgress.lesson_id == lesson_id,
        )
        .first()
    )


def get_course_progress(
    db: Session,
    student_profile_id: str,
    course_id: str,
) -> CourseProgress | None:
    return (
        db.query(CourseProgress)
        .filter(
            CourseProgress.student_profile_id
            == student_profile_id,
            CourseProgress.course_id == course_id,
        )
        .first()
    )


def save_lesson_progress(
    db: Session,
    student_profile_id: str,
    lesson_id: str,
    watch_percentage: int | None = None,
    time_spent_seconds: int | None = None,
    is_completed: bool = False,
) -> LessonProgress:
    progress = get_lesson_progress(
        db,
        student_profile_id,
        lesson_id,
    )

    if progress is None:
        progress = LessonProgress(
            student_profile_id=student_profile_id,
            lesson_id=lesson_id,
        )
        db.add(progress)

    if watch_percentage is not None:
        progress.watch_percentage = watch_percentage

    if time_spent_seconds is not None:
        progress.time_spent_seconds = max(
            progress.time_spent_seconds or 0,
            time_spent_seconds,
        )

    progress.last_accessed_at = datetime.utcnow()

    if is_completed:
        progress.is_completed = True
        progress.watch_percentage = 100
        progress.completed_at = datetime.utcnow()

    return progress


def save_course_progress(
    db: Session,
    student_profile_id: str,
    course_id: str,
    ordered_lessons: list[Lesson],
    completed_lesson_ids: set[str],
    last_accessed_lesson_id: str | None = None,
) -> CourseProgress:
    progress = get_course_progress(
        db,
        student_profile_id,
        course_id,
    )

    if progress is None:
        progress = CourseProgress(
            student_profile_id=student_profile_id,
            course_id=course_id,
        )
        db.add(progress)

    total_lessons = len(ordered_lessons)
    completed_lessons = len(completed_lesson_ids)

    next_lesson = next(
        (
            lesson
            for lesson in ordered_lessons
            if lesson.id not in completed_lesson_ids
        ),
        None,
    )

    progress.total_lessons = total_lessons
    progress.completed_lessons = completed_lessons
    progress.progress_percentage = (
        round((completed_lessons / total_lessons) * 100)
        if total_lessons > 0
        else 0
    )
    progress.next_lesson_id = (
        next_lesson.id
        if next_lesson
        else None
    )
    progress.is_completed = (
        total_lessons > 0
        and completed_lessons == total_lessons
    )

    if last_accessed_lesson_id is not None:
        progress.last_accessed_lesson_id = (
            last_accessed_lesson_id
        )

    if progress.is_completed and progress.completed_at is None:
        progress.completed_at = datetime.utcnow()

    if not progress.is_completed:
        progress.completed_at = None

    return progress

def get_course_duration(
    db: Session,
    course_id: str,
) -> str:
    course_builder = (
        db.query(CourseBuilder)
        .filter(
            CourseBuilder.course_id == course_id
        )
        .first()
    )

    if not course_builder or not course_builder.estimated_duration:
        return ""

    return course_builder.estimated_duration
