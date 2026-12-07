from datetime import datetime, date
from typing import Optional

from pydantic import BaseModel, ConfigDict


class StudentPerformanceProfile(BaseModel):
    id: str
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone_number: Optional[str] = None
    profile_image_url: Optional[str] = None
   
    enrollment_date: Optional[datetime] = None
    is_active: bool


class EnrolledClass(BaseModel):
    id: str
    name: str


class CompletionProgress(BaseModel):
    completed: int
    total: int
    percentage: float


class RecentAssessment(BaseModel):
    assessment_id: str
    assessment_name: str
    total_marks: float
    marks_obtained: Optional[float] = None
    status: str
    submitted_at: Optional[datetime] = None


class PerformanceCards(BaseModel):
    average_score: float
    attendance_percentage: float
    grade: str
    assignments_completed: int
    total_assignments: int
    assignment_completion_percentage: float
    enrolled_classes_count: int


class WeeklyScore(BaseModel):
    day: str
    percentage: float


class CoursePerformance(BaseModel):
    course_id: str
    course_name: str
    score_percentage: float


class PerformanceSummary(BaseModel):
    attendance_rate: float
    assignment_completion_percentage: float
    average_score: float


class StudentPerformanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student: StudentPerformanceProfile
    enrolled_classes: list[EnrolledClass]
    tests_completed: CompletionProgress
    lessons_completed: CompletionProgress
    recent_assessments: list[RecentAssessment]
    performance_cards: PerformanceCards
    weekly_score_progress: list[WeeklyScore]
    course_performance: list[CoursePerformance]
    performance_summary: PerformanceSummary