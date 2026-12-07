from fastapi import HTTPException, status, UploadFile
from sqlalchemy.orm import Session
from app.repository.film_edit_repository import FilmEditRepository
from app.schemas.film_edit_schema import FilmEditUpdateSchema, FilmEditResponseSchema
from app.utils.file_conent_storage import FileStorage
from app.constants import film_edit_constants
from pathlib import Path
from io import BytesIO
from app.services.course_builder_step_progress_service import set_step_completion_and_update_progress
from app.core.enums import CourseBuilderStep
from app.services.content_url_service import (
    build_s3_content_url,
    parse_s3_content_url,
    resolve_secure_content_url,
)
from app.services.s3_service import S3Service, S3StorageError


class FilmEditService:
    """
    Service for handling Film & Edit business logic.
    """

    @staticmethod
    def sync_step_completion(db: Session, course_builder) -> None:
        """
        Film & Edit counts as done only once the intro video is actually uploaded
        and a resolution is chosen. Re-evaluated on every upload/delete so removing
        the video takes the step back out of the completed state.
        Raw footage stays optional.
        """
        is_completed = bool(
            course_builder.intro_video_url
            and
            course_builder.video_resolution
        )

        set_step_completion_and_update_progress(
            db,
            course_builder,
            CourseBuilderStep.FILM_EDIT,
            is_completed,
        )

        db.commit()

    @staticmethod
    def validate_video_file(file: UploadFile):
        """
        Validates the uploaded video file for allowed extension and max size.
        """
        extension = Path(file.filename).suffix.lower()
        if extension not in film_edit_constants.ALLOWED_VIDEO_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=film_edit_constants.INVALID_VIDEO_FORMAT
            )
        
        # Check size (MAX_VIDEO_SIZE_MB)
        file.file.seek(0, 2)
        file_size_mb = file.file.tell() / (1024 * 1024)
        file.file.seek(0)
        
        if file_size_mb > film_edit_constants.MAX_VIDEO_SIZE_MB:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=film_edit_constants.VIDEO_SIZE_EXCEEDED
            )

    @staticmethod
    def _upload_video_to_s3(
        course_builder_id: str,
        file: UploadFile,
        folder: str,
    ) -> str:
        extension = Path(file.filename).suffix.lower()
        file.file.seek(0)
        content = file.file.read()
        file.file.seek(0)

        s3 = S3Service()
        filename = FileStorage.generate_filename(extension)
        object_key = S3Service.build_s3_key(
            "courses",
            "resources",
            "course-builders",
            course_builder_id,
            "film-edit-videos",
            folder,
            filename,
        )
        try:
            s3.upload_fileobj(
                BytesIO(content),
                object_key=object_key,
                content_type=file.content_type,
            )
        except S3StorageError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to upload video to secure storage.",
            ) from exc

        return build_s3_content_url(s3.bucket_name, object_key)

    @staticmethod
    def _delete_stored_video(content_url: str | None) -> None:
        if not content_url:
            return

        s3_location = parse_s3_content_url(content_url)
        if s3_location:
            bucket, object_key = s3_location
            try:
                S3Service(bucket_name=bucket).delete_file(object_key)
            except S3StorageError:
                pass
            return

        FileStorage.delete_file(content_url)

    @staticmethod
    def _response(course_builder) -> FilmEditResponseSchema:
        response = FilmEditResponseSchema.model_validate(course_builder)
        response.intro_video_url = resolve_secure_content_url(
            response.intro_video_url
        )
        response.raw_footage_url = resolve_secure_content_url(
            response.raw_footage_url
        )
        return response

    @staticmethod
    def upload_preview_video(db: Session, course_builder_id: str, file: UploadFile) -> FilmEditResponseSchema:
        course_builder = FilmEditRepository.get_course_builder(db, course_builder_id)
        if not course_builder:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, 
                detail=film_edit_constants.COURSE_BUILDER_NOT_FOUND
            )
        
        FilmEditService.validate_video_file(file)

        previous_url = course_builder.intro_video_url
        content_url = FilmEditService._upload_video_to_s3(
            course_builder_id,
            file,
            "preview",
        )
        
        try:
            updated = FilmEditRepository.update_film_edit(db, course_builder, {"intro_video_url": content_url})
        except Exception:
            FilmEditService._delete_stored_video(content_url)
            raise
        FilmEditService._delete_stored_video(previous_url)
        FilmEditService.sync_step_completion(db, updated)
        return FilmEditService._response(updated)

    @staticmethod
    def upload_raw_footage(db: Session, course_builder_id: str, file: UploadFile) -> FilmEditResponseSchema:
        course_builder = FilmEditRepository.get_course_builder(db, course_builder_id)
        if not course_builder:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, 
                detail=film_edit_constants.COURSE_BUILDER_NOT_FOUND
            )
        
        FilmEditService.validate_video_file(file)

        previous_url = course_builder.raw_footage_url
        content_url = FilmEditService._upload_video_to_s3(
            course_builder_id,
            file,
            "raw-footage",
        )
        
        try:
            updated = FilmEditRepository.update_film_edit(db, course_builder, {"raw_footage_url": content_url})
        except Exception:
            FilmEditService._delete_stored_video(content_url)
            raise
        FilmEditService._delete_stored_video(previous_url)
        return FilmEditService._response(updated)

    @staticmethod
    def save_resolution(db: Session, course_builder_id: str, update_data: FilmEditUpdateSchema) -> FilmEditResponseSchema:
        course_builder = FilmEditRepository.get_course_builder(db, course_builder_id)
        if not course_builder:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, 
                detail=film_edit_constants.COURSE_BUILDER_NOT_FOUND
            )
        
        updated = FilmEditRepository.update_film_edit(db, course_builder, {"video_resolution": update_data.video_resolution})
        FilmEditService.sync_step_completion(db, updated)
        return FilmEditService._response(updated)

    @staticmethod
    def get_film_edit_details(db: Session, course_builder_id: str) -> FilmEditResponseSchema:
        course_builder = FilmEditRepository.get_course_builder(db, course_builder_id)
        if not course_builder:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, 
                detail=film_edit_constants.COURSE_BUILDER_NOT_FOUND
            )
        
        return FilmEditService._response(course_builder)

    @staticmethod
    def delete_preview_video(db: Session, course_builder_id: str):
        course_builder = FilmEditRepository.get_course_builder(db, course_builder_id)
        if not course_builder:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, 
                detail=film_edit_constants.COURSE_BUILDER_NOT_FOUND
            )
        
        if course_builder.intro_video_url:
            FilmEditService._delete_stored_video(course_builder.intro_video_url)
            FilmEditRepository.update_film_edit(db, course_builder, {"intro_video_url": None})
            FilmEditService.sync_step_completion(db, course_builder)

    @staticmethod
    def delete_raw_footage(db: Session, course_builder_id: str):
        course_builder = FilmEditRepository.get_course_builder(db, course_builder_id)
        if not course_builder:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, 
                detail=film_edit_constants.COURSE_BUILDER_NOT_FOUND
            )
        
        if course_builder.raw_footage_url:
            FilmEditService._delete_stored_video(course_builder.raw_footage_url)
            FilmEditRepository.update_film_edit(db, course_builder, {"raw_footage_url": None})
