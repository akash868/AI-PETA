from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.user_model import User

from app.schemas.student_assignment_result_schema import (
    AssignmentResultResponse,
)

from app.services.student_assignment_result_service import (
    StudentAssignmentResultService,
)

from app.core.dependencies import get_current_user

from app.schemas.ai_evaluate_assignment_schema import (
    DetailedFeedbackResponse,
)

router = APIRouter(
    prefix="/student/assignments",
    tags=["Student Assignment Results"],
)


@router.get(
    "/{assignment_id}/result",
    response_model=AssignmentResultResponse,
)
def get_assignment_result(
    assignment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    service = StudentAssignmentResultService(
        db=db
    )

    return service.get_assignment_result(
        assignment_id=assignment_id,
        current_user=current_user,
    )


@router.get(
    "/{assignment_id}/feedback",
    response_model=DetailedFeedbackResponse,
)
def get_assignment_detailed_feedback(
    assignment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = StudentAssignmentResultService(db=db)

    return service.get_student_detailed_feedback(
        assignment_id=assignment_id,
        current_user=current_user,
    )