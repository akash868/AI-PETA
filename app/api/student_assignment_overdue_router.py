from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_student
from app.models.user_model import User
from app.schemas.student_assignment_overdue_schema import (
    OverdueAssignmentResponse,
    OverdueAssignmentDetailResponse,
    OverdueAssignmentsResponse,
)
from app.services.student_assignment_overdue_service import StudentAssignmentService


router = APIRouter(
    prefix="/student/assignments",
    tags=["Student Assignments"],
)


student_assignment_service = StudentAssignmentService()


@router.get(
    "/overdue",
    response_model=OverdueAssignmentsResponse,
)
def get_overdue_assignments(
    current_user: User = Depends(get_current_active_student),
    db: Session = Depends(get_db),
):
    return student_assignment_service.get_overdue_assignments(
        db=db,
        current_user=current_user,
    )


@router.get(
    "/overdue/{assignment_id}",
    response_model=OverdueAssignmentDetailResponse,
)
def get_overdue_assignment(
    assignment_id: str,
    current_user: User = Depends(get_current_active_student),
    db: Session = Depends(get_db),
):
    return student_assignment_service.get_overdue_assignment(
        db=db,
        current_user=current_user,
        assignment_id=assignment_id,
    )
