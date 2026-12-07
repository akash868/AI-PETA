from fastapi import (
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.core.enums import CourseBuilderStep
from app.models.user_model import User
from app.services.course_builder_step_progress_service import mark_step_completed_and_update_progress
from app.schemas.course_builder_landing_page_schema import (
    CourseLandingPageUpdateRequest,
    CourseLandingPageResponse,
)
from app.repository.course_repository import get_category_by_id
from app.repository.course_builder_intended_learners_repository import (
    get_teacher_profile_by_user_id,
    get_course_builder_by_id_and_teacher_id,
)

from app.utils.course_image_upload import (
    save_course_thumbnail,
    delete_course_thumbnail,
)
from app.services.content_url_service import resolve_secure_content_url

def get_teacher_profile_id(
    db: Session,
    current_user: User,
) -> str:
    teacher_profile = get_teacher_profile_by_user_id(
        db,
        current_user.id,
    )

    if teacher_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found.",
        )

    return teacher_profile.id

def get_owned_course_builder(
    db: Session,
    current_user: User,
    course_builder_id: str,
):
    teacher_profile_id = get_teacher_profile_id(
        db,
        current_user,
    )

    course_builder = (
        get_course_builder_by_id_and_teacher_id(
            db,
            course_builder_id,
            teacher_profile_id,
        )
    )

    if course_builder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course builder not found.",
        )

    return course_builder

def build_course_landing_page_response(
    course_builder,
) -> CourseLandingPageResponse:
    return CourseLandingPageResponse(
        course_builder_id=course_builder.id,
        course_title=course_builder.course_title,
        course_subtitle=course_builder.course_subtitle,
        course_description=course_builder.course_description,
        language=course_builder.language,
        level=course_builder.level,
        category_id=course_builder.category_id,
        thumbnail_url=resolve_secure_content_url(course_builder.thumbnail_url),
        current_step=course_builder.current_step,
        progress_percentage=course_builder.progress_percentage or 0,
    )

def update_course_landing_page_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
    payload: CourseLandingPageUpdateRequest,
    thumbnail: UploadFile | None,
) -> CourseLandingPageResponse:

    course_builder = get_owned_course_builder(
        db,
        current_user,
        course_builder_id,
    )
    category = get_category_by_id(
            db,
            payload.category_id,
        )
    if category is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Category not found.",
            )
    try:
  
        if thumbnail:
            if course_builder.thumbnail_url:
                delete_course_thumbnail(
                    course_builder.thumbnail_url,
                )

            course_builder.thumbnail_url = (
                save_course_thumbnail(
                    thumbnail,
                    course_builder.id,
                )
            )

        course_builder.course_title = (
            payload.course_title
        )

        course_builder.course_subtitle = (
            payload.course_subtitle
        )

        course_builder.course_description = (
            payload.course_description
        )

        course_builder.language = (
            payload.language
        )

        course_builder.level = (
            payload.level
        )

        course_builder.category_id = (
            payload.category_id
        )

        mark_step_completed_and_update_progress(
            db,
            course_builder,
            CourseBuilderStep.LANDING_PAGE,
        )

        db.add(course_builder)

        db.commit()

        db.refresh(
            course_builder,
        )

    except Exception:
        db.rollback()
        raise

    return build_course_landing_page_response(
        course_builder,
    )


def get_course_landing_page_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> CourseLandingPageResponse:

    course_builder = get_owned_course_builder(
        db,
        current_user,
        course_builder_id,
    )

    return build_course_landing_page_response(
        course_builder,
    )
