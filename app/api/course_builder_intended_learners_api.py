from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

# Change this import only if your auth dependency file has another path.
from app.core.dependencies import get_current_active_teacher

from app.core.database import get_db
from app.models.user_model import User
from app.schemas.course_builder_intended_learners_schema import (
    IntendedLearnersResponse,
    IntendedLearnersUpdateRequest,
    CourseBuilderDraftResponse,
)
from app.services.course_builder_intended_learners_service import (
    get_intended_learners_service,
    update_intended_learners_service,
    create_course_builder_draft_service,
    get_or_create_builder_from_course_service,
)


router = APIRouter(
    prefix="/course-builders",
    tags=["Course Builder - Intended Learners"],
)

@router.post(
    "",
    response_model=CourseBuilderDraftResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_course_builder_draft(
    db: Session = Depends(get_db),
    current_teacher: User = Depends(
        get_current_active_teacher
    ),
):
    return create_course_builder_draft_service(
        db,
        current_teacher,
    )


@router.post(
    "/from-course/{course_id}",
    response_model=CourseBuilderDraftResponse,
    status_code=status.HTTP_200_OK,
)
def get_or_create_builder_from_course(
    course_id: str,
    db: Session = Depends(get_db),
    current_teacher: User = Depends(
        get_current_active_teacher
    ),
):
    return get_or_create_builder_from_course_service(
        db,
        current_teacher,
        course_id,
    )

@router.get(
    "/{course_builder_id}/intended-learners",
    response_model=IntendedLearnersResponse,
)
def get_intended_learners(
    course_builder_id: str,
    db: Session = Depends(get_db),
    current_teacher: User = Depends(
        get_current_active_teacher
    ),
):
    return get_intended_learners_service(
        db,
        current_teacher,
        course_builder_id,
    )


@router.patch(
    "/{course_builder_id}/intended-learners",
    response_model=IntendedLearnersResponse,
)
def update_intended_learners(
    course_builder_id: str,
    payload: IntendedLearnersUpdateRequest,
    db: Session = Depends(get_db),
    current_teacher: User = Depends(
        get_current_active_teacher
    ),
):
    return update_intended_learners_service(
        db,
        current_teacher,
        course_builder_id,
        payload,
    )
