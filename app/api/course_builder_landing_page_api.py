from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status
)
from typing import Annotated
from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.enums import CourseLevel

from app.models.user_model import User

from app.schemas.course_builder_landing_page_schema import (
    CourseLandingPageResponse,
    CourseLandingPageUpdateRequest,
)
from app.core.dependencies import get_current_active_teacher
from app.services.course_builder_landing_page_service import (
    get_course_landing_page_service,
    update_course_landing_page_service,
)

router = APIRouter(
    prefix="/course-builder",
    tags=["Course Builder - Landing Page"],
)

@router.put(
    "/{course_builder_id}/landing-page",
    response_model=CourseLandingPageResponse,
)
def update_course_landing_page(
    course_builder_id: str,

    course_title: str = Form(...),

    course_subtitle: str = Form(...),

    course_description: str = Form(...),

    language: str = Form(...),

    level: CourseLevel = Form(...),

    category_id: str = Form(...),

    thumbnail: Annotated[UploadFile | None, File()] = None,

    db: Session = Depends(get_db),

    current_user: User = Depends(get_current_active_teacher),
):
    try:
        payload = CourseLandingPageUpdateRequest(
            course_title=course_title,
            course_subtitle=course_subtitle,
            course_description=course_description,
            language=language,
            level=level,
            category_id=category_id,
        )
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=jsonable_encoder(e.errors()),
        )

    return update_course_landing_page_service(
        db=db,
        current_user=current_user,
        course_builder_id=course_builder_id,
        payload=payload,
        thumbnail=thumbnail,
    )

@router.get(
    "/{course_builder_id}/landing-page",
    response_model=CourseLandingPageResponse,
)
def get_course_landing_page(
    course_builder_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_teacher),
):
    return get_course_landing_page_service(
        db=db,
        current_user=current_user,
        course_builder_id=course_builder_id,
    )