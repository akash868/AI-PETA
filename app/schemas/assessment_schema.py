from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.models.assessment_model import (
    AssessmentStatus,
    AssessmentType,
    EvaluationMethod,
)
from app.core.enums import AssessmentDifficultyLevel
from app.core.time import local_today


def _validate_due_after_start(
    start_date: datetime | None,
    due_date: datetime | None,
) -> None:
    if start_date and due_date and due_date < start_date:
        raise ValueError("Due date cannot be before the start date.")


def _validate_not_in_past(
    start_date: datetime | None,
    due_date: datetime | None,
) -> None:
    # Dates arrive as naive local dates from the form, so "today" must be read
    # in the app timezone. utcnow() here rejected a valid local today (and let
    # a stale one through) whenever the container's UTC date differed.
    today = local_today()

    if start_date and start_date.date() < today:
        raise ValueError("Start date cannot be in the past.")

    if due_date and due_date.date() < today:
        raise ValueError("Due date cannot be in the past.")


class AssessmentCreateRequest(BaseModel):
    course_id: str = Field(..., description="ID of the course")
    subject_id: str = Field(..., description="ID of the subject")

    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=500)

    assessment_type: AssessmentType
    evaluation_method: EvaluationMethod
    difficulty: AssessmentDifficultyLevel

    shuffle_questions: bool = False
    shuffle_answers: bool = False

    instructions: str | None = None

    duration_minutes: int | None = Field(
        default=None,
        gt=0,
        le=1440,
    )

    passing_score: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    max_attempts: int | None = Field(
        default=None,
        ge=1,
        le=5,
    )
    start_date: datetime | None = None
    due_date: datetime | None = None

    total_marks: float | None = Field(
        default=None,
        ge=0,
    )

    status: AssessmentStatus = AssessmentStatus.DRAFT

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Assessment title cannot be empty")

        return value

    @model_validator(mode="after")
    def validate_dates(self) -> "AssessmentCreateRequest":
        _validate_not_in_past(self.start_date, self.due_date)
        _validate_due_after_start(self.start_date, self.due_date)
        return self


class AssessmentUpdateRequest(BaseModel):
    course_id: str | None = Field(
        default=None,
        description="ID of the course",
    )

    subject_id: str | None = Field(
        default=None,
        description="ID of the subject",
    )

    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=255,
    )

    description: str | None = Field(default=None, max_length=500)

    assessment_type: AssessmentType | None = None

    evaluation_method: EvaluationMethod | None = None

    difficulty: AssessmentDifficultyLevel | None = None

    shuffle_questions: bool | None = None
    shuffle_answers: bool | None = None

    instructions: str | None = None

    duration_minutes: int | None = Field(
        default=None,
        gt=0,
        le=1440,
    )

    passing_score: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    max_attempts: int | None = Field(
        default=None,
        ge=1,
        le=5,
    )
    start_date: datetime | None = None
    due_date: datetime | None = None

    total_marks: float | None = Field(
        default=None,
        ge=0,
    )

    status: AssessmentStatus | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return value

        value = value.strip()

        if not value:
            raise ValueError("Assessment title cannot be empty")

        return value

    @model_validator(mode="after")
    def validate_dates(self) -> "AssessmentUpdateRequest":
        # An update must reject a past date for the same reason a create does:
        # otherwise a valid assessment can be edited into the past, which then
        # renders as overdue the moment it is saved.
        _validate_not_in_past(self.start_date, self.due_date)
        _validate_due_after_start(self.start_date, self.due_date)
        return self


class AssessmentCreateResponse(BaseModel):
    id: str
    course_id: str
    subject_id: str
    created_by: str

    title: str
    description: str | None

    assessment_type: AssessmentType
    evaluation_method: EvaluationMethod
    difficulty: AssessmentDifficultyLevel

    shuffle_questions: bool
    shuffle_answers: bool

    instructions: str | None

    duration_minutes: int | None
    passing_score: float | None
    max_attempts: int | None
    start_date: datetime | None
    due_date: datetime | None

    total_marks: float | None

    status: AssessmentStatus
    published_at: datetime | None

    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

    
class AssessmentListItemResponse(BaseModel): 
    id: str 
    title: str 
    assessment_type: AssessmentType 
    status: AssessmentStatus 
    submission_count: int = 0 
    pending_evaluation_count: int = 0 
    course_id: str
    subject_id: str
    course_name: str
    subject_name: str
    evaluation_method: EvaluationMethod
    difficulty: AssessmentDifficultyLevel

    duration_minutes: int | None
    passing_score: float | None
    max_attempts: int | None
    start_date: datetime | None
    due_date: datetime | None

    total_marks: float | None

    status: AssessmentStatus
    published_at: datetime | None
    total_learners: int = 0
    submitted_learners: int = 0
    total_questions: int = 0
    
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)
    
class AssessmentListResponse(BaseModel):
    total_assessments: int = 0
    total_submissions: int = 0
    pending_evaluation: int = 0
    assessments: list[AssessmentListItemResponse] = Field(default_factory=list)