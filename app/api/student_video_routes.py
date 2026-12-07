from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_student
from app.models.student_profile_model import StudentProfile
from app.models.student_video_upload_model import VideoProcessingStatus
from app.models.user_model import User
from app.schemas.student_video_schema import (
    StudentVideoAccessUrlOut,
    StudentVideoStatusOut,
    StudentVideoUploadOut,
)
from app.services.student_video_service import (
    get_student_video_access_url,
    get_student_video_status,
    list_student_videos,
    upload_student_video,
)
from app.core.config import settings

router = APIRouter(prefix="/student/videos", tags=["Student Videos"])


def _get_student_profile(db: Session, current_user: User) -> StudentProfile:
    profile = (
        db.query(StudentProfile)
        .filter(StudentProfile.user_id == current_user.id)
        .first()
    )
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found for this user.",
        )
    return profile


@router.post(
    "",
    response_model=StudentVideoStatusOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_video(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    student_profile = _get_student_profile(db, current_user)
    video = await upload_student_video(
        db=db,
        student_profile_id=student_profile.id,
        file=file,
        background_tasks=background_tasks,
    )
    return StudentVideoStatusOut(
        **StudentVideoUploadOut.model_validate(video).model_dump(),
        ready_for_questions=video.status == VideoProcessingStatus.COMPLETED,
    )


@router.get("", response_model=list[StudentVideoStatusOut])
def list_videos(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    student_profile = _get_student_profile(db, current_user)
    return [
        StudentVideoStatusOut(
            **StudentVideoUploadOut.model_validate(video).model_dump(),
            ready_for_questions=video.status == VideoProcessingStatus.COMPLETED,
        )
        for video in list_student_videos(db, student_profile.id)
    ]


@router.get("/{video_id}/status", response_model=StudentVideoStatusOut)
def video_status(
    video_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    student_profile = _get_student_profile(db, current_user)
    video = get_student_video_status(db, student_profile.id, video_id)
    return StudentVideoStatusOut(
        **StudentVideoUploadOut.model_validate(video).model_dump(),
        ready_for_questions=video.status == VideoProcessingStatus.COMPLETED,
    )


@router.get("/{video_id}/url", response_model=StudentVideoAccessUrlOut)
def video_access_url(
    video_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    student_profile = _get_student_profile(db, current_user)
    url = get_student_video_access_url(db, student_profile.id, video_id)
    return StudentVideoAccessUrlOut(
        url=url,
        expires_in_seconds=settings.AWS_S3_PRESIGNED_URL_EXPIRE_SECONDS,
    )
