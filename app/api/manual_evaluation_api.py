from fastapi import (
    APIRouter,
    Depends,
    status,
)
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import (
    get_current_active_teacher,
)
from app.models.user_model import User

from app.schemas.manual_evaluation_schema import (
    AssessmentSubmissionsResponse,
    FinalEvaluationRequest,
    ManualEvaluationResponse,
    QuestionEvaluationRequest,
    QuestionEvaluationResponse,
    SubmissionDetailResponse,
)

from app.services.manual_evaluation_service import (
    finalize_evaluation,
    get_submission_details_for_evaluation,
    get_submissions_for_evaluation,
    publish_result,
    run_system_evaluation_service,
    save_question_evaluation_service,
)


router = APIRouter(
    prefix="/teacher",
    tags=["Teacher - Manual Evaluation"],
)


@router.get(
    "/assessments/{assessment_id}/submissions",
    response_model=AssessmentSubmissionsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Assessment Submissions for Evaluation",
)
def get_assessment_submissions_for_evaluation(
    assessment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        get_current_active_teacher
    ),
) -> AssessmentSubmissionsResponse:

    return get_submissions_for_evaluation(
        db=db,
        assessment_id=assessment_id,
        current_user=current_user,
    )


@router.get(
    "/submissions/{submission_id}",
    response_model=SubmissionDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Submission Details for Evaluation",
)
def get_submission_details(
    submission_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        get_current_active_teacher
    ),
) -> SubmissionDetailResponse:

    return get_submission_details_for_evaluation(
        db=db,
        submission_id=submission_id,
        current_user=current_user,
    )


@router.put(
    "/submissions/{submission_id}/questions/{question_id}/evaluation",
    response_model=QuestionEvaluationResponse,
    status_code=status.HTTP_200_OK,
    summary="Save Evaluation for One Question",
)
def save_question_evaluation(
    submission_id: str,
    question_id: str,
    payload: QuestionEvaluationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        get_current_active_teacher
    ),
) -> QuestionEvaluationResponse:

    return save_question_evaluation_service(
        db=db,
        submission_id=submission_id,
        question_id=question_id,
        payload=payload,
        current_user=current_user,
    )


@router.post(
    "/submissions/{submission_id}/system-evaluate",
    response_model=ManualEvaluationResponse,
    status_code=status.HTTP_200_OK,
    summary="Run System Evaluation for One Submission",
)
def run_system_evaluation(
    submission_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        get_current_active_teacher
    ),
) -> ManualEvaluationResponse:

    return run_system_evaluation_service(
        db=db,
        submission_id=submission_id,
        current_user=current_user,
    )


@router.post(
    "/submissions/{submission_id}/evaluate",
    response_model=ManualEvaluationResponse,
    status_code=status.HTTP_200_OK,
    summary="Finalize Submission Evaluation",
)
def evaluate_submission(
    submission_id: str,
    payload: FinalEvaluationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        get_current_active_teacher
    ),
) -> ManualEvaluationResponse:

    return finalize_evaluation(
        db=db,
        submission_id=submission_id,
        payload=payload,
        current_user=current_user,
    )


@router.post(
    "/submissions/{submission_id}/publish",
    response_model=ManualEvaluationResponse,
    status_code=status.HTTP_200_OK,
    summary="Publish Evaluation Result",
)
def publish_manual_evaluation(
    submission_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        get_current_active_teacher
    ),
) -> ManualEvaluationResponse:

    return publish_result(
        db=db,
        submission_id=submission_id,
        current_user=current_user,
    )
