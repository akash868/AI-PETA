from pathlib import Path 
from io import BytesIO
import tempfile

from sqlalchemy.orm import Session
from fastapi import HTTPException, UploadFile, status
import cv2
from pypdf import PdfReader
from pypdf.errors import PdfReadError
 
from app.models.lesson_model import Lesson, LessonType
from app.models.lesson_content_model import LessonContent
from app.models.user_model import User
 
from app.repository.lesson_content_repository import LessonRepository
 
from app.schemas.lesson_content_schema import (
    LessonUploadSchema,
    LessonTextSchema,
    LessonUpdateSchema,
)
 
from app.utils.file_conent_storage import FileStorage
from app.utils.file_conent_validator import FileValidator
from app.services.content_url_service import build_s3_content_url, parse_s3_content_url
from app.services.s3_service import S3Service, S3StorageError
from app.services.video_transcript_service import extract_video_transcript_text
 
 
class LessonService:
 
    def __init__(self, db: Session):
        self.db = db
        self.repository = LessonRepository(db)
 
 
    def _validate_module(
        self,
        module_id: str,
        teacher_profile_id: str,
    ):
 
        exists = self.repository.module_exists(
            module_id=module_id,
            teacher_profile_id=teacher_profile_id,
        )
 
        if not exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Module not found."
            )
 
    def _validate_duplicate_title(
        self,
        module_id: str,
        lesson_title: str,
        exclude_lesson_id: str | None = None,
    ):
 
        duplicate = self.repository.title_exists(
            module_id=module_id,
            lesson_title=lesson_title.strip(),
            exclude_lesson_id=exclude_lesson_id,
        )
 
        if duplicate:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Lesson title already exists."
            )
 
    def _get_teacher_lesson(
        self,
        lesson_id: str,
        teacher_profile_id: str,
    ) -> Lesson:
 
        lesson = self.repository.get_teacher_lesson(
            lesson_id=lesson_id,
            teacher_profile_id=teacher_profile_id,
        )
 
        if lesson is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Lesson not found."
            )
 
        return lesson
 
    def _build_lesson(
        self,
        lesson_data: LessonUploadSchema | LessonTextSchema,
    ) -> Lesson:
 
        return Lesson(
            module_id=lesson_data.module_id,
            lesson_title=lesson_data.lesson_title.strip(),
            # lesson_description=lesson_data.lesson_description,
            lesson_type=lesson_data.lesson_type,
            duration_seconds=lesson_data.duration_seconds,
            display_order=self.repository.get_next_display_order(
                lesson_data.module_id
            ),
        )
 
    def _build_lesson_content(
        self,
        lesson_id: str,
        file_path: str | None = None,
        original_file_name: str | None = None,
        mime_type: str | None = None,
        file_size: int | None = None,
        text_content: str | None = None,
        page_count: int | None = None,
    ) -> LessonContent:
 
        return LessonContent(
            lesson_id=lesson_id,
            content_url=file_path,
            text_content=text_content,
            original_file_name=original_file_name,
            mime_type=mime_type,
            file_size=file_size,
            page_count=page_count,
        )

    def _store_video_in_s3(
        self,
        lesson_id: str,
        file: UploadFile,
    ) -> tuple[str, int, int, str | None]:
        extension = Path(file.filename).suffix.lower()
        file.file.seek(0)
        content = file.file.read()
        file.file.seek(0)

        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=extension) as temp_file:
                temp_file.write(content)
                temp_path = Path(temp_file.name)

            duration_seconds = self._get_video_duration(temp_path)
            text_content = extract_video_transcript_text(
                temp_path,
                output_stem=f"lesson_{lesson_id}",
                video_name=file.filename,
            )
        finally:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink()

        s3 = S3Service()
        filename = FileStorage.generate_filename(extension)
        object_key = S3Service.build_s3_key(
            "lessons",
            "videos",
            lesson_id,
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

        return (
            build_s3_content_url(s3.bucket_name, object_key),
            len(content),
            duration_seconds,
            text_content,
        )

    def _store_pdf_in_s3(
        self,
        lesson_id: str,
        file: UploadFile,
    ) -> tuple[str, int, int]:
        extension = Path(file.filename).suffix.lower()
        file.file.seek(0)
        content = file.file.read()
        file.file.seek(0)

        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=extension) as temp_file:
                temp_file.write(content)
                temp_path = Path(temp_file.name)

            page_count = len(PdfReader(str(temp_path)).pages)
        except PdfReadError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only valid PDF files are allowed.",
            ) from exc
        finally:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink()

        s3 = S3Service()
        filename = FileStorage.generate_filename(extension)
        object_key = S3Service.build_s3_key(
            "lessons",
            "documents",
            lesson_id,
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
                detail="Unable to upload PDF to secure storage.",
            ) from exc

        return build_s3_content_url(s3.bucket_name, object_key), len(content), page_count

    @staticmethod
    def _get_video_duration(video_path: Path) -> int:
        video = cv2.VideoCapture(str(video_path))
        if not video.isOpened():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unable to open video.",
            )

        fps = video.get(cv2.CAP_PROP_FPS)
        total_frames = video.get(cv2.CAP_PROP_FRAME_COUNT)
        video.release()

        if fps <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unable to determine video FPS.",
            )

        return int(total_frames / fps)

    def _delete_stored_content(
        self,
        content_url: str | None,
    ) -> None:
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
   
    # UPLOAD VIDEO / PDF LESSON
   
 
    async def upload_lesson(
        self,
        lesson_data: LessonUploadSchema,
        file: UploadFile,
        teacher_profile_id: str,
    ):
 
        # Validate Module Ownership
        self._validate_module(
            module_id=lesson_data.module_id,
            teacher_profile_id=teacher_profile_id,
        )
 
        # Verify lesson_id exists inside the given module
        lesson = self.repository.get_lesson_in_module(
            lesson_id=lesson_data.lesson_id,
            module_id=lesson_data.module_id,
        )
 
        if lesson is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Lesson not found in the specified module.",
            )
 
        # Reject if lesson already has content attached
        if lesson.lesson_content is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Lesson already has content. Delete the existing content before uploading.",
            )
 
        # Validate file based on lesson_type
        if lesson_data.lesson_type == LessonType.VIDEO:
            await FileValidator.validate_video(file)
 
        elif lesson_data.lesson_type == LessonType.PDF:
            await FileValidator.validate_pdf(file)
 
        elif lesson_data.lesson_type == LessonType.TEXT:
            await FileValidator.validate_text_file(file)
 
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported lesson type. Allowed: VIDEO, PDF, TEXT.",
            )
 
        try:
 
            if lesson_data.lesson_type == LessonType.VIDEO:
                (
                    relative_path,
                    file_size,
                    duration_seconds,
                    video_text_content,
                ) = self._store_video_in_s3(
                    lesson.id,
                    file,
                )
                lesson.duration_seconds = duration_seconds
            elif lesson_data.lesson_type == LessonType.PDF:
                relative_path, file_size, page_count = self._store_pdf_in_s3(
                    lesson.id,
                    file,
                )
                lesson.duration_seconds = 0
            else:
                # Save non-video lesson content to the existing local store.
                relative_path, _ = FileStorage.save_file(
                    file=file,
                    lesson_type=lesson_data.lesson_type.value,
                )
                lesson.duration_seconds = 0

            extension = Path(file.filename).suffix.lower()
            if extension != ".pdf":
                page_count = None

            #elif extension == ".docx":
               # page_count = FileStorage.get_docx_page_count(relative_path)

 
            # Calculate duration for video
            # if lesson_data.lesson_type == LessonType.VIDEO:
            #     lesson.duration_minutes = FileStorage.get_video_duration(relative_path)
            # else:
            #     lesson.duration_minutes = 0
 
            # Determine File Size
            if lesson_data.lesson_type != LessonType.VIDEO:
                if lesson_data.lesson_type != LessonType.PDF:
                    await file.seek(0)
                    file_bytes = await file.read()
                    file_size = len(file_bytes)
                    await file.seek(0)
 
            # Build and persist Lesson Content
            lesson_content = self._build_lesson_content(
                lesson_id=lesson.id,
                file_path=relative_path,
                original_file_name=file.filename,
                mime_type=file.content_type,
                file_size=file_size,
                text_content=video_text_content
                if lesson_data.lesson_type == LessonType.VIDEO
                else None,
                page_count=page_count,
            )
 
            self.repository.create_lesson_content(lesson_content)
            self.repository.update_lesson(lesson)
 
            # Commit Transaction
            self.repository.commit()
 
            return self.repository.get_lesson_by_id(lesson.id)
 
        except Exception:
 
            self.repository.rollback()
 
            if "relative_path" in locals():
                self._delete_stored_content(relative_path)
 
            raise
    # CREATE TEXT LESSON
 
    async def create_text_lesson(
        self,
        lesson_data: LessonTextSchema,
        teacher_profile_id: str,
    ):
 
        # Validate Module Ownership
        self._validate_module(
            module_id=lesson_data.module_id,
            teacher_profile_id=teacher_profile_id,
        )
 
        # Validate Duplicate Title
        self._validate_duplicate_title(
            module_id=lesson_data.module_id,
            lesson_title=lesson_data.lesson_title,
        )
 
        # Validate Lesson Type
        if lesson_data.lesson_type != LessonType.TEXT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Lesson type must be TEXT."
            )
 
        # Validate Text Content
        FileValidator.validate_text_content(
            lesson_data.text_content
        )
 
        try:
 
            # Create Lesson
            lesson = self._build_lesson(lesson_data)
 
            lesson = self.repository.create_lesson(
                lesson
            )
 
            # Create Lesson Content
            lesson_content = self._build_lesson_content(
                lesson_id=lesson.id,
                text_content=lesson_data.text_content.strip(),
            )
 
            self.repository.create_lesson_content(
                lesson_content
            )
 
            # Commit Transaction
            self.repository.commit()
 
            return self.repository.get_lesson_by_id(
                lesson.id
            )
 
        except Exception:
 
            self.repository.rollback()

            if (
                "new_path" in locals()
                and lesson.lesson_type == LessonType.VIDEO
            ):
                self._delete_stored_content(new_path)
 
            raise
    # LIST LESSONS
 
    def list_lessons(
        self,
        teacher_profile_id: str,
    ):
 
        lessons = self.repository.get_teacher_lessons(
            teacher_profile_id=teacher_profile_id,
        )
 
        return lessons
 
 
    # GET LESSON DETAILS
 
 
    def get_lesson(
        self,
        lesson_id: str,
        teacher_profile_id: str,
    ):
 
        lesson = self._get_teacher_lesson(
            lesson_id=lesson_id,
            teacher_profile_id=teacher_profile_id,
        )
 
        return lesson
    # UPDATE LESSON
 
    async def update_lesson(
        self,
        lesson_id: str,
        lesson_data: LessonUpdateSchema,
        teacher_profile_id: str,
        file: UploadFile | None = None,
        text_content: str | None = None,
    ):
 
        lesson = self._get_teacher_lesson(
            lesson_id,
            teacher_profile_id,
        )
 
        # Duplicate title validation
        if (
            lesson_data.lesson_title
            and lesson_data.lesson_title.strip() != lesson.lesson_title
        ):
 
            self._validate_duplicate_title(
                module_id=lesson.module_id,
                lesson_title=lesson_data.lesson_title,
                exclude_lesson_id=lesson.id,
            )
 
            lesson.lesson_title = lesson_data.lesson_title.strip()
 
        # if lesson_data.lesson_description is not None:
        #     lesson.lesson_description = lesson_data.lesson_description
 
        # if lesson_data.duration_minutes is not None:
        #     lesson.duration_minutes = lesson_data.duration_minutes
 
        if lesson_data.display_order is not None:
            lesson.display_order = lesson_data.display_order
 
        lesson_content = lesson.lesson_content
        previous_content_url = None
 
        # TEXT Lesson
        if lesson.lesson_type == LessonType.TEXT:
 
            if text_content is not None:
 
                FileValidator.validate_text_content(
                    text_content
                )
 
                lesson_content.text_content = text_content.strip()
 
        # VIDEO/PDF Lesson
        elif file is not None:
            previous_content_url = lesson_content.content_url
 
            if lesson.lesson_type == LessonType.VIDEO:
                await FileValidator.validate_video(file)
 
            elif lesson.lesson_type == LessonType.PDF:
                await FileValidator.validate_pdf(file)
 
            if lesson.lesson_type == LessonType.VIDEO:
                (
                    new_path,
                    file_size,
                    duration_seconds,
                    video_text_content,
                ) = self._store_video_in_s3(
                    lesson.id,
                    file,
                )
                lesson.duration_seconds = duration_seconds
            elif lesson.lesson_type == LessonType.PDF:
                new_path, file_size, page_count = self._store_pdf_in_s3(
                    lesson.id,
                    file,
                )
                lesson.duration_seconds = 0
            else:
                new_path, _ = FileStorage.replace_file(
                    old_relative_path=lesson_content.content_url,
                    new_file=file,
                    lesson_type=lesson.lesson_type.value,
                )
                lesson.duration_seconds = 0

            extension = Path(file.filename).suffix.lower()

            if extension == ".pdf":
                lesson_content.page_count = page_count

            #elif extension == ".docx":
                #lesson_content.page_count = FileStorage.get_docx_page_count(new_path)

            if lesson.lesson_type == LessonType.VIDEO:
                file_bytes = b""
            elif lesson.lesson_type == LessonType.PDF:
                file_bytes = b""
            else:
                await file.seek(0)
                file_bytes = await file.read()
 
            lesson_content.content_url = new_path
            lesson_content.original_file_name = file.filename
            lesson_content.mime_type = file.content_type
            lesson_content.file_size = (
                file_size
                if lesson.lesson_type in {LessonType.VIDEO, LessonType.PDF}
                else len(file_bytes)
            )
            if lesson.lesson_type == LessonType.VIDEO:
                lesson_content.text_content = video_text_content
            elif lesson.lesson_type == LessonType.PDF:
                lesson_content.text_content = None
 
            await file.seek(0)
 
        try:
 
            self.repository.update_lesson(
                lesson
            )
 
            self.repository.update_lesson_content(
                lesson_content
            )
 
            self.repository.commit()

            if previous_content_url and previous_content_url != lesson_content.content_url:
                self._delete_stored_content(previous_content_url)
 
            return self.repository.get_lesson_by_id(
                lesson.id
            )
 
        except Exception:
 
            self.repository.rollback()
 
            raise
 
    # DELETE LESSON
 
    def delete_lesson(
        self,
        lesson_id: str,
        teacher_profile_id: str,
    ):
 
        lesson = self._get_teacher_lesson(
            lesson_id,
            teacher_profile_id,
        )
 
        lesson_content = lesson.lesson_content
 
        try:
 
            if (
                lesson.lesson_type != LessonType.TEXT
                and lesson_content
                and lesson_content.content_url
            ):
 
                self._delete_stored_content(lesson_content.content_url)
 
            if lesson_content:
 
                self.repository.delete_lesson_content(
                    lesson_content
                )
 
            self.repository.commit()
 
            return {
                "message": "Lesson content deleted successfully."
            }
 
        except Exception:
 
            self.repository.rollback()
 
            raise
 
 
