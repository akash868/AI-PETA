
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class ParentReportSummaryResponse(BaseModel):
    student_id: str
    student_name: str
    available_reports: int
    latest_report_date: datetime | None = None
    teacher_feedback_count: int


class ParentStudentReportItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    report_type: str
    period_label: str | None = None
    period_start: date
    period_end: date
    generated_at: datetime | None = None
    status: str
    can_view: bool
    can_download: bool


class ParentStudentReportListResponse(BaseModel):
    student_id: str
    student_name: str
    total: int
    reports: list[ParentStudentReportItemResponse]


class ParentStudentReportDetailResponse(
    ParentStudentReportItemResponse
):
    file_name: str | None = None


class ParentTeacherFeedbackItemResponse(BaseModel):
    id: str
    source_type: str
    teacher_name: str | None = None
    subject_name: str | None = None
    feedback_text: str
    sentiment: str | None = None
    created_at: datetime


class ParentTeacherFeedbackListResponse(BaseModel):
    student_id: str
    student_name: str
    total: int
    feedbacks: list[ParentTeacherFeedbackItemResponse]


class ParentTeacherFeedbackDetailResponse(
    ParentTeacherFeedbackItemResponse
):
    pass
