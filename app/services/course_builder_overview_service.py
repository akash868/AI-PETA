from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.enums import CourseBuilderStep
from app.models.user_model import User
from app.repository.course_builder_intended_learners_repository import (
    get_course_builder_by_id_and_teacher_id,
    get_teacher_profile_by_user_id,
)
from app.repository.course_builder_step_progress_repository import (
    get_all_step_progresses,
)
from app.schemas.course_builder_overview_schema import (
    CourseBuilderOverviewResponse,
    CourseBuilderOverviewStepResponse,
)


def get_course_builder_overview_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> CourseBuilderOverviewResponse:
    teacher_profile = get_teacher_profile_by_user_id(
        db,
        current_user.id,
    )

    if teacher_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found.",
        )

    course_builder = get_course_builder_by_id_and_teacher_id(
        db,
        course_builder_id,
        teacher_profile.id,
    )

    if course_builder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course builder draft not found.",
        )

    step_progress_records = get_all_step_progresses(
        db,
        course_builder.id,
    )

    progress_by_step = {}

    for record in step_progress_records:
        step_name = (
            record.step.value
            if isinstance(record.step, CourseBuilderStep)
            else str(record.step)
        )

        progress_by_step[step_name] = record

    steps = []

    for step in CourseBuilderStep:
        progress_record = progress_by_step.get(step.value)

        is_completed = (
            progress_record is not None
            and progress_record.is_completed
        )

        steps.append(
            CourseBuilderOverviewStepResponse(
                name=step.value,
                is_completed=is_completed,
                is_current=(
                    step.value == course_builder.current_step
                ),
                completed_at=(
                    progress_record.completed_at
                    if is_completed
                    else None
                ),
            )
        )

    completed_steps = sum(
        1
        for step in steps
        if step.is_completed
    )

    total_steps = len(CourseBuilderStep)

    progress_percentage = round(
        (completed_steps / total_steps) * 100
    )

    return CourseBuilderOverviewResponse(
        course_builder_id=course_builder.id,
        status=course_builder.status.value,
        current_step=course_builder.current_step,
        progress_percentage=progress_percentage,
        completed_steps=completed_steps,
        total_steps=total_steps,
        is_submitted=course_builder.is_submitted,
        is_published=course_builder.is_published,
        steps=steps,
    )