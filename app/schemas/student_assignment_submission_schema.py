from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AssignmentStartResponse(BaseModel):
    assignment_id: str
    assignment_name: str
    due_date: datetime | None = None
    status: str
    can_submit: bool


class SubmittedFileResponse(BaseModel):
    file_id: str
    file_name: str
    file_url: str
    mime_type: str
    file_size: int | None = None


class AssignmentSubmissionResponse(BaseModel):
    submission_id: str
    assignment_id: str
    assignment_name: str
    due_date: datetime | None = None
    submitted_at: datetime
    status: str
    comment: str | None = None
    files: list[SubmittedFileResponse]


class AssignmentSubmissionDetailsResponse(BaseModel):
    submission_id: str
    assignment_id: str
    assignment_name: str
    course_name: str
    instructor_name: str | None = None
    description: str | None = None
    due_date: datetime | None = None
    submitted_at: datetime | None = None
    status: str
    evaluation_status: str
    comment: str | None = None
    resources: list[dict]
    submitted_files: list[SubmittedFileResponse]

    model_config = ConfigDict(from_attributes=True)
