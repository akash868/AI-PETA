from fastapi import (
    HTTPException,
    status,
)
from sqlalchemy.orm import Session

from app.core.enums import (
    CourseBuilderStep,
    PricingType,
)
from app.models.user_model import User
from app.services.course_builder_step_progress_service import mark_step_completed_and_update_progress
from app.repository.course_builder_intended_learners_repository import (
    get_teacher_profile_by_user_id,
    get_course_builder_by_id_and_teacher_id,
)

from app.schemas.course_builder_pricing_schema import (
    CoursePricingUpdateRequest,
    CoursePricingResponse,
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

def build_course_pricing_response(
    course_builder,
) -> CoursePricingResponse:
    return CoursePricingResponse(
        course_builder_id=course_builder.id,
        pricing_type=course_builder.pricing_type,
        custom_price=course_builder.custom_price,
        free_preview=course_builder.free_preview,
        current_step=course_builder.current_step,
        progress_percentage=course_builder.progress_percentage or 0,
    )

def get_course_pricing_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> CoursePricingResponse:

    course_builder = get_owned_course_builder(
        db,
        current_user,
        course_builder_id,
    )

    return build_course_pricing_response(
        course_builder,
    )
    
def update_course_pricing_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
    payload: CoursePricingUpdateRequest,
) -> CoursePricingResponse:

    course_builder = get_owned_course_builder(
        db,
        current_user,
        course_builder_id,
    )

    try:
        course_builder.pricing_type = payload.pricing_type

        if payload.pricing_type == PricingType.CUSTOM:
            course_builder.custom_price = payload.custom_price
        else:
            course_builder.custom_price = None

        course_builder.free_preview = payload.free_preview

        mark_step_completed_and_update_progress(
            db,
            course_builder,
            CourseBuilderStep.PRICING,
        )

        db.add(course_builder)

        db.commit()
        db.refresh(course_builder)

    except Exception:
        db.rollback()
        raise

    return build_course_pricing_response(
        course_builder,
    )