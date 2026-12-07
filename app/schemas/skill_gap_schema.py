from datetime import datetime
from pydantic import BaseModel, ConfigDict
from app.core.enums import SkillGapClassification

class SkillGapAnalyzeRequest(BaseModel):
    student_id: str

class SkillBreakdownItem(BaseModel):
    topic_id: str
    topic: str
    course_id: str
    course_title: str
    mastery_percent: float
    classification: SkillGapClassification

class SkillGapCourseOption(BaseModel):
    id: str
    title: str

class SkillGapAnalysisScreenResponse(BaseModel):
    report_id: str
    generated_at: datetime
    course_id: str | None = None
    courses: list[SkillGapCourseOption]
    overall_mastery_percent: float
    skill_gap_percent: float
    weak_topics: list[str]
    strong_topics: list[str]
    skill_breakdown: list[SkillBreakdownItem]

class ImprovementPlanItem(BaseModel):
    priority_rank: int
    topic: str
    topic_id: str
    mastery_percent: float
    reason: str
    estimated_hours: float

class ImprovementPlanScreenResponse(BaseModel):
    focus_areas: list[ImprovementPlanItem]

class MasteryProgressPoint(BaseModel):
    date: str 
    mastery_percent: float
    label: str 

class HistoryTopicMastery(BaseModel):
    topic: str
    mastery: float

class HistoryReportDetail(BaseModel):
    strong_topics: list[str]
    weak_topics: list[str]
    topics: list[HistoryTopicMastery]

class HistoryAnalysisItem(BaseModel):
    id: str
    date: str
    mastery_per: float
    gap: float
    report: HistoryReportDetail

class SkillGapHistoryScreenResponse(BaseModel):
    analyses: list[HistoryAnalysisItem]
    mastery_progress: list[MasteryProgressPoint]