# MODULE-LEVEL SERVICE WRAPPER FUNCTIONS
 
async def upload_lesson_service(
    db: Session,
    current_user: User,
    lesson_data: LessonUploadSchema,
    file: UploadFile,
):
    service = LessonService(db)
    teacher_profile_id = current_user.teacher_profile.id if current_user.teacher_profile else None
    if not teacher_profile_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found."
        )
    return await service.upload_lesson(
        lesson_data=lesson_data,
        file=file,
        teacher_profile_id=teacher_profile_id,
    )
 
 
async def create_text_lesson_service(
    db: Session,
    current_user: User,
    lesson_data: LessonTextSchema,
):
    service = LessonService(db)
    teacher_profile_id = current_user.teacher_profile.id if current_user.teacher_profile else None
    if not teacher_profile_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found."
        )
    return await service.create_text_lesson(
        lesson_data=lesson_data,
        teacher_profile_id=teacher_profile_id,
    )
 
 
def get_teacher_lessons_service(
    db: Session,
    current_user: User,
):
    service = LessonService(db)
    teacher_profile_id = current_user.teacher_profile.id if current_user.teacher_profile else None
    if not teacher_profile_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found."
        )
    return service.list_lessons(
        teacher_profile_id=teacher_profile_id,
    )
 
 
