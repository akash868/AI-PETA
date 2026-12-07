from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AssessmentQuestionResultResponse(BaseModel):
    """
    Result of auto-grading for a single Assessment question.
    """

    model_config = ConfigDict(from_attributes=True)

    question_id: str
    question: str
    topic_id: str
    question_type: str

    selected_option_id: str | None = None
    selected_option_ids: list[str] = Field(default_factory=list)

    is_correct: bool | None = None

    marks: float
    marks_obtained: float


class AssessmentTopicPerformanceResponse(BaseModel):
    """
    Topic-wise performance generated during auto-grading.
    """

    model_config = ConfigDict(from_attributes=True)

    topic_id: str

    question_count: int
    attempted_count: int
    correct_count: int

    total_marks: float
    marks_obtained: float

    performance_percentage: float
    accuracy_percentage: float | None = None
    time_spent_seconds: int | None = None


class AssessmentResultResponse(BaseModel):
    """
    Complete auto-grading result for a student Assessment attempt.
    """

    model_config = ConfigDict(from_attributes=True)

    submission_id: str

    total_marks: float
    marks_obtained: float
    percentage: float

    correct_answers: int
    incorrect_answers: int
    unanswered: int

    accuracy: float
    passed: bool

    time_taken_seconds: int | None = None
    feedback: str | None = None

    evaluated_at: datetime

    questions: list[AssessmentQuestionResultResponse]
    topic_performances: list[AssessmentTopicPerformanceResponse]