from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class AnalyticsClassOption(BaseModel):
   
    id: str
    name: str

    model_config = ConfigDict(from_attributes=True)


class CompletionCount(BaseModel):
   
    completed: int
    total: int


class StudentAnalyticsRow(BaseModel):
    student_id: str
    name: str
    email: Optional[str] = None
    phone_number: Optional[str] = None
    classes: List[str]  
    avg_score: Optional[float] = None  
    tests_completed: CompletionCount
    lessons_completed: CompletionCount
    attendance: float 
    assignments: CompletionCount
    status: str  


class StudentAnalyticsSummary(BaseModel):
    total_students: int
    active: int
    at_risk: int
    in_active: Optional[int] = None
    avg_score: Optional[float] = None


class StudentAnalyticsResponse(BaseModel):
    class_id: str
    class_name: str
    summary: StudentAnalyticsSummary
    students: List[StudentAnalyticsRow]


class AnalyticsClassListResponse(BaseModel):
    classes: List[AnalyticsClassOption]


class RemoveStudentResponse(BaseModel):
   
    message: str
    class_id: str
    student_id: str

class RecentAssessment(BaseModel):
    title: str
    total_marks: Optional[float] = None
    marks_obtained: Optional[float] = None  # None until graded
    status: str


class DailyScore(BaseModel):
    date: date
    score: Optional[float] = None  # None on days with no graded work


class SubjectScore(BaseModel):
    subject: str
    score: float


class StudentProfileResponse(BaseModel):
    student_id: str
    name: str
    email: Optional[str] = None
    phone_number: Optional[str] = None
    profile_image_url: Optional[str] = None
    class_id: str
    class_name: str
    enrolled_at: Optional[datetime] = None
    metrics: StudentAnalyticsRow
    recent_assessments: List[RecentAssessment]
    weekly_scores: List[DailyScore]
    subject_performance: List[SubjectScore]
