from pydantic import BaseModel, Field, field_validator, model_validator
from datetime import datetime
from app.models.assessment_model import AssessmentStatus
from app.models.assessment_question_model import AssessmentQuestionType, Difficulty


def _validate_answer_shape_for_type(payload) -> None:
    question_type = payload.question_type

    if question_type in (
        AssessmentQuestionType.MCQ,
        AssessmentQuestionType.MULTIPLE_ANSWER,
    ):
        if not payload.options or len(payload.options) < 2:
            raise ValueError(
                "MCQ and Multiple Answer questions need at least "
                "2 answer options."
            )

        correct_count = sum(
            1 for option in payload.options if option.is_correct
        )

        if question_type == AssessmentQuestionType.MCQ and correct_count != 1:
            raise ValueError(
                "MCQ questions must have exactly one correct answer."
            )

        if (
            question_type == AssessmentQuestionType.MULTIPLE_ANSWER
            and correct_count < 1
        ):
            raise ValueError(
                "Multiple Answer questions must have at least one "
                "correct answer."
            )

    elif question_type == AssessmentQuestionType.TRUE_FALSE:
        if payload.correct_answer is None:
            raise ValueError(
                "True/False questions must have a correct answer selected."
            )

        if payload.options:
            raise ValueError(
                "True/False questions do not take custom answer options."
            )

    elif question_type == AssessmentQuestionType.DESCRIPTIVE:
        if payload.options:
            raise ValueError(
                "Descriptive questions do not need answer options."
            )


class QuestionOptionInput(BaseModel):
    """One answer option supplied by the Teacher/Admin for MCQ / Multiple Answer."""

    option_text: str = Field(..., max_length=500)
    is_correct: bool = False

    @field_validator("option_text")
    @classmethod
    def option_text_not_empty(cls, value: str) -> str:
        cleaned_value = value.strip()

        if not cleaned_value:
            raise ValueError("Answer option text cannot be empty.")

        return cleaned_value


class QuestionOptionResponse(BaseModel):
    id: str
    option_text: str
    is_correct: bool
    display_order: int

    class Config:
        from_attributes = True


class AssessmentQuestionCreateRequest(BaseModel):
    question_type: AssessmentQuestionType
    question_text: str
    marks: float = Field(..., gt=0, le=100)
    difficulty: Difficulty
    topic_id:str

    options: list[QuestionOptionInput] | None = None
    correct_answer: bool | None = None
    sample_answer: str | None = Field(default=None, max_length=500)

    @field_validator("question_text")
    @classmethod
    def question_text_not_empty(cls, value: str) -> str:
        cleaned_value = value.strip()

        if not cleaned_value:
            raise ValueError("Question text cannot be empty.")

        return cleaned_value

    @model_validator(mode="after")
    def validate_answer_shape_for_type(self) -> "AssessmentQuestionCreateRequest":
        _validate_answer_shape_for_type(self)
        return self


class AssessmentQuestionUpdateRequest(BaseModel):
    question_type: AssessmentQuestionType
    question_text: str
    marks: float = Field(..., gt=0, le=100)
    difficulty: Difficulty
    topic_id: str
    options: list[QuestionOptionInput] | None = None
    correct_answer: bool | None = None
    sample_answer: str | None = Field(default=None, max_length=500)

    @field_validator("question_text")
    @classmethod
    def question_text_not_empty(cls, value: str) -> str:
        cleaned_value = value.strip()

        if not cleaned_value:
            raise ValueError("Question text cannot be empty.")

        return cleaned_value

    @model_validator(mode="after")
    def validate_answer_shape_for_type(self) -> "AssessmentQuestionUpdateRequest":
        _validate_answer_shape_for_type(self)
        return self


class AssessmentQuestionResponse(BaseModel):
    id: str
    assessment_id: str
    question_type: AssessmentQuestionType
    question: str
    difficulty: Difficulty
    topic_id: str
    topic_name: str | None = None
    marks: float
    sample_answer: str | None
    display_order: int
    options: list[QuestionOptionResponse] = []

    class Config:
        from_attributes = True


class AssessmentTotalsResponse(BaseModel):
    assessment_id: str
    total_questions: int
    total_marks: float


class AssessmentQuestionCreateResponse(AssessmentQuestionResponse):
    totals: AssessmentTotalsResponse


class AssessmentQuestionListResponse(BaseModel):
    assessment_id: str
    title: str
    assessment_type: str
    course_id: str
    subject_id: str
    course_name: str | None = None
    subject_name: str | None = None
    description: str | None = None
    difficulty: str | None = None
    evaluation_method: str | None = None
    duration_minutes: int | None
    passing_score: float | None
    max_attempts: int | None
    status: AssessmentStatus
    startDate: datetime | None
    due_date: datetime | None
    total_questions: int
    total_marks: float
    questions: list[AssessmentQuestionResponse]


class ReviewQuestionSummary(BaseModel):
    id: str
    question: str
    question_type: AssessmentQuestionType
    marks: float
    difficulty: Difficulty
    answer: str


class AssessmentReviewResponse(BaseModel):
    assessment_id: str
    title: str
    course: str | None = None
    assessment_type: str
    subject: str | None = None
    difficulty: Difficulty
    duration_minutes: int | None
    passing_score: float | None
    max_attempts: int | None
    due_date: datetime | None
    start_date: datetime | None
    evaluation_type: str | None = None
    shuffle_questions: bool = False
    shuffle_answers: bool = False
    status: AssessmentStatus
    total_questions: int
    total_marks: float
    questions: list[ReviewQuestionSummary]

class AssessmentStatusResponse(BaseModel):
    assessment_id: str
    status: AssessmentStatus
    total_questions: int
    total_marks: float
