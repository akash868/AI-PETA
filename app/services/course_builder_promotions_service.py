from fastapi import (
    HTTPException,
    status,
)
from sqlalchemy.orm import Session
from datetime import datetime, UTC
from app.core.enums import CourseBuilderStep
from app.models.user_model import User
from app.services.course_builder_step_progress_service import mark_step_completed_and_update_progress
from app.repository.course_builder_intended_learners_repository import (
    get_teacher_profile_by_user_id,
    get_course_builder_by_id_and_teacher_id,
)

from app.schemas.course_builder_promotions_schema import (
    CoursePromotionsUpdateRequest,
    CoursePromotionsResponse,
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

def build_course_promotions_response(
    course_builder,
) -> CoursePromotionsResponse:
    return CoursePromotionsResponse(
        course_builder_id=course_builder.id,
        coupon_code=course_builder.coupon_code,
        discount_percentage=course_builder.discount_percentage,
        expiry_date=course_builder.expiry_date,
        affiliate_link=course_builder.affiliate_link,
        current_step=course_builder.current_step,
        progress_percentage=course_builder.progress_percentage or 0,
    )
    
def get_course_promotions_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> CoursePromotionsResponse:

    course_builder = get_owned_course_builder(
        db,
        current_user,
        course_builder_id,
    )

    return build_course_promotions_response(
        course_builder,
    )

def update_course_promotions_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
    payload: CoursePromotionsUpdateRequest,
) -> CoursePromotionsResponse:

    course_builder = get_owned_course_builder(
        db,
        current_user,
        course_builder_id,
    )
    expiry_date = payload.expiry_date

    if expiry_date is not None and expiry_date.tzinfo is None:
        expiry_date = expiry_date.replace(tzinfo=UTC)

    if (
        payload.discount_percentage is not None
        and expiry_date is None
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Expiry date is required when a discount is provided.",
        )

    if (
        expiry_date is not None
        and expiry_date <= datetime.now(UTC)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Expiry date must be in the future.",
        )

    try:
        course_builder.coupon_code = (
            payload.coupon_code
        )

        course_builder.discount_percentage = (
            payload.discount_percentage
        )
        
        course_builder.expiry_date = (
            expiry_date
        )
        
        course_builder.affiliate_link = (
            payload.affiliate_link
        )

        mark_step_completed_and_update_progress(
            db,
            course_builder,
            CourseBuilderStep.PROMOTIONS,
        )

        db.add(course_builder)

        db.commit()

        db.refresh(
            course_builder,
        )

    except Exception:
        db.rollback()
        raise

    return build_course_promotions_response(
        course_builder,
    )