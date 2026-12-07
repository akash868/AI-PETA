from datetime import datetime

from sqlalchemy.orm import Session

from app.core.enums import CourseBuilderStep
from app.models.course_builder_step_progress_model import (
    CourseBuilderStepProgress,
)


def get_step_progress(
    db: Session,
    course_builder_id: str,
    step: CourseBuilderStep,
) -> CourseBuilderStepProgress | None:
    return (
        db.query(CourseBuilderStepProgress)
        .filter(
            CourseBuilderStepProgress.course_builder_id
            == course_builder_id,
            CourseBuilderStepProgress.step == step,
        )
        .first()
    )


def get_all_step_progresses(
    db: Session,
    course_builder_id: str,
) -> list[CourseBuilderStepProgress]:
    return (
        db.query(CourseBuilderStepProgress)
        .filter(
            CourseBuilderStepProgress.course_builder_id
            == course_builder_id,
        )
        .all()
    )


def count_completed_steps(
    db: Session,
    course_builder_id: str,
) -> int:
    return (
        db.query(CourseBuilderStepProgress)
        .filter(
            CourseBuilderStepProgress.course_builder_id
            == course_builder_id,
            CourseBuilderStepProgress.is_completed.is_(True),
        )
        .count()
    )


def set_step_completion(
    db: Session,
    course_builder_id: str,
    step: CourseBuilderStep,
    is_completed: bool,
) -> CourseBuilderStepProgress:
    step_progress = get_step_progress(
        db,
        course_builder_id,
        step,
    )

    completed_at = datetime.utcnow() if is_completed else None

    if step_progress is None:
        step_progress = CourseBuilderStepProgress(
            course_builder_id=course_builder_id,
            step=step,
            is_completed=is_completed,
            completed_at=completed_at,
        )
    else:
        step_progress.is_completed = is_completed

        if not is_completed:
            step_progress.completed_at = None
        elif step_progress.completed_at is None:
            step_progress.completed_at = completed_at

    db.add(step_progress)

    return step_progress


def mark_step_as_completed(
    db: Session,
    course_builder_id: str,
    step: CourseBuilderStep,
) -> CourseBuilderStepProgress:
    return set_step_completion(
        db,
        course_builder_id,
        step,
        True,
    )