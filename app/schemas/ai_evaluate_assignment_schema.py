from datetime import datetime, timezone
from typing import Optional, Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer


class AssignmentsDetails(BaseModel):
    submission_id: str | None = None
    student_id: str
    student_name: str
    class_name: str
    submitted_at: datetime | None = None
    files: list[str] = Field(default_factory=list)
    status: str
    reminded: bool = False
    reminded_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("reminded_at")
    def _reminded_at_as_utc(
        self,
        value: datetime | None,
    ) -> str | None:
        if value is None:
            return None

        # Reminder timestamps are stored as naive UTC. Include the offset so
        # browsers convert them to the teacher's local time.
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)

        return value.isoformat()

class SubmissionFilePreview(BaseModel):
    file_name: str
    file_url: str | None = None
    mime_type: str | None = None


class AssignmentSubmissionDetails(BaseModel):
    submission_id: str
    assignment_id: str
    assignment_title: str
    student_id: str
    student_name: str
    submitted_at: datetime | None = None
    files: list[str] = Field(default_factory=list)
    submitted_files: list[SubmissionFilePreview] = Field(default_factory=list)
    submission_status: str
    evaluation_id: str | None = None
    evaluation_status: str    

class AssignmentSubmissionSummary(BaseModel):
    total_students: int
    submitted_students: int
    not_submitted_students: int
    graded_students: int


class AssignmentSubmissionsPagination(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int


class AssignmentSubmissionsResponse(BaseModel):
    assignment_id: str
    assignment_title: str
    due_at: datetime | None = None
    class_names: list[str]
    summary: AssignmentSubmissionSummary
    submissions: list[AssignmentsDetails]
    pagination: AssignmentSubmissionsPagination


class SendFeedbackStudent(BaseModel):
    id: str
    name: str


class SendFeedbackAssignment(BaseModel):
    id: str
    title: str


class SendFeedbackScore(BaseModel):
    obtained: float
    maximum: float
    percentage: float


class SendFeedbackDetails(BaseModel):
    summary: str
    strengths: list[str]
    areas_to_improve: list[str]
    improvement_suggestions: list[str]


class SendFeedbackResponse(BaseModel):
    success: bool
    message: str

    evaluation_id: str

    student: SendFeedbackStudent

    assignment: SendFeedbackAssignment

    score: SendFeedbackScore

    feedback: SendFeedbackDetails

    channels: list[str]

    sent_at: datetime | None = None

    notification_id: str | None = None


class QuestionAnalysis(BaseModel):
    question: str
    status: Literal["CORRECT", "INCORRECT", "NOT_ANSWERED"]
    marks: float
    max_marks: float
    student_answer: str
    correct_answer: Optional[str] = None
    ai_feedback: str


class DetailedFeedbackDetails(BaseModel):
    feedback_text: str
    strengths: list[str]
    areas_to_improve: list[str]
    improvement_suggestions: list[str]


class DetailedFeedbackResponse(BaseModel):
    evaluation_id: str
    student: dict
    assignment: dict
    overall_score: dict
    evaluation_status: str
    feedback_sent_at: datetime | None = None
    summary: str
    feedback: DetailedFeedbackDetails
    question_analysis: list[QuestionAnalysis]
    key_areas_to_improve: list[str]
    recommended_actions: list[str]


class EvaluationFeedbackUpdateRequest(BaseModel):
    summary: str = Field(min_length=1, max_length=5000)
    strengths: list[str] = []
    areas_to_improve: list[str] = []
    improvement_suggestions: list[str] = []


class TeacherReviewResponse(BaseModel):
    evaluation_id: str
    student: dict
    assignment: dict
    submission: dict
    ai_result: dict
    teacher_review: dict


class TeacherReviewUpdateRequest(BaseModel):
    teacher_marks: Optional[float] = Field(
        default=None,
        ge=0,
    )

    teacher_comments: Optional[str] = None

    action: Optional[Literal["APPROVE", "MODIFY"]] = None


class TeacherReviewUpdateResponse(BaseModel):
    success: bool
    message: str
    evaluation_id: str
    teacher_review: dict


class EvaluationScoreResponse(BaseModel):
    obtained: float
    maximum: float
    percentage: float


class EvaluationFeedbackResponse(BaseModel):
    summary: str
    strengths: list[str]
    areas_to_improve: list[str]
    improvement_suggestions: list[str]


class SimilarityCheckResponse(BaseModel):
    highest_similarity_percentage: float
    threshold_percentage: float
    is_flagged: bool
    matches_count: int


class AssignmentEvaluationRunResponse(BaseModel):
    success: bool
    message: str
    evaluation_id: str
    submission_id: str
    assignment_id: str
    score: EvaluationScoreResponse
    feedback: EvaluationFeedbackResponse
    similarity: SimilarityCheckResponse
    teacher_review_required: bool
