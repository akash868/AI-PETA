from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class AssessmentListItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: str | None = None
    course_id: str
    course_title: str | None = None
    subject_id: str
    subject_name: str | None = None
    difficulty: str | None = None
    assessment_type: str | None = None
    duration_minutes: int | None = None
    total_marks: float
    passing_score: float | None = None
    max_attempts: int | None = None
    start_date: datetime | None = None
    due_date: datetime | None = None
    attempts_used: int = 0
    is_available: bool = True
    active_attempt_id: str | None = None
    latest_attempt_id: str | None = None
    latest_submission_status: str | None = None


class AssessmentDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: str | None = None
    instructions: str | None = None
    course_id: str
    course_title: str | None = None
    subject_id: str
    subject_name: str | None = None
    difficulty: str | None = None
    assessment_type: str | None = None
    duration_minutes: int | None = None
    total_marks: float
    passing_score: float | None = None
    max_attempts: int | None = None
    start_date: datetime | None = None
    due_date: datetime | None = None
    total_questions: int = 0
    attempts_used: int = 0
    can_start: bool = True
    active_attempt_id: str | None = None


class StartAttemptResponse(BaseModel):
    attempt_id: str
    assessment_id: str
    attempt_number: int
    status: str
    started_at: datetime
    expires_at: datetime | None = None
    duration_minutes: int | None = None
    remaining_seconds: int | None = None
    total_questions: int = 0


class AttemptDetailsResponse(BaseModel):
    attempt_id: str
    assessment_id: str
    assessment_title: str
    attempt_number: int
    status: str
    started_at: datetime | None = None
    expires_at: datetime | None = None
    remaining_seconds: int | None = None
    is_expired: bool = False
    total_questions: int = 0
    answered_questions: int = 0


class QuestionOptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    option_text: str
    display_order: int


class SavedAnswerResponse(BaseModel):
    selected_option_id: str | None = None
    selected_option_ids: list[str] | None = None
    answer_text: str | None = None
    is_answered: bool = False


class QuestionItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    display_order: int
    question_type: str | None = None
    difficulty: str | None = None
    marks: float
    question: str
    options: list[QuestionOptionResponse] = []
    saved_answer: SavedAnswerResponse | None = None
    is_answered: bool = False


class QuestionListResponse(BaseModel):
    attempt_id: str
    assessment_id: str
    status: str
    remaining_seconds: int | None = None
    total_questions: int
    questions: list[QuestionItemResponse]


class SaveAnswerRequest(BaseModel):
    selected_option_id: str | None = None
    selected_option_ids: list[str] | None = None
    answer_text: str | None = Field(default=None, max_length=500)
    time_taken_seconds: int | None = None


class SaveAnswerResponse(BaseModel):
    saved: bool = True
    server_timestamp: datetime
    message: str = "Answer saved successfully"


class ReviewQuestionStatus(BaseModel):
    question_id: str
    display_order: int
    question_type: str | None = None
    marks: float
    is_answered: bool
    status: str


class AttemptReviewResponse(BaseModel):
    attempt_id: str
    assessment_id: str
    assessment_title: str
    status: str
    remaining_seconds: int | None = None
    total_questions: int
    answered_count: int
    unanswered_count: int
    questions: list[ReviewQuestionStatus]


class SubmitAssessmentResponse(BaseModel):
    attempt_id: str
    assessment_id: str
    status: str
    submitted_at: datetime
    time_taken_seconds: int | None = None
    total_questions: int
    answered_questions: int
    message: str = "Assessment submitted successfully"
