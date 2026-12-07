from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class AttachmentContent:
    file_name: str
    mime_type: str | None = None
    file_bytes: bytes | None = None
    extracted_text: str = ""


@dataclass(slots=True)
class RubricCriterion:
    name: str
    description: str
    max_score: float


@dataclass(slots=True)
class CriterionEvaluation:
    criterion_name: str
    score_awarded: float
    max_score: float
    feedback: str
    student_answer: str = ""
    correct_answer: str | None = None


@dataclass(slots=True)
class SimilarityMatch:
    submission_id: str
    student_id: str
    similarity_percentage: float
    overlap_summary: str


@dataclass(slots=True)
class SimilarityOutput:
    highest_similarity_percentage: float = 0.0
    threshold_percentage: float = 75.0
    is_flagged: bool = False
    matches: list[SimilarityMatch] = field(default_factory=list)


@dataclass(slots=True)
class AssignmentEvaluationInput:
    assignment_id: str
    title: str
    description: str
    instructions: str
    submission_id: str
    student_id: str
    student_comment: str | None = None
    attachments: list[AttachmentContent] = field(default_factory=list)
    max_score: float = 100.0
    rubric: list[RubricCriterion] = field(default_factory=list)
    peer_submissions: list[tuple[str, str, str]] = field(default_factory=list)
    # The teacher's published question document (PDF/DOCX). Students attach
    # the same file with their answers filled in.
    template_attachments: list[AttachmentContent] = field(default_factory=list)
    template_content: str = ""


@dataclass(slots=True)
class EvaluationOutput:
    processed_content: str
    total_marks: float
    marks_obtained: float
    percentage: float
    summary: str
    strengths: list[str]
    weak_areas: list[str]
    improvement_suggestions: list[str]
    criteria_scores: list[CriterionEvaluation]
    incorrect_or_incomplete: list[dict[str, str]]
    similarity: SimilarityOutput
