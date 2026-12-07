from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict

class StudentLearningStatus(
    str,
    Enum,
):
    COMPLETED = "COMPLETED"
    IN_PROGRESS = "IN_PROGRESS"
    NOT_STARTED = "NOT_STARTED"
    DROPPED = "DROPPED"

class TeacherDashboardSummaryResponse(BaseModel):
    total_courses: int
    total_students: int
    completed_students: int
    average_progress: int
    completion_rate: int

    model_config = ConfigDict(from_attributes=True)


class TeacherCourseCardResponse(BaseModel):
    course_id: str
    title: str
    thumbnail_url: str | None
    difficulty_level: str
    total_students: int
    completed_students: int
    in_progress_students: int
    not_started_students: int
    dropped_students: int
    average_progress: int
    completion_rate: int

    model_config = ConfigDict(from_attributes=True)


class TeacherMyCoursesResponse(BaseModel):
    summary: TeacherDashboardSummaryResponse
    courses: list[TeacherCourseCardResponse]

    model_config = ConfigDict(from_attributes=True)


class ProgressDistributionResponse(BaseModel):
    progress_0_24: int
    progress_25_49: int
    progress_50_74: int
    progress_75_99: int
    progress_100: int

    model_config = ConfigDict(from_attributes=True)


class CourseAnalyticsResponse(BaseModel):
    course_id: str
    title: str
    description: str | None
    thumbnail_url: str | None
    difficulty_level: str
    last_updated: datetime

    total_students: int
    completed_students: int
    in_progress_students: int
    not_started_students: int
    dropped_students: int

    average_progress: int
    completion_rate: int

    progress_distribution: ProgressDistributionResponse

    model_config = ConfigDict(from_attributes=True)


class StudentProgressResponse(BaseModel):
    student_id: str
    registration_number: str
    student_name: str
    email: str | None

    status: StudentLearningStatus

    progress_percentage: int

    completed_lessons: int
    total_lessons: int

    grade: str

    total_time_spent_seconds: str

    enrolled_at: str | None

    last_accessed_at: str | None

    model_config = ConfigDict(from_attributes=True)


class CourseStudentsResponse(BaseModel):
    total_records: int
    page: int
    page_size: int
    total_pages: int
    students: list[StudentProgressResponse]


class LessonProgressResponse(BaseModel):
    lesson_id: str
    lesson_title: str
    is_completed: bool
    watch_percentage: int
    last_accessed_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class StudentCourseDetailsResponse(BaseModel):
    student_id: str
    registration_number: str
    student_name: str
    email: str | None

    progress_percentage: int

    grade: str

    total_time_spent_seconds: int

    status: StudentLearningStatus

    completed_lessons: int
    total_lessons: int

    enrolled_at: datetime | None

    last_accessed_at: datetime | None

    model_config = ConfigDict(from_attributes=True)