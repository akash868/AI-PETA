from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


LessonType = Literal["VIDEO", "PDF", "TEXT"]


class AssignedCourseResponse(BaseModel):
    id: str
    title: str
    description: str | None
    thumbnail_url: str | None
    difficulty_level: str
    instructor_name: str | None
    completed_lessons: int
    total_lessons: int
    progress_percentage: int
    is_completed: bool


class CourseCountResponse(BaseModel):
    count: int


class CourseLessonResponse(BaseModel):
    id: str
    title: str
    description: str | None
    lesson_type: LessonType
    duration_seconds: int | None
    display_order: int
    watch_percentage: int
    time_spent_seconds: int
    progress_percentage: int
    is_completed: bool
    is_locked: bool
    is_preview: bool


class CourseModuleResponse(BaseModel):
    id: str
    module_name: str
    description: str | None
    display_order: int
    completed_lessons: int
    total_lessons: int
    progress_percentage: int
    lessons: list[CourseLessonResponse]


class CourseDetailsResponse(BaseModel):
    id: str
    title: str
    description: str | None
    thumbnail_url: str | None
    difficulty_level: str
    instructor_name: str | None
    duration: str
    completed_lessons: int
    total_lessons: int
    progress_percentage: int
    is_completed: bool
    completed_at: datetime | None
    last_accessed_lesson_id: str | None
    last_accessed_lesson_title: str | None
    next_lesson_id: str | None
    next_lesson_title: str | None
    modules: list[CourseModuleResponse]


class LessonContentResponse(BaseModel):
    lesson_id: str
    title: str
    description: str | None
    lesson_type: LessonType
    duration_seconds: int | None
    content_url: str | None
    text_content: str | None
    original_file_name: str | None
    file_size: int | None
    mime_type: str | None
    watch_percentage: int = 0
    time_spent_seconds: int = 0
    is_completed: bool = False


class UpdateLessonProgressRequest(BaseModel):
    watch_percentage: int = Field(ge=0, le=100)
    time_spent_seconds: int = Field(default=0, ge=0)


class CompleteLessonResponse(BaseModel):
    message: str
    lesson_id: str
    course_id: str
    completed_lessons: int
    total_lessons: int
    progress_percentage: int
    next_lesson_id: str | None
    next_lesson_title: str | None
    is_course_completed: bool
    completed_at: datetime | None
