from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import required_role
from app.models.user_model import User
from app.schemas.assessment_question_schema import (
    AssessmentReviewResponse,
    AssessmentStatusResponse,
    AssessmentTotalsResponse,
    AssessmentQuestionCreateRequest,
    AssessmentQuestionCreateResponse,
    AssessmentQuestionListResponse,
    AssessmentQuestionResponse,
    AssessmentQuestionUpdateRequest,
)
from app.services.assessment_question_service import (
    add_question_service,
    delete_question_service,
    get_question_service,
    list_questions_service,
    publish_assessment_service,
    review_assessment_service,
    save_assessment_draft_service,
    update_question_service,
)

router = APIRouter(
    prefix="/teacher",
    tags=["Teacher - Assessment Questions"],
)

teacher_or_admin = required_role(["teacher", "admin"])


@router.post(
    "/assessments/{assessment_id}/questions",
    response_model=AssessmentQuestionCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_question(
    assessment_id: str,
    payload: AssessmentQuestionCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(teacher_or_admin),
):
    return add_question_service(db, current_user, assessment_id, payload)


@router.get(
    "/assessments/{assessment_id}/questions",
    response_model=AssessmentQuestionListResponse,
)
def list_questions(
    assessment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(teacher_or_admin),
):
    return list_questions_service(db, current_user, assessment_id)



@router.get(
    "/questions/{question_id}",
    response_model=AssessmentQuestionResponse,
)
def get_question(
    question_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(teacher_or_admin),
):
    return get_question_service(db, current_user, question_id)



@router.put(
    "/questions/{question_id}",
    response_model=AssessmentQuestionCreateResponse,
)
def update_question(
    question_id: str,
    payload: AssessmentQuestionUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(teacher_or_admin),
):
    return update_question_service(db, current_user, question_id, payload)


@router.delete(
    "/questions/{question_id}",
    response_model=AssessmentTotalsResponse,
)
def delete_question(
    question_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(teacher_or_admin),
):
    return delete_question_service(db, current_user, question_id)


@router.get(
    "/assessments/{assessment_id}/review",
    response_model=AssessmentReviewResponse,
)
def review_assessment(
    assessment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(teacher_or_admin),
):
    return review_assessment_service(db, current_user, assessment_id)


@router.post(
    "/assessments/{assessment_id}/save-draft",
    response_model=AssessmentStatusResponse,
)
def save_assessment_draft(
    assessment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(teacher_or_admin),
):
    return save_assessment_draft_service(db, current_user, assessment_id)


@router.post(
    "/assessments/{assessment_id}/publish",
    response_model=AssessmentStatusResponse,
)
def publish_assessment(
    assessment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(teacher_or_admin),
):
    return publish_assessment_service(db, current_user, assessment_id)