
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_teacher
from app.models.user_model import User

from app.schemas.teacher_classes_schema import (
    TeacherClassItemResponse,
)

from app.services.teacher_classes_service import (
    get_teacher_classes_service,
)


router = APIRouter(
    prefix="/teacher-classes",
    tags=["Teacher Classes"],
)


@router.get(
    "/get-classes",
    response_model=list[TeacherClassItemResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Teacher Classes",
)
def get_teacher_classes(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return get_teacher_classes_service(
        db=db,
        current_user=current_user,
    )
