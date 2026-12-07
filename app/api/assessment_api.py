from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from sqlalchemy.orm import Session

from app.core.database import get_db

from app.schemas.assessment_schema import (
    AssessmentCreateRequest,
    AssessmentCreateResponse,
    AssessmentListResponse,
    AssessmentUpdateRequest,
)

from app.services.assessment_service import (
    create_assessment,
    get_assessments,
    get_assessment_by_id,
    update_assessment,
    delete_assessment,
)

from app.core.dependencies import get_current_user, required_role


router = APIRouter(
    prefix="/assessments",
    tags=["Assessments"],
)



@router.post(
    "/create",
    response_model=AssessmentCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Assessment",
    description="Create a new assessment for a course and subject.",
)
def create_assessment_api(
    payload: AssessmentCreateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["teacher", "admin"])),
):
    try:
        Assessment = create_assessment(
            db=db,
            payload=payload,
            current_user=current_user,
        )

        return Assessment

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

@router.get(
    "",
    response_model=AssessmentListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Assessments",
)
def get_assessments_api(
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["teacher", "admin"])),
):
    return get_assessments(
        db=db,
        current_user=current_user,
    )

@router.get(
    "/{assessment_id}",
    response_model=AssessmentCreateResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Assessment by ID",
)
def get_assessment_api(
    assessment_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["teacher", "admin"])),
):
    try:
        return get_assessment_by_id(
            db=db,
            assessment_id=assessment_id,
            current_user=current_user,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )

@router.put(
    "/{assessment_id}",
    response_model=AssessmentCreateResponse,
    status_code=status.HTTP_200_OK,
    summary="Update Assessment",
)
def update_assessment_api(
    assessment_id: str,
    payload: AssessmentUpdateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    try:
        return update_assessment(
            db=db,
            assessment_id=assessment_id,
            payload=payload,
            current_user=current_user,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

@router.delete(
    "/{assessment_id}",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Delete Assessment",
)
def delete_assessment_api(
    assessment_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    try:
        delete_assessment(
            db=db,
            assessment_id=assessment_id,
            current_user=current_user,
        )

        return {"message": "Assessment deleted successfully."}

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )