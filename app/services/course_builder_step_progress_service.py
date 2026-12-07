from sqlalchemy.orm import Session

from app.core.enums import CourseBuilderStep
from app.models.course_builder_model import CourseBuilder
from app.repository.course_builder_step_progress_repository import (
    count_completed_steps,
    set_step_completion,
)


TOTAL_COURSE_BUILDER_STEPS = len(CourseBuilderStep)


def set_step_completion_and_update_progress(
    db: Session,
    course_builder: CourseBuilder,
    step: CourseBuilderStep,
    is_completed: bool,
) -> int:
    set_step_completion(
        db,
        course_builder.id,
        step,
        is_completed,
    )

    db.flush()

    completed_steps = count_completed_steps(
        db,
        course_builder.id,
    )

    progress_percentage = round(
        (completed_steps / TOTAL_COURSE_BUILDER_STEPS) * 100
    )

    course_builder.current_step = step.value
    course_builder.progress_percentage = progress_percentage

    db.add(course_builder)

    return progress_percentage


def mark_step_completed_and_update_progress(
    db: Session,
    course_builder: CourseBuilder,
    step: CourseBuilderStep,
) -> int:
    return set_step_completion_and_update_progress(
        db,
        course_builder,
        step,
        True,
    )