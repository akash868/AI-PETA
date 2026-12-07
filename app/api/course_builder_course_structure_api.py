from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

# Change this import only if your dependency file is elsewhere.
from app.core.dependencies import get_current_active_teacher

from app.core.database import get_db
from app.models.user_model import User
from app.schemas.course_builder_course_structure_schema import (
    CourseStructureResponse,
    CourseStructureUpdateRequest,
)
from app.services.course_builder_course_structure_service import (
    get_course_structure_service,
    update_course_structure_service,
)


router = APIRouter(
    prefix="/course-builders",
    tags=["Course Builder - Course Structure"],
)


@router.get(
    "/{course_builder_id}/course-structure",
    response_model=CourseStructureResponse,
)
def get_course_structure(
    course_builder_id: str,
    db: Session = Depends(get_db),
    current_teacher: User = Depends(
        get_current_active_teacher
    ),
):
    return get_course_structure_service(
        db,
        current_teacher,
        course_builder_id,
    )


@router.patch(
    "/{course_builder_id}/course-structure",
    response_model=CourseStructureResponse,
)
def update_course_structure(
    course_builder_id: str,
    payload: CourseStructureUpdateRequest,
    db: Session = Depends(get_db),
    current_teacher: User = Depends(
        get_current_active_teacher
    ),
):
    return update_course_structure_service(
        db,
        current_teacher,
        course_builder_id,
        payload,
    )