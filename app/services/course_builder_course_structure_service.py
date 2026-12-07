from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.enums import CourseBuilderStep
from app.models.user_model import User
from app.repository.course_builder_course_structure_repository import (
    update_course_structure,
)
from app.repository.course_builder_intended_learners_repository import (
    get_course_builder_by_id_and_teacher_id,
    get_teacher_profile_by_user_id,
)
from app.schemas.course_builder_course_structure_schema import (
    CourseStructureResponse,
    CourseStructureUpdateRequest,
)
from app.services.course_builder_step_progress_service import mark_step_completed_and_update_progress


def get_teacher_profile_id(
    db: Session,
    current_user: User,
) -> str:
    teacher_profile = get_teacher_profile_by_user_id(
        db,
        current_user.id,
    )

    if teacher_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found.",
        )

    return teacher_profile.id


def get_owned_course_builder(
    db: Session,
    current_user: User,
    course_builder_id: str,
):
    teacher_profile_id = get_teacher_profile_id(
        db,
        current_user,
    )

    course_builder = get_course_builder_by_id_and_teacher_id(
        db,
        course_builder_id,
        teacher_profile_id,
    )

    if course_builder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course builder draft not found.",
        )

    return course_builder


def build_course_structure_response(
    course_builder,
) -> CourseStructureResponse:
    return CourseStructureResponse(
        course_builder_id=course_builder.id,
        course_outline=course_builder.course_outline,
        course_format=course_builder.course_format,
        estimated_duration=course_builder.estimated_duration,
        planned_sections=course_builder.planned_sections,
        current_step=course_builder.current_step,
        progress_percentage=(
            course_builder.progress_percentage or 0
        ),
    )


def get_course_structure_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> CourseStructureResponse:
    course_builder = get_owned_course_builder(
        db,
        current_user,
        course_builder_id,
    )

    return build_course_structure_response(
        course_builder,
    )


def update_course_structure_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
    payload: CourseStructureUpdateRequest,
) -> CourseStructureResponse:
    course_builder = get_owned_course_builder(
        db,
        current_user,
        course_builder_id,
    )

    update_data = payload.model_dump(
        exclude_unset=True,
    )

    try:
        update_course_structure(
            db,
            course_builder,
            update_data,
        )

        mark_step_completed_and_update_progress(
            db,
            course_builder,
            CourseBuilderStep.COURSE_STRUCTURE,
        )

        db.commit()
        db.refresh(course_builder)

    except Exception:
        db.rollback()
        raise

    return build_course_structure_response(
        course_builder,
    )