def get_teacher_lesson_service(
    db: Session,
    current_user: User,
    lesson_id: str,
):
    service = LessonService(db)
    teacher_profile_id = current_user.teacher_profile.id if current_user.teacher_profile else None
    if not teacher_profile_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found."
        )
    return service.get_lesson(
        lesson_id=lesson_id,
        teacher_profile_id=teacher_profile_id,
    )
 
 
async def update_lesson_service(
    db: Session,
    current_user: User,
    lesson_id: str,
    lesson_data: LessonUpdateSchema,
    file: UploadFile | None = None,
    text_content: str | None = None,
):
    service = LessonService(db)
    teacher_profile_id = current_user.teacher_profile.id if current_user.teacher_profile else None
    if not teacher_profile_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found."
        )
    return await service.update_lesson(
        lesson_id=lesson_id,
        lesson_data=lesson_data,
        teacher_profile_id=teacher_profile_id,
        file=file,
        text_content=text_content,
    )
 
 
def delete_lesson_service(
    db: Session,
    current_user: User,
    lesson_id: str,
):
    service = LessonService(db)
    teacher_profile_id = current_user.teacher_profile.id if current_user.teacher_profile else None
    if not teacher_profile_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found."
        )
    return service.delete_lesson(
        lesson_id=lesson_id,
        teacher_profile_id=teacher_profile_id,
    )
 
