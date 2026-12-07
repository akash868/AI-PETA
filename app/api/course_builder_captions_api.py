from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    UploadFile,
)
from sqlalchemy.orm import Session

# Change this import only if your dependency file is elsewhere.
from app.core.dependencies import get_current_active_teacher

from app.core.database import get_db
from app.models.user_model import User
from app.schemas.course_builder_captions_schema import (
    CaptionLanguage,
    CourseBuilderCaptionsResponse,
)
from app.services.course_builder_captions_service import (
    get_course_builder_captions_service,
    upload_course_builder_captions_service,
)


router = APIRouter(
    prefix="/course-builders",
    tags=["Course Builder - Captions"],
)


@router.get(
    "/{course_builder_id}/captions",
    response_model=CourseBuilderCaptionsResponse,
)
def get_course_builder_captions(
    course_builder_id: str,
    db: Session = Depends(get_db),
    current_teacher: User = Depends(
        get_current_active_teacher
    ),
):
    return get_course_builder_captions_service(
        db,
        current_teacher,
        course_builder_id,
    )


@router.patch(
    "/{course_builder_id}/captions",
    response_model=CourseBuilderCaptionsResponse,
)
def upload_course_builder_captions(
    course_builder_id: str,
    file: UploadFile | None = File(None),
    caption_language: CaptionLanguage = Form(...),
    db: Session = Depends(get_db),
    current_teacher: User = Depends(
        get_current_active_teacher
    ),
):
    return upload_course_builder_captions_service(
        db,
        current_teacher,
        course_builder_id,
        file,
        caption_language,
    )