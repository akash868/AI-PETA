from fastapi import APIRouter, Depends

from sqlalchemy.orm import Session

from starlette import status

from app.core.database import get_db

from app.core.dependencies import (
    get_current_active_student,
)

from app.models.user_model import User

from app.schemas.student_assignment_schema import (
    StudentAssignmentsResponse,
    StudentAssignmentDetailResponse
)

from app.services.student_assignment_service import (
    StudentAssignmentService,
    
)

router = APIRouter(
    prefix="/student",
    tags=["Student Assignments"],
)

service = StudentAssignmentService()


@router.get(
    "/assignments",
    status_code=status.HTTP_200_OK,
    response_model=StudentAssignmentsResponse,
    name="Get My Assignments",
)
def get_student_assignments(
    current_user: User = Depends(get_current_active_student),
    db: Session = Depends(get_db),
):
    return service.get_student_assignments(
        current_user,
        db,
    )

@router.get(
    "/assignments/{assignment_id}",
    status_code=status.HTTP_200_OK,
    response_model=StudentAssignmentDetailResponse,
    name="Get Assignment Details",
)
def get_assignment_detail(
    assignment_id: str,
    current_user: User = Depends(get_current_active_student),
    db: Session = Depends(get_db),
):
    return service.get_student_assignment_detail(
        current_user,
        assignment_id,
        db,
    )