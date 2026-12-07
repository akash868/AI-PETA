from fastapi import (
    HTTPException,
    status,
)
from sqlalchemy.orm import Session

from app.core.enums import CourseBuilderStep
from app.models.user_model import User
from app.services.course_builder_step_progress_service import mark_step_completed_and_update_progress
from app.repository.course_builder_intended_learners_repository import (
    get_teacher_profile_by_user_id,
    get_course_builder_by_id_and_teacher_id,
)

from app.schemas.course_builder_accessibility_schema import (
    CourseAccessibilityUpdateRequest,
    CourseAccessibilityResponse,
)


def get_owned_course_builder(
    db: Session,
    current_user: User,
    course_builder_id: str,
):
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
            detail="Course builder not found.",
        )

    return course_builder

def build_course_accessibility_response(
    course_builder,
) -> CourseAccessibilityResponse:
    return CourseAccessibilityResponse(
        course_builder_id=course_builder.id,
        audio_description=course_builder.audio_description,
        keyboard_navigation=course_builder.keyboard_navigation,
        high_contrast=course_builder.high_contrast,
        image_alt_text_guidelines=course_builder.image_alt_text_guidelines,
        current_step=course_builder.current_step,
        progress_percentage=course_builder.progress_percentage or 0,
    )
    

def update_course_accessibility_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
    payload: CourseAccessibilityUpdateRequest,
) -> CourseAccessibilityResponse:

    course_builder = get_owned_course_builder(
        db,
        current_user,
        course_builder_id,
    )

    try:
        course_builder.audio_description = (
            payload.audio_description
        )

        course_builder.keyboard_navigation = (
            payload.keyboard_navigation
        )

        course_builder.high_contrast = (
            payload.high_contrast
        )

        course_builder.image_alt_text_guidelines = (
            payload.image_alt_text_guidelines
        )
        mark_step_completed_and_update_progress(
            db,
            course_builder,
            CourseBuilderStep.ACCESSIBILITY,
        )

        db.add(course_builder)

        db.commit()

        db.refresh(
            course_builder,
        )

    except Exception:
        db.rollback()
        raise

    return build_course_accessibility_response(
        course_builder,
    )

def get_course_accessibility_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> CourseAccessibilityResponse:

    course_builder = get_owned_course_builder(
        db,
        current_user,
        course_builder_id,
    )

    return build_course_accessibility_response(
        course_builder,
    )