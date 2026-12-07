from fastapi import (
    APIRouter,
    Depends,
)
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_teacher

from app.models.user_model import User

from app.schemas.course_builder_pricing_schema import (
    CoursePricingResponse,
    CoursePricingUpdateRequest,
)

from app.services.course_builder_pricing_service import (
    get_course_pricing_service,
    update_course_pricing_service,
)

router = APIRouter(
    prefix="/course-builder",
    tags=["Course Builder - Pricing"],
)

@router.get(
    "/{course_builder_id}/pricing",
    response_model=CoursePricingResponse,
)
def get_course_pricing(
    course_builder_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return get_course_pricing_service(
        db=db,
        current_user=current_user,
        course_builder_id=course_builder_id,
    )

@router.put(
    "/{course_builder_id}/pricing",
    response_model=CoursePricingResponse,
)
def update_course_pricing(
    course_builder_id: str,
    payload: CoursePricingUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return update_course_pricing_service(
        db=db,
        current_user=current_user,
        course_builder_id=course_builder_id,
        payload=payload,
    )