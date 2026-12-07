from fastapi import (
    APIRouter,
    Depends,
)
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_teacher

from app.models.user_model import User

from app.schemas.course_builder_promotions_schema import (
    CoursePromotionsResponse,
    CoursePromotionsUpdateRequest,
)

from app.services.course_builder_promotions_service import (
    get_course_promotions_service,
    update_course_promotions_service,
)

router = APIRouter(
    prefix="/course-builder",
    tags=["Course Builder - Promotions"],
)

@router.get(
    "/{course_builder_id}/promotions",
    response_model=CoursePromotionsResponse,
)
def get_course_promotions(
    course_builder_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return get_course_promotions_service(
        db=db,
        current_user=current_user,
        course_builder_id=course_builder_id,
    )

@router.put(
    "/{course_builder_id}/promotions",
    response_model=CoursePromotionsResponse,
)
def update_course_promotions(
    course_builder_id: str,
    payload: CoursePromotionsUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return update_course_promotions_service(
        db=db,
        current_user=current_user,
        course_builder_id=course_builder_id,
        payload=payload,
    )