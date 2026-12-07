"""
Student-facing Assessment evaluation and result endpoints.

Every route is student-only and resolves the submission through the caller's
own profile, so one student can never read another's work. Grading itself is
internal: there is no endpoint a student can call to influence their score.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_student
from app.models.assessment_model import EvaluationMethod
from app.models.user_model import User
from app.schemas.assessment_result_schema import (
    AnswerReviewResponse,
    AssessmentResultResponse,
    EvaluationStatusResponse,
)
from app.services.assessment_evaluation_service import evaluate_submission
from app.services.assessment_result_service import (
    ensure_evaluation_started,
    get_answer_review,
    get_assessment_result,
    get_evaluation_status,
    get_owned_submission,
)

router = APIRouter(prefix="/student/assessments", tags=["Assessment Evaluation"])


@router.post(
    "/submissions/{submission_id}/evaluate",
    response_model=EvaluationStatusResponse,
)
def start_evaluation(
    submission_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> EvaluationStatusResponse:
    """
    Runs system evaluation for a submitted assessment.

    Safe to call more than once: an already-graded submission returns its
    existing status rather than being regraded, so a retry or a double-click
    cannot change a score.
    """
    submission = get_owned_submission(db, current_user, submission_id)

    if submission.assessment.evaluation_method != EvaluationMethod.SYSTEM:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This assessment is evaluated by the teacher.",
        )

    if submission.result is None and ensure_evaluation_started(submission):
        evaluate_submission(db, submission)

    return get_evaluation_status(db, current_user, submission_id)


@router.get(
    "/submissions/{submission_id}/evaluation",
    response_model=EvaluationStatusResponse,
)
def read_evaluation_status(
    submission_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> EvaluationStatusResponse:
    """Polled by the processing screen; also what a returning student reads."""
    return get_evaluation_status(db, current_user, submission_id)


@router.get(
    "/submissions/{submission_id}/result",
    response_model=AssessmentResultResponse,
)
def read_result(
    submission_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> AssessmentResultResponse:
    """409 while evaluation is still running — never a partial score."""
    return get_assessment_result(db, current_user, submission_id)


@router.get(
    "/submissions/{submission_id}/result/review",
    response_model=AnswerReviewResponse,
)
def read_answer_review(
    submission_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
) -> AnswerReviewResponse:
    """Correct answers are only returned once a result exists."""
    return get_answer_review(db, current_user, submission_id)
