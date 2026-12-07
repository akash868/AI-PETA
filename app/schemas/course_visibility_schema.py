from pydantic import BaseModel, Field
from typing import List

from app.models.course_visibility_model import CourseVisibilityType


class UpdateCourseVisibilitySchema(BaseModel):
    visibility_type: CourseVisibilityType
    student_profile_ids: List[str] = Field(default_factory=list)


class AssignedStudentSchema(BaseModel):
    id: str
    name: str


class CourseVisibilityResponseSchema(BaseModel):
    course_id: str
    visibility_type: CourseVisibilityType
    assigned_students: List[AssignedStudentSchema]