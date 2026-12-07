from __future__ import annotations

from app.ml.assignment_evaluation.content_extractor import (
    AssignmentContentExtractor,
)
from app.ml.assignment_evaluation.evaluator import AssignmentRubricEvaluator
from app.ml.assignment_evaluation.schemas import (
    AssignmentEvaluationInput,
    EvaluationOutput,
)
from app.ml.assignment_evaluation.similarity import AssignmentSimilarityDetector


class AssignmentEvaluationEngine:
    def __init__(
        self,
        extractor: AssignmentContentExtractor | None = None,
        evaluator: AssignmentRubricEvaluator | None = None,
        similarity_detector: AssignmentSimilarityDetector | None = None,
    ) -> None:
        self.extractor = extractor or AssignmentContentExtractor()
        self.evaluator = evaluator or AssignmentRubricEvaluator()
        self.similarity_detector = (
            similarity_detector or AssignmentSimilarityDetector()
        )

    def evaluate(
        self,
        request: AssignmentEvaluationInput,
    ) -> EvaluationOutput:
        processed_content = self.extractor.process(
            student_comment=request.student_comment,
            attachments=request.attachments,
        )

        if not processed_content:
            processed_content = "[Empty submission]"

        if request.template_attachments and not request.template_content:
            request.template_content = self.extractor.process(
                student_comment=None,
                attachments=request.template_attachments,
            )

        evaluation = self.evaluator.evaluate(
            request=request,
            processed_content=processed_content,
        )
        # Every student edits the same template, so its text must not count
        # towards similarity between submissions.
        similarity = self.similarity_detector.compare(
            target_content=self._without_template(
                processed_content,
                request.template_content,
            ),
            peer_submissions=[
                (
                    submission_id,
                    student_id,
                    self._without_template(content, request.template_content),
                )
                for submission_id, student_id, content in request.peer_submissions
            ],
        )

        return EvaluationOutput(
            processed_content=processed_content,
            total_marks=float(evaluation["total_marks"]),
            marks_obtained=float(evaluation["marks_obtained"]),
            percentage=float(evaluation["percentage"]),
            summary=str(evaluation["summary"]),
            strengths=list(evaluation["strengths"]),
            weak_areas=list(evaluation["weak_areas"]),
            improvement_suggestions=list(
                evaluation["improvement_suggestions"]
            ),
            criteria_scores=list(evaluation["criteria_scores"]),
            incorrect_or_incomplete=list(
                evaluation["incorrect_or_incomplete"]
            ),
            similarity=similarity,
        )

    @staticmethod
    def _without_template(
        content: str,
        template_content: str,
    ) -> str:
        if not template_content:
            return content

        template_lines = {
            AssignmentRubricEvaluator.normalize_line(line)
            for line in template_content.splitlines()
        }
        return "\n".join(
            line
            for line in content.splitlines()
            if AssignmentRubricEvaluator.normalize_line(line)
            not in template_lines
        )
