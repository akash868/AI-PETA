from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from starlette import status

from app.core.database import get_db
from app.core.dependencies import (
    get_current_active_student,
)
from app.models.user_model import User
from app.schemas.student_assessment_completed_schema import (
    CompletedAssessmentsResponse,
    AssessmentDashboardResponse,
    CompletedAssessmentDetailResponse,
    CompletedExamAssessmentDetailResponse,
    FailedAssessmentDetailResponse,
)
from app.services.student_assessment_completed_service import (
    StudentAssessmentService,

)

router = APIRouter(prefix="/student",tags=["Student Assessments"])

service = StudentAssessmentService()
@router.get("/dashboard-counts",status_code=status.HTTP_200_OK,response_model=AssessmentDashboardResponse,name="Dashboard Counts")
def get_assessment_dashboard_counts(current_user: User = Depends(get_current_active_student),db: Session = Depends(get_db)):
    return service.get_assessment_dashboard_counts(current_user,db)

@router.get("/completed",status_code=status.HTTP_200_OK,response_model=CompletedAssessmentsResponse,name="Get My Completed Assessments")
def get_completed_assessments(current_user: User = Depends(get_current_active_student),db: Session = Depends(get_db),):
    return service.get_completed_assessments(current_user,db)

@router.get("/assessments/{assessment_id}/attempts/{attempt_id}",response_model=CompletedAssessmentDetailResponse | CompletedExamAssessmentDetailResponse | FailedAssessmentDetailResponse)
def get_completed_assessment_details(assessment_id: str,attempt_id: str,current_user: User = Depends(get_current_active_student),db: Session = Depends(get_db)):
    return service.get_completed_assessment_details(assessment_id,attempt_id,current_user,db,)

@router.get(
    "/assessments/{assessment_id}/attempts/{attempt_id}/download",
    status_code=status.HTTP_200_OK,
)
def download_completed_assessment(
    assessment_id: str,
    attempt_id: str,
    current_user: User = Depends(get_current_active_student),
    db: Session = Depends(get_db),
):
    return service.download_completed_assessment(
        assessment_id,
        attempt_id,
        current_user,
        db,
    )
