from datetime import datetime

from pydantic import BaseModel


class AssignmentCountsResponse(BaseModel):
    all: int
    pending: int
    overdue: int
    submitted: int
    graded: int


class StudentAssignmentResponse(BaseModel):
    assignment_id: str
    assignment_name: str
    course_name: str
    due_at: datetime | None = None
    submitted_at: datetime | None = None
    status: str
    action: str


class StudentAssignmentsResponse(BaseModel):
    counts: AssignmentCountsResponse
    assignments: list[StudentAssignmentResponse]

class AssignmentResourceResponse(BaseModel):
    id: str
    name: str
    resource_type: str
    url: str


class StudentAssignmentDetailResponse(BaseModel):
    assignment_id: str
    assignment_no: str
    assignment_name: str
    student_name: str
    student_id: str | None = None
    course_name: str
    assigned_by: str
    assigned_at: datetime | None = None
    due_at: datetime | None = None
    description: str
    instructions: list[str] | None = None
    resources: list[AssignmentResourceResponse]
    can_start_submission: bool
    submission_status: str | None = None
