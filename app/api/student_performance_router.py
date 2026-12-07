from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_teacher

from app.models.user_model import User

from app.schemas.student_performance_schema import (
    StudentPerformanceResponse,
)

from app.services.student_performance_service import (
    StudentPerformanceService,
)

router = APIRouter(
    prefix="/teacher/groups",
    tags=["Teacher - Student Performance"],
)

@router.get(
    "/{group_id}/students/{student_id}/performance",
    response_model=StudentPerformanceResponse,
)
def get_student_performance(
    group_id: str,
    student_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return StudentPerformanceService.get_student_performance(
        db=db,
        teacher_user=current_user,
        group_id=group_id,
        student_id=student_id,
    )