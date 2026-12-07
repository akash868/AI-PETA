from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class LearnerSubmissionResponse(BaseModel):
    submission_id: str
    student_name: str
    student_email: Optional[str] = None
    submitted_at: Optional[datetime] = None

    score_percentage: Optional[float] = None
    status: str


class AssessmentSubmissionsResponse(BaseModel):
    assessment_id: str
    assessment_title: str

    assessment_description: Optional[str] = None
    assessment_type: Optional[str] = None
    evaluation_method: Optional[str] = None

    total_submissions: int
    evaluated: int
    pending_review: int
    average_score: Optional[float] = None

    submissions: list[LearnerSubmissionResponse]


class EvaluationOptionResponse(BaseModel):
    option_id: str
    option_text: str

    is_correct: bool = False

    display_order: int


class EvaluationQuestionResponse(BaseModel):
    question_id: str
    question: str

    question_type: Optional[str] = None

    student_name: Optional[str] = None
    student_answer: Optional[str] = None

    sample_answer: Optional[str] = None

    marks: float
    marks_obtained: Optional[float] = None

    teacher_comment: Optional[str] = None

    display_order: int

    options: list[EvaluationOptionResponse] = Field(
        default_factory=list
    )


class SubmissionDetailResponse(BaseModel):
    submission_id: str

    student_name: str
    student_email: Optional[str] = None

    assessment_id: str
    assessment_title: str
    assessment_description: Optional[str] = None

    assessment_type: Optional[str] = None
    evaluation_method: Optional[str] = None

    passing_score: float

    objective_score: float = 0
    objective_max: float = 0

    descriptive_score: float = 0
    descriptive_max: float = 0

    total_marks: float
    marks_obtained: Optional[float] = None
    score_percentage: Optional[float] = None

    feedback: Optional[str] = None

    status: str

    result_status: Optional[str] = None

    questions: list[EvaluationQuestionResponse] = Field(
        default_factory=list
    )

class QuestionEvaluationRequest(BaseModel):
    marks_obtained: float = Field(
        ge=0,
        description="Marks awarded for this question",
    )

    teacher_comment: Optional[str] = Field(
        default=None,
        max_length=2000,
    )

    @field_validator("teacher_comment")
    @classmethod
    def validate_teacher_comment(
        cls,
        value: Optional[str],
    ) -> Optional[str]:

        if value is not None:
            value = value.strip()

            if not value:
                return None

        return value


class QuestionEvaluationResponse(BaseModel):
    message: str

    submission_id: str
    question_id: str

    marks_obtained: float
    max_marks: float

    teacher_comment: Optional[str] = None

class FinalEvaluationRequest(BaseModel):
    feedback: Optional[str] = Field(
        default=None,
        max_length=5000,
    )

    @field_validator("feedback")
    @classmethod
    def validate_feedback(
        cls,
        value: Optional[str],
    ) -> Optional[str]:

        if value is not None:
            value = value.strip()

            if not value:
                return None

        return value

class ManualEvaluationResponse(BaseModel):
    message: str

    submission_id: str

    marks_obtained: float
    total_marks: float

    score_percentage: float

    status: str

    feedback: Optional[str] = None