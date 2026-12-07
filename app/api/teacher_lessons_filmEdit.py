from fastapi import APIRouter, Depends, UploadFile, File, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.film_edit_schema import FilmEditUpdateSchema, FilmEditResponseSchema
from app.services.film_edit_service import FilmEditService

router = APIRouter(
    prefix="/course",
    tags=["Film & Edit"]
)

@router.post(
    "/{course_builder_id}/film-edit/preview-video",
    response_model=FilmEditResponseSchema,
    status_code=status.HTTP_200_OK,
)
def upload_preview_video(
    course_builder_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """
    Upload preview/intro video for the course.
    """
    return FilmEditService.upload_preview_video(db, course_builder_id, file)

@router.post(
    "/{course_builder_id}/film-edit/raw-footage",
    response_model=FilmEditResponseSchema,
    status_code=status.HTTP_200_OK,
)
def upload_raw_footage(
    course_builder_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """
    Upload raw footage for the course.
    """
    return FilmEditService.upload_raw_footage(db, course_builder_id, file)


@router.put(
    "/{course_builder_id}/film-edit",
    response_model=FilmEditResponseSchema,
    status_code=status.HTTP_200_OK,
)
def save_resolution(
    course_builder_id: str,
    update_data: FilmEditUpdateSchema,
    db: Session = Depends(get_db)
):
    """
    Save the video resolution for the course.
    """
    return FilmEditService.save_resolution(db, course_builder_id, update_data)


@router.get(
    "/{course_builder_id}/film-edit",
    response_model=FilmEditResponseSchema,
    status_code=status.HTTP_200_OK,
)
def get_film_edit_details(
    course_builder_id: str,
    db: Session = Depends(get_db)
):
    """
    Get Film & Edit details for the course.
    """
    return FilmEditService.get_film_edit_details(db, course_builder_id)


@router.delete(
    "/{course_builder_id}/film-edit/preview-video",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_preview_video(
    course_builder_id: str,
    db: Session = Depends(get_db)
):
    """
    Delete the uploaded preview video (optional).
    """
    FilmEditService.delete_preview_video(db, course_builder_id)
    return None


@router.delete(
    "/{course_builder_id}/film-edit/rawfootage-video",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_raw_footage_video(
    course_builder_id: str,
    db: Session = Depends(get_db)
):
    """
    Delete the uploaded raw footage video (optional).
    """
    FilmEditService.delete_raw_footage(db, course_builder_id)
    return None
