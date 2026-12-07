from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.enums import CourseBuilderStep
from app.models.user_model import User
from app.repository.course_builder_captions_repository import (
    update_course_builder_captions,
)
from app.repository.course_builder_intended_learners_repository import (
    get_course_builder_by_id_and_teacher_id,
    get_teacher_profile_by_user_id,
)
from app.schemas.course_builder_captions_schema import (
    CourseBuilderCaptionsResponse,
)
from app.services.course_builder_step_progress_service import mark_step_completed_and_update_progress
from app.utils.course_caption_upload import (
    delete_caption_file,
    save_caption_file,
)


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

    course_builder = get_course_builder_by_id_and_teacher_id(
        db,
        course_builder_id,
        teacher_profile_id,
    )

    if course_builder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course builder draft not found.",
        )

    return course_builder


def build_captions_response(
    course_builder,
) -> CourseBuilderCaptionsResponse:
    return CourseBuilderCaptionsResponse(
        course_builder_id=course_builder.id,
        caption_file_url=course_builder.caption_file_url,
        caption_language=course_builder.caption_language,
        auto_generate_caption=(
            course_builder.auto_generate_caption
        ),
        current_step=course_builder.current_step,
        progress_percentage=(
            course_builder.progress_percentage or 0
        ),
    )


def get_course_builder_captions_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> CourseBuilderCaptionsResponse:
    course_builder = get_owned_course_builder(
        db,
        current_user,
        course_builder_id,
    )

    return build_captions_response(course_builder)


def upload_course_builder_captions_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
    file: UploadFile | None,
    caption_language: str,
) -> CourseBuilderCaptionsResponse:
    course_builder = get_owned_course_builder(
        db,
        current_user,
        course_builder_id,
    )

    old_caption_file_url = course_builder.caption_file_url

    # Without a new file only the language changes, which still needs a
    # caption file already on record.
    if file is None or not file.filename:
        if not old_caption_file_url:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Caption file is required.",
            )
        new_caption_file_url = None
    else:
        new_caption_file_url = save_caption_file(
            file,
            course_builder.id,
        )

    try:
        update_course_builder_captions(
            db,
            course_builder,
            new_caption_file_url or old_caption_file_url,
            caption_language,
        )

        mark_step_completed_and_update_progress(
            db,
            course_builder,
            CourseBuilderStep.CAPTIONS,
        )

        db.commit()
        db.refresh(course_builder)

    except Exception:
        db.rollback()
        delete_caption_file(new_caption_file_url)
        raise

    if new_caption_file_url and old_caption_file_url:
        delete_caption_file(old_caption_file_url)

    return build_captions_response(course_builder)