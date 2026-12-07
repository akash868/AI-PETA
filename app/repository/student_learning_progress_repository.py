from collections import namedtuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.lesson_model import Lesson
from app.models.lesson_progress_model import LessonProgress

StudentProgress = namedtuple(
    "StudentProgress", ["completed_lessons", "total_lessons"]
)


def get_student_overall_progress(
    db: Session,
    student_profile_id: str,
) -> StudentProgress:
    total_lessons = db.query(func.count(Lesson.id)).scalar() or 0

    completed_lessons = (
        db.query(func.count(LessonProgress.id))
        .filter(
            LessonProgress.student_profile_id == student_profile_id,
            LessonProgress.is_completed.is_(True),
        )
        .scalar()
        or 0
    )

    return StudentProgress(
        completed_lessons=completed_lessons,
        total_lessons=total_lessons,
    )


def get_student_total_learning_time(
    db: Session,
    student_profile_id: str,
) -> int:
    return (
        db.query(
            func.coalesce(
                func.sum(LessonProgress.time_spent_seconds), 0
            )
        )
        .filter(
            LessonProgress.student_profile_id == student_profile_id
        )
        .scalar()
        or 0
    )


def get_student_activity_dates(
    db: Session,
    student_profile_id: str,
):
    rows = (
        db.query(
            LessonProgress.last_accessed_at,
            LessonProgress.completed_at,
        )
        .filter(
            LessonProgress.student_profile_id == student_profile_id
        )
        .all()
    )

    activity_dates = set()

    for last_accessed_at, completed_at in rows:
        if last_accessed_at:
            activity_dates.add(last_accessed_at.date())
        if completed_at:
            activity_dates.add(completed_at.date())

    return activity_dates
 
