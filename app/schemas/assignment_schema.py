from datetime import datetime

from pydantic import BaseModel, Field

from app.models.assignment_model import AssignmentStatus
from app.models.assignment_resource_model import AssignmentResourceType


class AssignmentResourceResponse(BaseModel):
    id: str
    resource_type: AssignmentResourceType
    name: str
    resource_url: str | None = None


class AssignmentResponse(BaseModel):
    id: str
    created_by: str
    course_id: str
    course_name:str
    subject_id: str
    subject_name:str
    title: str
    description: str
    instructions: str | None
    due_at: datetime | None
    status: AssignmentStatus
    total_learners: int = 0
    submitted_learners: int = 0
    not_submitted_learners: int = 0
    published_at: datetime | None

    resources: list[AssignmentResourceResponse] = Field(
        default_factory=list
    )

    student_profile_ids: list[str] = Field(
        default_factory=list
    )

    group_ids: list[str] = Field(
        default_factory=list
    )
    
class AssignmentUpdateRequest(BaseModel):
    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=50,
    )

    description: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )

    course_id: str | None = None

    subject_id: str | None = None

    instructions: str | None = Field(default=None, max_length=100)

    due_at: datetime | None = None

    resource_urls: list[str] | None = None

    remove_resource_ids: list[str] = Field(
        default_factory=list
    )

    student_profile_ids: list[str] | None = None

    group_ids: list[str] | None = None
    
class AssignmentStatusUpdateRequest(BaseModel):
    status: AssignmentStatus

class AssignmentListResponse(BaseModel):
    total_assignments: int
    published_assignments_count: int
    pending_review_count: int
    assigned_not_submitted_count: int
    total_learners: int
    submitted_learners: int
    assignments: list[AssignmentResponse] = Field(default_factory=list)