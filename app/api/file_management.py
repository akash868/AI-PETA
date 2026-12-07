from __future__ import annotations

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user_model import User
from app.schemas.file_schema import (
    FileMetadataResponse,
    LessonFilesByTypeResponse,
    MultipleFileUploadResponse,
    PresignedUploadUrlResponse,
    PresignedUrlResponse,
)
from app.services.file_management_service import FileManagementService
from app.core.config import settings

router = APIRouter(tags=["S3 File Management"])


def file_service(db: Session = Depends(get_db)) -> FileManagementService:
    return FileManagementService(db)


@router.post(
    "/users/me/profile-photo",
    status_code=status.HTTP_201_CREATED,
    response_model=FileMetadataResponse,
)
def upload_my_profile_photo(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    service: FileManagementService = Depends(file_service),
):
    return service.upload_profile_photo(current_user, file)


@router.post(
    "/courses/{course_id}/thumbnail",
    status_code=status.HTTP_201_CREATED,
    response_model=FileMetadataResponse,
)
def upload_course_thumbnail(
    course_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    service: FileManagementService = Depends(file_service),
):
    return service.upload_course_thumbnail(current_user, course_id, file)


@router.post(
    "/courses/{course_id}/resources",
    status_code=status.HTTP_201_CREATED,
    response_model=MultipleFileUploadResponse,
)
def upload_course_resources(
    course_id: str,
    files: list[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    service: FileManagementService = Depends(file_service),
):
    return {"files": service.upload_course_resources(current_user, course_id, files)}


@router.post(
    "/modules/{module_id}/resources",
    status_code=status.HTTP_201_CREATED,
    response_model=MultipleFileUploadResponse,
)
def upload_module_resources(
    module_id: str,
    files: list[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    service: FileManagementService = Depends(file_service),
):
    return {"files": service.upload_module_resources(current_user, module_id, files)}


@router.post(
    "/lessons/{lesson_id}/files",
    status_code=status.HTTP_201_CREATED,
    response_model=MultipleFileUploadResponse,
)
def upload_lesson_files(
    lesson_id: str,
    files: list[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    service: FileManagementService = Depends(file_service),
):
    uploaded = service.upload_lesson_files(current_user, lesson_id, files)
    return {"lesson_id": lesson_id, "files": uploaded}


@router.get(
    "/lessons/{lesson_id}/files",
    response_model=LessonFilesByTypeResponse,
)
def list_lesson_files(
    lesson_id: str,
    current_user: User = Depends(get_current_user),
    service: FileManagementService = Depends(file_service),
):
    return {
        "lesson_id": lesson_id,
        "files": service.list_lesson_files(current_user, lesson_id),
    }


@router.post(
    "/lessons/{lesson_id}/files/presigned-upload-url",
    response_model=PresignedUploadUrlResponse,
)
def create_lesson_presigned_upload_url(
    lesson_id: str,
    file_name: str = Query(...),
    mime_type: str = Query(...),
    current_user: User = Depends(get_current_user),
    service: FileManagementService = Depends(file_service),
):
    return service.generate_lesson_presigned_upload_url(
        current_user,
        lesson_id,
        file_name,
        mime_type,
    )


@router.get(
    "/lesson-files/{file_id}/url",
    response_model=PresignedUrlResponse,
)
def get_lesson_file_url(
    file_id: str,
    current_user: User = Depends(get_current_user),
    service: FileManagementService = Depends(file_service),
):
    return {
        "file_id": file_id,
        "url": service.get_presigned_url(current_user, file_id),
        "expires_in": settings.S3_PRESIGNED_URL_EXPIRY,
    }


@router.delete("/lesson-files/{file_id}")
def delete_lesson_file(
    file_id: str,
    current_user: User = Depends(get_current_user),
    service: FileManagementService = Depends(file_service),
):
    return service.delete_file(current_user, file_id)
