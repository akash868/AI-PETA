from datetime import datetime

from pydantic import BaseModel,Field
from app.models.assessment_question_model import AssessmentQuestionType
from app.models.assessment_model import AssessmentType

class FailedAssessmentDetailResponse(BaseModel):
    attempt_id: str
    assessment_id: str
    assessment_name: str
    course_name: str
    subject_name: str

    due_date: datetime | None = None
    type: AssessmentType

    status: str
    description: str | None = None

    grade: str
    score: float
    total_marks: float

    passing_percentage: float | None = None

    total_attempts: int | None = None
    attempts_used: int
    # Drives the Reattempt button on the failed-Assessment screen: the client
    # must not start the next attempt until the learner asks for it.
    reattempt_available: bool = True
    instructor_name: str
    submitted_at: datetime | None = None
    instructor_feedback: str | None = None
    time_taken_seconds: int | None = None
    correct_questions: int | None = None
    total_questions: int | None = None

class CompletedAssessmentResponse(BaseModel):
    attempt_id: str
    assessment_id: str
    assessment_name: str
    course_name: str
    subject_name: str
    due_date: datetime | None = None
    type: AssessmentType
    score: float
    total_marks: float
    percentage: float
    grade: str
    passed: bool
    status: str
    reattempt_available: bool = False
    instructor_name: str
    submitted_at: datetime | None = None
class CompletedAssessmentsResponse(BaseModel):
    assessments: list[CompletedAssessmentResponse]

class AssessmentDashboardResponse(BaseModel):
    pending_count: int
    overdue_count: int
    completed_count: int

class CompletedAssessmentOptionResponse(BaseModel):
    option_id: str
    option_text: str
    is_correct: bool
    is_selected: bool

class CompletedAssessmentQuestionResponse(BaseModel):
    question_id: str
    question: str
    question_type: AssessmentQuestionType  | None = None
    marks: float
    marks_obtained: float
    options: list[CompletedAssessmentOptionResponse] = Field(default_factory=list)
    selected_answers: list[str] = Field(default_factory=list)
    correct_answers: list[str] = Field(default_factory=list)
    answer_text: str | None = None
    is_correct: bool | None = None
    teacher_comment: str | None = None


class CompletedAssessmentDetailResponse(BaseModel):
    attempt_id: str
    assessment_id: str
    assessment_name: str
    course_name: str
    subject_name: str

    due_date: datetime | None = None
    type: AssessmentType

    score: float
    total_marks: float
    percentage: float
    grade: str
    passed: bool

    time_taken_seconds: int | None = None

    correct_questions: int | None = None
    total_questions: int | None = None
    question_percentage: float | None = None
    instructor_feedback: str | None = None

    questions: list[CompletedAssessmentQuestionResponse]
    instructor_name: str
    submitted_at: datetime | None = None
    passing_percentage: float | None = None

class CompletedExamQuestionResponse(BaseModel):
    question_id: str
    question: str
    question_type: AssessmentQuestionType  | None = None
    marks: float
    marks_obtained: float
    answer_text: str | None = None
    teacher_comment: str | None = None

class CompletedExamAssessmentDetailResponse(BaseModel):
    attempt_id: str
    assessment_id: str
    assessment_name: str
    course_name: str
    subject_name: str

    due_date: datetime | None = None
    type: AssessmentType

    score: float
    total_marks: float
    percentage: float
    grade: str
    passed: bool

    time_taken_seconds: int | None = None
    correct_questions: int | None = None
    total_questions: int | None = None
    question_percentage: float | None = None

    instructor_feedback: str | None = None

    questions: list[CompletedExamQuestionResponse]
    instructor_name: str
    submitted_at: datetime | None = None
    passing_percentage: float | None = None