from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import (
    get_current_active_student,
)

from app.models.user_model import User

from app.schemas.assessment_grading_schema import (
    AssessmentResultResponse,
)

from app.services.assessment_grading_service import (
    AssessmentGradingService,
)


router = APIRouter(
    prefix="/students/me",
    tags=["Student Assessment Result"],
)


assessment_grading_service = (
    AssessmentGradingService()
)


@router.get(
    "/attempts/{attempt_id}/result",
    response_model=AssessmentResultResponse,
)
def get_attempt_result(
    attempt_id: str,
    current_user: User = Depends(
        get_current_active_student
    ),
    db: Session = Depends(
        get_db
    ),
):

    return (
        assessment_grading_service
        .get_student_result(
            db=db,
            current_user=current_user,
            submission_id=attempt_id,
        )
    )