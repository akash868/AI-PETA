from datetime import datetime

from pydantic import BaseModel, ConfigDict


class OverdueAssessmentListItem(BaseModel):
    id: str
    title: str
    assessment_type: str
    subject_id: str
    course_id: str
    course_title: str | None = None
    subject_name: str | None = None
    due_date: datetime | None = None
    total_marks: float | None = None

    instructor_name: str | None = None
    overdue_days: int

    model_config = ConfigDict(from_attributes=True)


class OverdueAssessmentListResponse(BaseModel):
    total: int
    assessments: list[OverdueAssessmentListItem]


class OverdueQuestionOptionResponse(BaseModel):
    id: str
    option_text: str
    display_order: int
    is_correct: bool

    model_config = ConfigDict(from_attributes=True)


class OverdueQuestionResponse(BaseModel):
    id: str
    display_order: int
    question: str
    question_type: str | None = None
    marks: float
    options: list[OverdueQuestionOptionResponse]

    model_config = ConfigDict(from_attributes=True)


class OverdueAssessmentViewResponse(BaseModel):
    id: str
    title: str
    description: str | None = None
    instructions: str | None = None
    assessment_type: str
    evaluation_method: str
    subject_id: str
    course_id: str
    duration_minutes: int | None = None
    passing_score: float | None = None
    max_attempts: int | None = None
    due_date: datetime | None = None
    total_marks: float | None = None

    instructor_name: str | None = None
    overdue_days: int

    read_only: bool
    questions: list[OverdueQuestionResponse]

    model_config = ConfigDict(from_attributes=True)