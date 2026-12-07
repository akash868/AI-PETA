from fastapi import (
    APIRouter,
    Depends,
)
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_teacher

from app.models.user_model import User

from app.schemas.course_builder_messages_schema import (
    CourseMessagesResponse,
    CourseMessagesUpdateRequest,
)

from app.services.course_builder_messages_service import (
    get_course_messages_service,
    update_course_messages_service,
)

router = APIRouter(
    prefix="/course-builder",
    tags=["Course Builder - Messages"],
)

@router.get(
    "/{course_builder_id}/messages",
    response_model=CourseMessagesResponse,
)
def get_course_messages(
    course_builder_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return get_course_messages_service(
        db=db,
        current_user=current_user,
        course_builder_id=course_builder_id,
    )

@router.put(
    "/{course_builder_id}/messages",
    response_model=CourseMessagesResponse,
)
def update_course_messages(
    course_builder_id: str,
    payload: CourseMessagesUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return update_course_messages_service(
        db=db,
        current_user=current_user,
        course_builder_id=course_builder_id,
        payload=payload,
    )