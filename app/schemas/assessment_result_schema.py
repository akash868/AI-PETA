"""Response shapes for student-facing Assessment evaluation and results."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.assessment_model import EvaluationMethod
from app.models.assessment_submission_model import AssessmentSubmissionStatus


class EvaluationStatusResponse(BaseModel):
    """Polled by the processing screen until the result is ready."""

    submission_id: str
    assessment_id: str
    assessment_title: str
    evaluation_method: EvaluationMethod
    status: AssessmentSubmissionStatus
    submitted_at: datetime | None = None
    graded_at: datetime | None = None
    total_questions: int
    answered_questions: int
    # True once an AssessmentResult exists.
    result_available: bool

    model_config = ConfigDict(from_attributes=True)


class QuestionTypeBreakdown(BaseModel):
    question_type: str
    total: int
    correct: int
    incorrect: int
    accuracy: float


class AssessmentResultResponse(BaseModel):
    submission_id: str
    assessment_id: str
    assessment_title: str
    course: str | None = None
    subject: str | None = None
    evaluation_method: EvaluationMethod
    total_questions: int
    answered_questions: int
    unanswered: int
    correct_answers: int
    incorrect_answers: int
    marks_obtained: float
    total_marks: float
    percentage: float
    accuracy: float
    passing_score: float | None = None
    passed: bool | None = None
    submitted_at: datetime | None = None
    evaluated_at: datetime
    breakdown: list[QuestionTypeBreakdown]

    model_config = ConfigDict(from_attributes=True)


class AnswerReviewItem(BaseModel):
    question_id: str
    display_order: int
    question: str
    question_type: str | None = None
    your_answer: list[str]
    correct_answer: list[str]
    is_correct: bool | None = None
    marks_obtained: float
    maximum_marks: float


class AnswerReviewResponse(BaseModel):
    submission_id: str
    assessment_title: str
    marks_obtained: float
    total_marks: float
    accuracy: float
    answers: list[AnswerReviewItem]
