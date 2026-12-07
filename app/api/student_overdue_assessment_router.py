from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_student
from app.models.user_model import User
from app.schemas.student_overdue_assessment_schema import (
    OverdueAssessmentListResponse,
    OverdueAssessmentViewResponse,
)
from app.services.student_overdue_assessment_service import (
    StudentOverdueAssessmentService,
)


router = APIRouter(
    prefix="/students/me/overdue-assessments",
    tags=["Student Overdue Assessments"],
)


student_overdue_assessment_service = (
    StudentOverdueAssessmentService()
)


@router.get(
    "/overdue",
    response_model=OverdueAssessmentListResponse,
)
def get_overdue_assessments(
    current_user: User = Depends(
        get_current_active_student
    ),
    db: Session = Depends(get_db),
):
    return student_overdue_assessment_service.get_overdue_assessments(
        db=db,
        current_user=current_user,
    )


@router.get(
    "/{assessment_id}/view",
    response_model=OverdueAssessmentViewResponse,
)
def view_overdue_assessment(
    assessment_id: str,
    current_user: User = Depends(
        get_current_active_student
    ),
    db: Session = Depends(get_db),
):
    return student_overdue_assessment_service.view_overdue_assessment(
        db=db,
        current_user=current_user,
        assessment_id=assessment_id,
    )