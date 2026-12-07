from datetime import datetime

from pydantic import BaseModel

from app.models.student_video_upload_model import VideoProcessingStatus


class StudentVideoUploadOut(BaseModel):
    id: str
    original_file_name: str
    status: VideoProcessingStatus
    processing_error: str | None = None
    chunk_count: int = 0
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}


class StudentVideoStatusOut(StudentVideoUploadOut):
    ready_for_questions: bool


class StudentVideoAccessUrlOut(BaseModel):
    url: str
    expires_in_seconds: int
