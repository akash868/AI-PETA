
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_teacher
from app.models.user_model import User

from app.schemas.student_analytics_schema import (
    StudentAnalyticsResponse,
)

from app.services.student_analytics_service import (
    get_student_analytics_service,
)


router = APIRouter(
    prefix="/student-analytics",
    tags=["Teacher Student Analytics"],
)


@router.get(
    "/get-student-analytics",
    response_model=StudentAnalyticsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Teacher Student Analytics",
)
def get_student_analytics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return get_student_analytics_service(
        db=db,
        current_user=current_user,
    )
