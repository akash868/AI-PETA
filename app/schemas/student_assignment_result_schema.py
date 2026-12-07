from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AssignmentResultFeedbackResponse(BaseModel):
    feedback_text: str | None = None
    strengths: list[str] = []
    areas_to_improve: list[str] = []
    improvement_suggestions: list[str] = []


class AssignmentResultScoreResponse(BaseModel):
    total_marks: float | None = None
    marks_obtained: float | None = None
    percentage: float | None = None
    status: str
    evaluation_summary: str | None = None


class AssignmentResultResponse(BaseModel):
    submission_id: str
    assignment_id: str
    assignment_name: str
    submitted_at: datetime | None = None

    submitted_files: list[dict]

    result: AssignmentResultScoreResponse

    feedback: list[AssignmentResultFeedbackResponse] = []

    model_config = ConfigDict(from_attributes=True)