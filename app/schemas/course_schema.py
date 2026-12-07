from enum import Enum
from typing import Optional
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field
from typing import Optional

from app.core.enums import CourseBuilderStatus,CourseLevel
from app.models.course_model import CourseStatus


class CourseDifficulty(
    str,
    Enum,
):
    BEGINNER = "BEGINNER"
    INTERMEDIATE = "INTERMEDIATE"
    ADVANCED = "ADVANCED"


class CreateCourseRequest(BaseModel):
    title: str = Field(
        ...,
        min_length=1,
        max_length=255,
    )

    description: Optional[str] = None

    category_id: str
    subject_ids: Optional[list[str]] = None

    difficulty_level: CourseDifficulty


class UpdateCourseRequest(BaseModel):
    title: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=255,
    )

    description: Optional[str] = None
    category_id: Optional[str] =None
    subject_ids: Optional[list[str]] = None
    difficulty_level: Optional[
        CourseDifficulty
    ] = None

    status: Optional[
        CourseStatus
    ] = None

    thumbnail_url: Optional[str] = None

class CourseResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True
    )

    id: str

    title: str

    description: Optional[str]
    
    category_id: Optional[str] =None
    
    subject_ids: Optional[list[str]] = None

    thumbnail_url: Optional[str]

    difficulty_level: CourseDifficulty

    status: str

    created_by: str

class CourseListResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True
    )

    id: str

    title: str

    description: Optional[str]

    category_id: Optional[str] =None
    
    subject_ids: Optional[list[str]] = None

    thumbnail_url: Optional[str]

    difficulty_level: CourseDifficulty

    status: str
    
    published_at: Optional[datetime]
    
class CourseAdminListResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True
    )

    id: str

    title: str

    description: Optional[str]
    
    category_id: Optional[str] =None

    subject_ids: Optional[list[str]] = None

    thumbnail_url: Optional[str]
    
    students: Optional[int] = Field(default=0)

    difficulty_level: CourseDifficulty

    status: str
    
    published_at: Optional[datetime]


class CourseDetailResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True
    )

    id: str

    title: str

    description: Optional[str]
    
    category_id: Optional[str] =None
    
    subject_ids: Optional[list[str]] = None

    thumbnail_url: Optional[str]

    difficulty_level: CourseDifficulty

    status: str

    created_by: str

    instructor_teacher_profile_id: Optional[str]


class LessonReviewResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True
    )

    id: str
    lesson_title: str
    lesson_type: str
    # duration_minutes: int
    duration_minutes: Optional[int] = None
    display_order: int


class ModuleReviewResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True
    )

    id: str
    module_name: str
    description: Optional[str]
    display_order: int
    lessons: list[LessonReviewResponse]


class CourseReviewResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True
    )

    id: str
    title: str
    description: Optional[str]
    thumbnail_url: Optional[str]
    difficulty_level: CourseDifficulty
    status: str
    category_id:Optional[str]
    # subject_name: str

    modules: list[ModuleReviewResponse]


class MessageResponse(BaseModel):
    message: str


class PublishCourseResponse(BaseModel):
    message: str

class UnpublishCourseResponse(BaseModel):
    message: str

class CourseBuilderListResponse(BaseModel):
    id: str
    course_id: str | None = None

    course_title: str | None
    course_subtitle: str | None

    language: str | None
    level: CourseLevel | None

    category_id: str | None
    thumbnail_url: str | None

    progress_percentage: int
    current_step: str | None

    status: CourseBuilderStatus

    is_submitted: bool
    is_published: bool
    students: int = 0
    submitted_at: datetime | None = None
    published_at: datetime | None = None

    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CourseBuilderPublishResponse(BaseModel):
    message: str
    course_id: str


class CourseBuilderSubmitResponse(BaseModel):
    message: str
    course_builder_id: str
    status: str


class CourseBuilderReviewLessonResponse(BaseModel):
    id: str
    lesson_title: str
    lesson_type: str
    display_order: int
    has_content: bool = False


class CourseBuilderReviewModuleResponse(BaseModel):
    id: str
    module_name: str
    description: str | None
    display_order: int
    lessons: list[CourseBuilderReviewLessonResponse]


class CourseBuilderReviewResponse(BaseModel):
    id: str
    course_id: str | None = None
    title: str | None
    description: str | None
    thumbnail_url: str | None
    difficulty_level: str | None
    status: str
    category_id: str | None
    modules: list[CourseBuilderReviewModuleResponse]
