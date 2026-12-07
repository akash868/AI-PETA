from datetime import datetime

from pydantic import BaseModel

from app.schemas.student_assignment_submission_schema import (
    SubmittedFileResponse,
)


class OverdueAssignmentResourceResponse(BaseModel):
    resource_id: str
    file_name: str
    file_url: str


class OverdueAssignmentResponse(BaseModel):
    assignment_id: str
    title: str
    description: str
    due_at: datetime
    status: str


class OverdueAssignmentDetailResponse(OverdueAssignmentResponse):
    assignment_no: str

    student_name: str

    student_id: str | None = None

    assigned_at: datetime | None = None

    instructions: list[str] | None = None

    course_title: str | None = None

    assigned_by: str | None = None

    submission_status: str

    submitted_at: datetime | None = None

    is_late: bool = False

    overdue_days: int
    submitted_files: list[SubmittedFileResponse] = []

    attached_resources: list[OverdueAssignmentResourceResponse] = []


class OverdueAssignmentsResponse(BaseModel):
    overdue_assignments: list[OverdueAssignmentResponse]
    total: int
