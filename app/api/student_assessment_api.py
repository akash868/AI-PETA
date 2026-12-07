from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_student
from app.models.user_model import User
from app.schemas.student_assessment_schema import (
    AssessmentDetailResponse,
    AssessmentListItemResponse,
    AttemptDetailsResponse,
    AttemptReviewResponse,
    QuestionListResponse,
    SaveAnswerRequest,
    SaveAnswerResponse,
    StartAttemptResponse,
    SubmitAssessmentResponse,
)
from app.services.student_assessment_service import StudentAssessmentService

router = APIRouter(
    prefix="/api/student",
    tags=["Student Assessment"],
)

service = StudentAssessmentService()


@router.get(
    "/assessments",
    response_model=list[AssessmentListItemResponse],
    status_code=status.HTTP_200_OK,
    summary="List available assessments for the student",
)
def list_available_assessments(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> list[AssessmentListItemResponse]:
    return service.get_available_assessments(db, current_user)


@router.get(
    "/assessments/{assessment_id}",
    response_model=AssessmentDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="View assessment details and instructions",
)
def get_assessment_details(
    assessment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> AssessmentDetailResponse:
    return service.get_assessment_details(db, assessment_id, current_user)


@router.post(
    "/assessments/{assessment_id}/attempts",
    response_model=StartAttemptResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start an assessment attempt",
)
def start_assessment_attempt(
    assessment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> StartAttemptResponse:
    return service.start_assessment_attempt(db, assessment_id, current_user)


@router.get(
    "/attempts/{attempt_id}",
    response_model=AttemptDetailsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get attempt status, timer and progress",
)
def get_attempt_details(
    attempt_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> AttemptDetailsResponse:
    return service.get_attempt_details(db, attempt_id, current_user)


@router.get(
    "/attempts/{attempt_id}/questions",
    response_model=QuestionListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get questions, options and saved answers for an attempt",
)
def get_attempt_questions(
    attempt_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> QuestionListResponse:
    return service.get_attempt_questions(db, attempt_id, current_user)


@router.put(
    "/attempts/{attempt_id}/answers/{question_id}",
    response_model=SaveAnswerResponse,
    status_code=status.HTTP_200_OK,
    summary="Save or auto-save an answer for a question",
)
def save_attempt_answer(
    attempt_id: str,
    question_id: str,
    answer_data: SaveAnswerRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> SaveAnswerResponse:
    return service.save_attempt_answer(
        db, attempt_id, question_id, answer_data, current_user
    )


@router.get(
    "/attempts/{attempt_id}/review",
    response_model=AttemptReviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Get answered and unanswered questions review summary",
)
def get_attempt_review(
    attempt_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> AttemptReviewResponse:
    return service.get_attempt_review(db, attempt_id, current_user)


@router.post(
    "/attempts/{attempt_id}/submit",
    response_model=SubmitAssessmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit and freeze assessment attempt",
)
def submit_assessment(
    attempt_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> SubmitAssessmentResponse:
    return service.submit_assessment_attempt(db, attempt_id, current_user)
