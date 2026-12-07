from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)

from sqlalchemy.orm import Session

from app.core.database import get_db

from app.core.dependencies import (
    get_current_active_teacher,
)

from app.models.user_model import User

from app.schemas.ai_evaluate_assignment_schema import (
    AssignmentSubmissionDetails,
    AssignmentSubmissionSummary,
    AssignmentSubmissionsResponse,
    AssignmentsDetails,
    SendFeedbackResponse,
    DetailedFeedbackResponse,
    TeacherReviewResponse,
    TeacherReviewUpdateRequest,
    TeacherReviewUpdateResponse,
    AssignmentEvaluationRunResponse,
    EvaluationFeedbackUpdateRequest,
)

from app.services.ai_evaluate_assignment_service import (
    get_assignment_submissions_overview,
    get_submission_details,
    send_feedback_to_student_service,
    get_detailed_feedback_service,
    get_teacher_review_service,
    update_teacher_review_service,
    send_pending_submission_reminders,
    evaluate_assignment_submission_service,
    update_evaluation_feedback_service,
)


router = APIRouter(
    prefix="/teacher",
    tags=["Teacher Assignments"],
)


@router.get(
    "/assignments/{assignment_id}/submissions",
    response_model=AssignmentSubmissionsResponse,
)
def get_assignment_submissions(
    assignment_id: str,
    search: str | None = Query(
        default=None,
        description="Search by student name, class name, or status",
    ),
    status: str | None = Query(
        default=None,
        description=(
            "Filter by NOT_SUBMITTED, GRADED, "
            "GRADING_PENDING, or GRADING_FAILED"
        ),
    ),
    page: int = Query(
        default=1,
        ge=1,
    ),
    page_size: int = Query(
        default=10,
        ge=1,
        le=100,
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return get_assignment_submissions_overview(
        db=db,
        assignment_id=assignment_id,
        current_user=current_user,
        search=search,
        status=status,
        page=page,
        page_size=page_size,
    )

@router.get(
    "/assignment-submissions/{submission_id}",
    response_model=AssignmentSubmissionDetails,
)
def get_submission_details_api(
    submission_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    print("========== ROUTER CALLED ==========")
    print("submission_id:", submission_id)

    return get_submission_details(
        db=db,
        submission_id=submission_id,
        current_user=current_user,
    )


@router.post(
    "/assignment-submissions/{submission_id}/evaluate",
    response_model=AssignmentEvaluationRunResponse,
)
def evaluate_assignment_submission(
    submission_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return evaluate_assignment_submission_service(
        db=db,
        submission_id=submission_id,
        current_user=current_user,
    )


@router.post(
    "/{evaluation_id}/send-feedback",
    response_model=SendFeedbackResponse,
)
def send_feedback_to_student(
    evaluation_id: str,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_active_teacher
    ),
):

    return send_feedback_to_student_service(
        db=db,
        evaluation_id=evaluation_id,
        current_user=current_user,
    )

@router.get(
    "/{evaluation_id}/details",
    response_model=DetailedFeedbackResponse,
)
def get_detailed_feedback(
    evaluation_id: str,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_active_teacher
    ),
):

    return get_detailed_feedback_service(
        db=db,
        evaluation_id=evaluation_id,
    )


@router.put(
    "/{evaluation_id}/feedback",
    response_model=DetailedFeedbackResponse,
)
def update_evaluation_feedback(
    evaluation_id: str,

    request: EvaluationFeedbackUpdateRequest,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_active_teacher
    ),
):

    return update_evaluation_feedback_service(
        db=db,
        evaluation_id=evaluation_id,
        current_user=current_user,
        summary=request.summary,
        strengths=request.strengths,
        areas_to_improve=request.areas_to_improve,
        improvement_suggestions=request.improvement_suggestions,
    )


@router.get(
    "/{evaluation_id}/review",
    response_model=TeacherReviewResponse,
)
def get_teacher_review(
    evaluation_id: str,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_active_teacher
    ),
):

    return get_teacher_review_service(
        db=db,
        evaluation_id=evaluation_id,
        current_user=current_user,
    )


@router.patch(
    "/{evaluation_id}/review",
    response_model=TeacherReviewUpdateResponse,
)
def update_teacher_review(
    evaluation_id: str,

    request: TeacherReviewUpdateRequest,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        get_current_active_teacher
    ),
):

    return update_teacher_review_service(
        db=db,
        evaluation_id=evaluation_id,
        current_user=current_user,
        teacher_marks=request.teacher_marks,
        teacher_comments=request.teacher_comments,
        action=request.action,
    )


@router.post(
    "/assignments/{assignment_id}/send-pending-reminders"
)
def send_pending_submission_reminders_api(
    assignment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return send_pending_submission_reminders(
        db=db,
        assignment_id=assignment_id,
        current_user=current_user,
    )


@router.post(
    "/assignments/{assignment_id}/students/{student_profile_id}/remind"
)
def send_student_submission_reminder_api(
    assignment_id: str,
    student_profile_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return send_pending_submission_reminders(
        db=db,
        assignment_id=assignment_id,
        current_user=current_user,
        student_profile_id=student_profile_id,
    )
