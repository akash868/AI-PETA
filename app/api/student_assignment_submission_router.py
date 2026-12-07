from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    UploadFile,
)
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import (
    get_current_active_student,
)
from app.models.user_model import User
from app.schemas.student_assignment_submission_schema import (
    AssignmentStartResponse,
    AssignmentSubmissionDetailsResponse,
    AssignmentSubmissionResponse,
    SubmittedFileResponse,
)
from app.services.student_assignment_submission_service import (
    StudentAssignmentSubmissionService,
)

from app.core.dependencies import get_current_user


router = APIRouter(
    prefix="/student/assignments",
    tags=["Student Assignment Submission"],
)


# ============================================================
# API 3
# Start Assignment
# ============================================================

@router.post(
    "/{assignment_id}/start",
    response_model=AssignmentStartResponse,
)
def start_assignment(
    assignment_id: str,
    current_user: User = Depends(
        get_current_active_student
    ),
    db: Session = Depends(get_db),
):
    service = StudentAssignmentSubmissionService(db)

    return service.start_assignment(
        assignment_id=assignment_id,
        current_user=current_user,
    )


# ============================================================
# API 4
# Final Assignment Submission
# ============================================================

@router.post(
    "/{assignment_id}/submissions",
    response_model=AssignmentSubmissionResponse,
)
async def submit_assignment(
    assignment_id: str,
    files: list[UploadFile] = File(...),
    comment: str | None = Form(None),
    current_user: User = Depends(get_current_active_student),
    db: Session = Depends(get_db),
):
    service = StudentAssignmentSubmissionService(db)

    return await service.submit_assignment(
        assignment_id=assignment_id,
        current_user=current_user,
        files=files,
        comment=comment,
    )


# ============================================================
# API 5
# View My Submission
# ============================================================

@router.get(
    "/{assignment_id}/submission",
    response_model=AssignmentSubmissionDetailsResponse,
)
def get_submission(
    assignment_id: str,
    current_user: User = Depends(
        get_current_active_student
    ),
    db: Session = Depends(get_db),
):
    service = StudentAssignmentSubmissionService(db)

    return service.get_submission(
        assignment_id=assignment_id,
        current_user=current_user,
    )