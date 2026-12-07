from __future__ import annotations

import json
import logging
import re
import time
from difflib import SequenceMatcher
from typing import Any

from app.core.config import settings
from app.ml.assignment_evaluation.schemas import (
    AssignmentEvaluationInput,
    CriterionEvaluation,
    RubricCriterion,
)

_EXPLICIT_QUESTION = re.compile(
    r"^\s*(?:q(?:uestion)?\s*)(\d{1,2})[\).:\-]?\s*(.*)$",
    re.IGNORECASE,
)
_NUMERIC_QUESTION = re.compile(
    r"^\s*(\d{1,2})[\).:\-]\s+(.+)$",
    re.IGNORECASE,
)
_ANSWER_LABEL = re.compile(
    r"^(?:answer|student\s*answer|ans)\b\s*[:\-]?\s*(.*)$",
    re.IGNORECASE,
)
# Strict "Answer:" label that starts an answer; unlike _ANSWER_LABEL it
# does not match prose such as "Answer all questions".
_ANSWER_START = re.compile(
    r"^(?:answer|student\s*answer|ans)\s*(?:[:\-]|$)",
    re.IGNORECASE,
)
_QUESTION_MARKS = re.compile(
    r"\[\s*\d+(?:\.\d+)?\s*(?:marks?|pts?|points?)\s*\]",
    re.IGNORECASE,
)
NOT_ANSWERED_FEEDBACK = (
    "Not Answered. No answer was submitted for this question, so it was "
    "awarded 0 marks."
)
_HAS_ANSWER_CONTENT = re.compile(r"[^\W_]")

logger = logging.getLogger(__name__)


class AIEvaluationUnavailable(RuntimeError):
    """Gemini is configured but could not grade the submission."""


def _gemini_unavailable_message(exc: Exception) -> str:
    message = str(exc)
    normalized = message.lower()

    if "resource_exhausted" in normalized or "quota" in normalized:
        return (
            "AI evaluation quota is exhausted for the configured Gemini "
            "model. Please try again later or increase the Gemini API quota."
        )

    if "api key" in normalized or "permission_denied" in normalized:
        return (
            "AI evaluation is not available because the Gemini API key is "
            "invalid or does not have access to the configured model."
        )

    if (
        "not_found" in normalized
        or "model" in normalized
        and "not found" in normalized
    ):
        return (
            "AI evaluation is not available because the configured Gemini "
            "model could not be found."
        )

    return (
        "AI evaluation is temporarily unavailable. "
        "Please try again later."
    )


class AssignmentRubricEvaluator:
    def evaluate(
        self,
        request: AssignmentEvaluationInput,
        processed_content: str,
    ) -> dict[str, Any]:
        try:
            llm_result = self._evaluate_with_gemini(
                request,
                processed_content,
            )
        except AIEvaluationUnavailable:
            logger.warning(
                "Gemini assignment evaluation unavailable; using local fallback.",
                exc_info=True,
            )
            llm_result = None

        if llm_result:
            return llm_result

        return self._evaluate_with_heuristics(request, processed_content)

    def default_rubric(
        self,
        max_score: float,
    ) -> list[RubricCriterion]:
        return [
            RubricCriterion(
                name="Requirement Completeness",
                description=(
                    "Covers the assignment prompt, instructions, and "
                    "required deliverables."
                ),
                max_score=round(max_score * 0.4, 2),
            ),
            RubricCriterion(
                name="Accuracy and Understanding",
                description=(
                    "Uses correct concepts, reasoning, calculations, "
                    "and factual details."
                ),
                max_score=round(max_score * 0.4, 2),
            ),
            RubricCriterion(
                name="Clarity and Organization",
                description=(
                    "Presents ideas clearly with readable structure, "
                    "examples, and support."
                ),
                max_score=round(max_score * 0.2, 2),
            ),
        ]

    def _evaluate_with_heuristics(
        self,
        request: AssignmentEvaluationInput,
        processed_content: str,
    ) -> dict[str, Any]:
        effective_max_score = (
            self._extract_declared_total_marks(processed_content)
            or request.max_score
        )
        rubric = request.rubric or self.default_rubric(
            effective_max_score
        )
        words = re.findall(r"\w+", processed_content)
        word_count = len(words)
        content_lower = processed_content.lower()
        extraction_problem = self._has_extraction_problem(
            processed_content
        )
        meaningful_text = self._meaningful_submission_text(
            processed_content
        )
        meaningful_word_count = len(re.findall(r"\w+", meaningful_text))
        instruction_terms = self._important_terms(
            request.title,
            request.description,
            request.instructions,
        )
        covered_terms = [
            term
            for term in instruction_terms
            if term in content_lower
        ]
        coverage_ratio = (
            len(covered_terms) / len(instruction_terms)
            if instruction_terms
            else 0.6
        )

        criteria_scores: list[CriterionEvaluation] = []
        awarded_total = 0.0

        if extraction_problem and meaningful_word_count < 20:
            return self._non_evaluable_pdf_result(
                request=request,
                rubric=rubric,
                total_marks=effective_max_score,
            )

        question_answers = self.question_answers_for(
            request,
            processed_content,
        )

        if question_answers:
            return self._evaluate_question_answers(
                request=request,
                question_answers=question_answers,
                extraction_problem=extraction_problem,
                total_marks=self.declared_total_marks(
                    request,
                    processed_content,
                ),
            )

        for criterion in rubric:
            length_score = self._length_score(word_count)
            criterion_name = criterion.name.lower()

            if "complete" in criterion_name or "requirement" in criterion_name:
                quality = (length_score * 0.45) + (coverage_ratio * 0.55)
            elif "accuracy" in criterion_name or "understanding" in criterion_name:
                quality = (length_score * 0.55) + (coverage_ratio * 0.45)
            else:
                quality = self._structure_score(processed_content, word_count)

            score = round(criterion.max_score * max(0.15, min(quality, 0.95)), 2)
            awarded_total += score
            criteria_scores.append(
                CriterionEvaluation(
                    criterion_name=criterion.name,
                    score_awarded=score,
                    max_score=criterion.max_score,
                    feedback=self._criterion_feedback(
                        criterion.name,
                        quality,
                        word_count,
                        extraction_problem,
                    ),
                )
            )

        awarded_total = min(round(awarded_total, 2), effective_max_score)
        percentage = (
            round((awarded_total / effective_max_score) * 100, 2)
            if effective_max_score > 0
            else 0.0
        )

        incorrect_or_incomplete: list[dict[str, str]] = []
        weak_areas: list[str] = []
        suggestions: list[str] = []

        if word_count < 50:
            incorrect_or_incomplete.append(
                {
                    "question_or_section": "Overall response",
                    "issue_type": "INCOMPLETE",
                    "explanation": (
                        "The submission is too brief to demonstrate full "
                        "coverage of the assignment requirements."
                    ),
                }
            )
            weak_areas.append("Developing complete, well-supported answers")
            suggestions.append(
                "Add examples, reasoning steps, and direct references to each assignment requirement."
            )

        if extraction_problem:
            incorrect_or_incomplete.append(
                {
                    "question_or_section": "Submitted PDF",
                    "issue_type": "UNREADABLE_ATTACHMENT",
                    "explanation": (
                        "One or more submitted files could not be converted "
                        "to text, so the AI could only evaluate the "
                        "extractable parts of the submission."
                    ),
                }
            )
            weak_areas.append("Readable PDF submission")
            suggestions.append(
                "Upload a text-based PDF or DOCX, or add the answer text in the submission comment."
            )

        missing_terms = [
            term
            for term in instruction_terms
            if term not in covered_terms
        ][:5]

        if missing_terms:
            weak_areas.append("Requirement coverage")
            suggestions.append(
                "Review and address these assignment terms explicitly: "
                + ", ".join(missing_terms)
                + "."
            )

        if not suggestions:
            suggestions.append(
                "Strengthen the answer by connecting each claim to evidence, examples, or calculations."
            )

        suggestions.append(
            "Compare the final draft against the rubric before resubmitting."
        )

        strengths = [
            f"Shows strength in {item.criterion_name.lower()}."
            for item in criteria_scores
            if item.max_score and item.score_awarded / item.max_score >= 0.75
        ]

        if not strengths:
            strengths = [
                "Submission was received and contains evaluable work."
            ]

        summary = (
            f"The submission scored {awarded_total:g}/{effective_max_score:g} "
            f"({percentage:g}%). "
        )

        if percentage >= 75:
            summary += (
                "It demonstrates solid alignment with the requirements, "
                "with room to refine detail and evidence."
            )
        elif percentage >= 50:
            summary += (
                "It shows a partial understanding, but needs deeper "
                "coverage of the assignment requirements."
            )
        else:
            summary += (
                "It needs significant expansion and closer alignment with "
                "the instructions before it can meet expectations."
            )

        return {
            "marks_obtained": awarded_total,
            "total_marks": effective_max_score,
            "percentage": percentage,
            "summary": summary,
            "strengths": strengths,
            "weak_areas": list(dict.fromkeys(weak_areas)),
            "improvement_suggestions": list(dict.fromkeys(suggestions)),
            "criteria_scores": criteria_scores,
            "incorrect_or_incomplete": incorrect_or_incomplete,
        }

    def _evaluate_with_gemini(
        self,
        request: AssignmentEvaluationInput,
        processed_content: str,
    ) -> dict[str, Any] | None:
        api_key = settings.GEMINI_API_KEY

        if not api_key:
            return None

        try:
            from google import genai
            from google.genai import types
        except ImportError:
            return None

        question_answers = self.question_answers_for(
            request,
            processed_content,
        )
        baseline: dict[str, Any] | None = None

        if question_answers:
            baseline = self._evaluate_question_answers(
                request=request,
                question_answers=question_answers,
                extraction_problem=self._has_extraction_problem(
                    processed_content
                ),
                total_marks=self.declared_total_marks(
                    request,
                    processed_content,
                ),
            )
            prompt = self._question_answer_prompt(request, baseline)
        else:
            prompt = self._rubric_prompt(request, processed_content)

        try:
            client = genai.Client(
                api_key=api_key,
                # The SDK default is no timeout; long prompts with thinking
                # can take a while, but never hold a worker forever. ms.
                http_options=types.HttpOptions(timeout=120_000),
            )
            response = self._generate_with_retry(
                client,
                model=settings.GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.2,
                    response_mime_type="application/json",
                    # Thinking tokens count against this limit on 2.5
                    # models; a low cap truncates the JSON.
                    max_output_tokens=8192,
                ),
            )

            if not response.text:
                raise ValueError("Gemini returned an empty response.")

            data = json.loads(response.text)

            if baseline is not None:
                return self._merge_llm_question_scores(data, baseline)

            effective_max_score = (
                self._extract_declared_total_marks(processed_content)
                or request.max_score
            )
            rubric = request.rubric or self.default_rubric(
                effective_max_score
            )
            return self._normalize_llm_output(data, request, rubric)
        except Exception as exc:
            # Keep the original reason available to callers that want to
            # surface it; evaluate() can still fall back to local grading.
            logger.exception("Gemini assignment evaluation failed")
            raise AIEvaluationUnavailable(
                _gemini_unavailable_message(exc)
            ) from exc

    @staticmethod
    def _generate_with_retry(client, attempts: int = 3, **kwargs):
        """Retry Gemini's transient overload/rate-limit errors.

        Without this a single 503 drops the whole evaluation to keyword
        heuristics, which grade far less accurately.
        """
        from google.genai import errors

        for attempt in range(attempts):
            try:
                return client.models.generate_content(**kwargs)
            except errors.APIError as exc:
                if (
                    exc.code not in (429, 500, 502, 503, 504)
                    or attempt == attempts - 1
                ):
                    raise
                time.sleep(2 ** attempt * 2)

    def _question_answer_prompt(
        self,
        request: AssignmentEvaluationInput,
        baseline: dict[str, Any],
    ) -> str:
        question_blocks = "\n\n".join(
            f"Question {index} (max {item.max_score:g} marks):\n"
            f"{item.criterion_name}\n"
            f"Student answer:\n{item.student_answer[:3000] or '[NOT ANSWERED]'}"
            for index, item in enumerate(
                baseline["criteria_scores"],
                start=1,
            )
        )

        return (
            "You are grading a student's assignment question by question. "
            "Rules:\n"
            "1. Evaluate each question independently.\n"
            "2. If the student answer is [NOT ANSWERED], blank or only "
            "whitespace, award exactly 0, start the feedback with 'Not "
            "Answered', and never infer or write an answer on the "
            "student's behalf.\n"
            "3. Otherwise compare the student's answer with the correct "
            "answer to that exact question and award between 0 and that "
            "question's max marks for correctness, completeness and "
            "relevance. Partial credit in steps of 0.5 is allowed; never "
            "exceed the max marks. Do not credit content from other "
            "answers or from the assignment description; an off-topic "
            "answer gets 0.\n"
            "4. Never lower an answered question's marks because another "
            "question was left unanswered.\n"
            "Return only JSON with this shape: "
            '{"questions": [{"question_number": <int>, '
            '"score_awarded": <number>, "correct_answer": "<concise '
            'model answer>", "feedback": "<what is correct, what is wrong '
            'or missing>"}], "summary": "<2-3 sentences of overall '
            'feedback; do not state the total score>", "strengths": '
            '[<string>], "weak_areas": [<string>], '
            '"improvement_suggestions": [<string>]}. '
            "Include exactly one entry per question, in order.\n\n"
            f"Assignment: {request.title}\n"
            f"Description: {request.description}\n"
            f"Instructions: {request.instructions}\n\n"
            f"{question_blocks}"
        )

    def _merge_llm_question_scores(
        self,
        data: dict[str, Any],
        baseline: dict[str, Any],
    ) -> dict[str, Any]:
        """Overlay LLM grades onto the parsed questions.

        Question text, answers and max marks always come from the parsed
        submission; the LLM only supplies scores and feedback. Questions
        the LLM skipped keep their heuristic score.
        """
        llm_items: dict[int, dict[str, Any]] = {}

        for position, item in enumerate(
            data.get("questions") or data.get("criteria_scores") or [],
            start=1,
        ):
            if not isinstance(item, dict):
                continue

            try:
                index = int(item.get("question_number") or position)
            except (TypeError, ValueError):
                index = position

            llm_items.setdefault(index, item)

        criteria_scores: list[CriterionEvaluation] = []
        incorrect_or_incomplete: list[dict[str, str]] = []

        for index, base in enumerate(baseline["criteria_scores"], start=1):
            item = llm_items.get(index)
            criterion = base

            # Unanswered questions stay at 0 whatever the LLM returns.
            if item is not None and not self.is_unanswered(
                base.student_answer
            ):
                try:
                    raw_score = float(
                        item.get("score_awarded")
                        or item.get("marks_obtained")
                        or 0
                    )
                except (TypeError, ValueError):
                    raw_score = base.score_awarded

                criterion = CriterionEvaluation(
                    criterion_name=base.criterion_name,
                    score_awarded=round(
                        max(0.0, min(raw_score, base.max_score)),
                        2,
                    ),
                    max_score=base.max_score,
                    feedback=str(item.get("feedback") or base.feedback),
                    student_answer=base.student_answer,
                    correct_answer=(
                        str(item.get("correct_answer"))
                        if item.get("correct_answer")
                        else None
                    ),
                )

            criteria_scores.append(criterion)

            if (
                criterion.max_score > 0
                and criterion.score_awarded / criterion.max_score < 0.5
            ):
                incorrect_or_incomplete.append(
                    {
                        "question_or_section": criterion.criterion_name,
                        "issue_type": (
                            "NOT_ANSWERED"
                            if self.is_unanswered(criterion.student_answer)
                            else "INCORRECT"
                        ),
                        "explanation": criterion.feedback,
                    }
                )

        total_marks = baseline["total_marks"]
        marks_obtained = min(
            round(sum(item.score_awarded for item in criteria_scores), 2),
            total_marks,
        )
        percentage = (
            round((marks_obtained / total_marks) * 100, 2)
            if total_marks > 0
            else 0.0
        )
        llm_summary = str(data.get("summary") or "").strip()

        return {
            "marks_obtained": marks_obtained,
            "total_marks": total_marks,
            "percentage": percentage,
            "summary": (
                f"The submission scored {marks_obtained:g}/{total_marks:g} "
                f"({percentage:g}%) across {len(criteria_scores)} "
                f"question(s). {llm_summary}"
            ).strip(),
            "strengths": (
                self._string_list(data.get("strengths"))
                or baseline["strengths"]
            ),
            "weak_areas": (
                self._string_list(data.get("weak_areas"))
                or baseline["weak_areas"]
            ),
            "improvement_suggestions": (
                self._string_list(data.get("improvement_suggestions"))
                or baseline["improvement_suggestions"]
            ),
            "criteria_scores": criteria_scores,
            "incorrect_or_incomplete": incorrect_or_incomplete,
        }

    def _rubric_prompt(
        self,
        request: AssignmentEvaluationInput,
        processed_content: str,
    ) -> str:
        effective_max_score = (
            self._extract_declared_total_marks(processed_content)
            or request.max_score
        )
        rubric = request.rubric or self.default_rubric(
            effective_max_score
        )
        rubric_text = "\n".join(
            f"- {item.name} ({item.max_score:g} marks): {item.description}"
            for item in rubric
        )
        return (
            "Evaluate the student submission against the assignment and "
            "rubric. Return only JSON with keys: marks_obtained, "
            "total_marks, percentage, summary, strengths, weak_areas, "
            "improvement_suggestions, criteria_scores, "
            "incorrect_or_incomplete. Use the extracted submission text "
            "as the source of truth. If the submitted PDF contains "
            "question-and-answer blocks such as "
            "'1. What is Python? [5 Marks]' followed by 'Answer:', "
            "preserve the exact question text including the mark bracket, "
            "evaluate only text after the Answer label, and put one item per question in "
            "criteria_scores with criterion_name, student_answer, "
            "correct_answer if available, score_awarded, max_score, and "
            "detailed feedback. Ignore cover pages, student details, due "
            "dates, total marks, and instructions unless they are part of "
            "a student's answer. If the submission contains a PDF "
            "extraction warning and no readable answer text, do not infer "
            "the student's answer from the filename or assignment prompt; "
            "mark the affected work incomplete and explain that OCR or a "
            "text-based PDF is needed. Evaluate each question "
            "independently. A question with a blank or missing answer "
            "gets exactly 0 marks, an empty student_answer and feedback "
            "starting with 'Not Answered'; never infer an answer for the "
            "student, and never lower an answered question's marks "
            "because another question was unanswered. Award partial "
            "marks for partially correct answers, never more than a "
            "question's max_score. marks_obtained must equal the sum of "
            "the score_awarded values.\n\n"
            f"Assignment: {request.title}\n"
            f"Description: {request.description}\n"
            f"Instructions: {request.instructions}\n"
            f"Total marks: {effective_max_score:g}\n"
            f"Rubric:\n{rubric_text}\n\n"
            f"Submission:\n{processed_content[:16000]}"
        )

    def _normalize_llm_output(
        self,
        data: dict[str, Any],
        request: AssignmentEvaluationInput,
        rubric: list[RubricCriterion],
    ) -> dict[str, Any]:
        criteria_scores = []

        for index, item in enumerate(data.get("criteria_scores", [])):
            fallback = rubric[min(index, len(rubric) - 1)]
            max_score = float(
                item.get("max_score")
                or item.get("total_marks")
                or fallback.max_score
            )
            student_answer = str(
                item.get("student_answer") or item.get("answer") or ""
            )
            score_awarded = max(
                0.0,
                min(
                    float(
                        item.get("score_awarded")
                        or item.get("marks_obtained")
                        or 0
                    ),
                    max_score,
                ),
            )
            feedback = str(
                item.get("criterion_feedback") or item.get("feedback") or ""
            )

            # Question items carry the student's answer; a blank one is
            # Not Answered and scores 0 whatever the LLM awarded.
            if (
                "student_answer" in item or "answer" in item
            ) and self.is_unanswered(student_answer):
                student_answer = ""
                score_awarded = 0.0
                feedback = NOT_ANSWERED_FEEDBACK

            criteria_scores.append(
                CriterionEvaluation(
                    criterion_name=str(
                        item.get("criterion_name") or fallback.name
                    ),
                    score_awarded=round(score_awarded, 2),
                    max_score=max_score,
                    feedback=feedback,
                    student_answer=student_answer,
                    correct_answer=(
                        str(
                            item.get("correct_answer")
                            or item.get("expected_answer")
                        )
                        if item.get("correct_answer")
                        or item.get("expected_answer")
                        else None
                    ),
                )
            )

        if not criteria_scores:
            criteria_scores = [
                CriterionEvaluation(
                    criterion_name=item.name,
                    score_awarded=0,
                    max_score=item.max_score,
                    feedback="No criterion-level feedback was returned.",
                )
                for item in rubric
            ]

        # Totals always derive from the per-question scores, never from the
        # LLM's own (possibly inconsistent) totals.
        marks_obtained = round(
            sum(item.score_awarded for item in criteria_scores),
            2,
        )
        total_marks = round(
            sum(item.max_score for item in criteria_scores),
            2,
        ) or float(
            data.get("total_marks")
            or data.get("max_score")
            or request.max_score
        )
        percentage = (
            round((marks_obtained / total_marks) * 100, 2)
            if total_marks > 0
            else 0.0
        )

        return {
            "marks_obtained": marks_obtained,
            "total_marks": total_marks,
            "percentage": percentage,
            "summary": str(data.get("summary") or data.get("ai_feedback") or ""),
            "strengths": self._string_list(data.get("strengths")),
            "weak_areas": self._string_list(data.get("weak_areas")),
            "improvement_suggestions": self._string_list(
                data.get("improvement_suggestions")
            ),
            "criteria_scores": criteria_scores,
            "incorrect_or_incomplete": list(
                data.get("incorrect_or_incomplete")
                or data.get("incorrect_or_incomplete_responses")
                or []
            ),
        }

    @staticmethod
    def _string_list(value: Any) -> list[str]:
        if value is None:
            return []

        if isinstance(value, list):
            output = []
            for item in value:
                if isinstance(item, dict):
                    output.append(
                        str(
                            item.get("topic")
                            or item.get("description")
                            or item
                        )
                    )
                else:
                    output.append(str(item))
            return output

        return [str(value)]

    @staticmethod
    def _important_terms(*parts: str) -> list[str]:
        text = " ".join(part or "" for part in parts).lower()
        stop_words = {
            "about",
            "above",
            "after",
            "again",
            "also",
            "answer",
            "any",
            "assignment",
            "based",
            "before",
            "below",
            "brief",
            "briefly",
            "define",
            "describe",
            "discuss",
            "does",
            "each",
            "example",
            "examples",
            "explain",
            "eight",
            "five",
            "follow",
            "following",
            "four",
            "from",
            "give",
            "have",
            "identify",
            "into",
            "least",
            "list",
            "mark",
            "marks",
            "mention",
            "name",
            "nine",
            "own",
            "one",
            "point",
            "points",
            "provide",
            "question",
            "short",
            "seven",
            "several",
            "should",
            "show",
            "six",
            "some",
            "state",
            "student",
            "submit",
            "than",
            "ten",
            "that",
            "their",
            "them",
            "then",
            "these",
            "they",
            "this",
            "those",
            "three",
            "two",
            "using",
            "what",
            "when",
            "where",
            "which",
            "while",
            "with",
            "word",
            "words",
            "write",
            "your",
        }
        terms = [
            token
            for token in re.findall(r"[a-zA-Z][a-zA-Z0-9_]+", text)
            if len(token) > 3 and token not in stop_words
        ]
        return list(dict.fromkeys(terms))[:20]

    @staticmethod
    def _length_score(word_count: int) -> float:
        if word_count < 20:
            return 0.2
        if word_count < 80:
            return 0.55
        if word_count < 180:
            return 0.75
        return 0.9

    @staticmethod
    def _structure_score(
        content: str,
        word_count: int,
    ) -> float:
        if word_count < 20:
            return 0.25

        has_paragraphs = "\n\n" in content or len(content.splitlines()) > 3
        has_markers = bool(re.search(r"(^|\n)\s*([-*]|\d+[.)])\s+", content))

        score = 0.55
        if has_paragraphs:
            score += 0.15
        if has_markers:
            score += 0.15
        if word_count >= 120:
            score += 0.1

        return min(score, 0.9)

    @staticmethod
    def _criterion_feedback(
        criterion_name: str,
        quality: float,
        word_count: int,
        extraction_problem: bool = False,
    ) -> str:
        if extraction_problem:
            return (
                f"Only the readable extracted text could be evaluated for "
                f"{criterion_name.lower()}; unreadable PDF content may be "
                "missing from this score."
            )

        if quality >= 0.8:
            return f"Strong evidence for {criterion_name.lower()}."

        if quality >= 0.55:
            return (
                f"Partial evidence for {criterion_name.lower()}, but the "
                "answer would benefit from more detail and support."
            )

        if word_count < 50:
            return (
                f"Limited evidence for {criterion_name.lower()} because "
                "the submission is very brief."
            )

        return (
            f"The submission needs closer alignment with "
            f"{criterion_name.lower()}."
        )

    def _evaluate_question_answers(
        self,
        request: AssignmentEvaluationInput,
        question_answers: list[dict[str, str]],
        extraction_problem: bool,
        total_marks: float | None = None,
    ) -> dict[str, Any]:
        question_marks_list, max_score = self._allocate_question_marks(
            question_answers=question_answers,
            declared_total=total_marks,
            fallback_total=request.max_score,
        )
        criteria_scores: list[CriterionEvaluation] = []
        incorrect_or_incomplete: list[dict[str, str]] = []
        strengths: list[str] = []
        weak_areas: list[str] = []
        suggestions: list[str] = []

        for index, item in enumerate(question_answers, start=1):
            question = item["question"]
            answer = item["answer"]
            question_marks = question_marks_list[index - 1]

            if self.is_unanswered(answer):
                criteria_scores.append(
                    CriterionEvaluation(
                        criterion_name=question,
                        score_awarded=0.0,
                        max_score=round(question_marks, 2),
                        feedback=NOT_ANSWERED_FEEDBACK,
                        student_answer="",
                        correct_answer=None,
                    )
                )
                weak_areas.append(f"Q{index}: Not answered.")
                incorrect_or_incomplete.append(
                    {
                        "question_or_section": question,
                        "issue_type": "NOT_ANSWERED",
                        "explanation": NOT_ANSWERED_FEEDBACK,
                    }
                )
                suggestions.append(
                    f"Q{index}: Attempt every question; unanswered questions receive 0 marks."
                )
                continue

            quality, missing_terms = self._answer_quality(
                question,
                answer,
                question_marks,
            )
            score = round(
                question_marks * max(0.05, min(quality, 0.95)),
                2,
            )
            feedback = self._answer_feedback(
                question=question,
                answer=answer,
                quality=quality,
                missing_terms=missing_terms,
            )

            criteria_scores.append(
                CriterionEvaluation(
                    criterion_name=question,
                    score_awarded=score,
                    max_score=round(question_marks, 2),
                    feedback=feedback,
                    student_answer=answer,
                    correct_answer=None,
                )
            )

            if quality >= 0.75:
                strengths.append(
                    f"Q{index}: The answer is relevant and provides enough detail for the question."
                )
            elif quality < 0.45:
                weak_areas.append(
                    f"Q{index}: The answer is incomplete or too brief."
                )
                incorrect_or_incomplete.append(
                    {
                        "question_or_section": question,
                        "issue_type": "INCOMPLETE",
                        "explanation": feedback,
                    }
                )
            else:
                weak_areas.append(
                    f"Q{index}: The answer needs more specific detail and explanation."
                )

            if missing_terms:
                suggestions.append(
                    f"Q{index}: Address these parts of the question more directly: "
                    + ", ".join(missing_terms[:4])
                    + "."
                )

        if extraction_problem:
            weak_areas.append("Readable PDF submission")
            suggestions.append(
                "Some PDF content may not have been readable; upload a text-based PDF if any answer is missing."
            )

        if not strengths:
            strengths.append(
                "The PDF contains submitted answers that could be evaluated question by question."
            )

        if not suggestions:
            suggestions.append(
                "Add examples, reasoning, and direct references to the question requirements for stronger answers."
            )

        awarded_total = min(
            round(
                sum(item.score_awarded for item in criteria_scores),
                2,
            ),
            max_score,
        )
        percentage = (
            round((awarded_total / max_score) * 100, 2)
            if max_score > 0
            else 0.0
        )

        unanswered_count = sum(
            1 for item in question_answers
            if self.is_unanswered(item["answer"])
        )
        summary = (
            f"The PDF submission included "
            f"{len(question_answers) - unanswered_count} submitted "
            f"answer(s). It scored {awarded_total:g}/{max_score:g} "
            f"({percentage:g}%) based only on the extracted questions and "
            "student answers from the PDF. "
        )

        if unanswered_count:
            summary += (
                f"{unanswered_count} question(s) were not answered and "
                "received 0 marks. "
            )

        if percentage >= 75:
            summary += (
                "Most answers are relevant and reasonably complete, with "
                "some opportunities to add depth or examples."
            )
        elif percentage >= 50:
            summary += (
                "The answers show partial understanding, but several need "
                "more precise explanation, examples, or coverage of the "
                "question requirements."
            )
        else:
            summary += (
                "The answers need substantial expansion and closer alignment "
                "with the questions."
            )

        return {
            "marks_obtained": awarded_total,
            "total_marks": max_score,
            "percentage": percentage,
            "summary": summary,
            "strengths": list(dict.fromkeys(strengths)),
            "weak_areas": list(dict.fromkeys(weak_areas)),
            "improvement_suggestions": list(dict.fromkeys(suggestions)),
            "criteria_scores": criteria_scores,
            "incorrect_or_incomplete": incorrect_or_incomplete,
        }

    @staticmethod
    def _allocate_question_marks(
        question_answers: list[dict[str, str]],
        declared_total: float | None,
        fallback_total: float,
    ) -> tuple[list[float], float]:
        """Return (marks per question, total marks).

        Marks written on a question ("[5 Marks]") are always honored.
        The total is the submission's declared "Total Marks", else the sum
        of per-question marks, else the fallback total.
        """
        given = [
            float(item["marks"]) if item.get("marks") else None
            for item in question_answers
        ]
        known = [marks for marks in given if marks is not None]
        unknown_count = len(given) - len(known)

        if unknown_count == 0:
            fill = 0.0
        elif declared_total and declared_total > sum(known):
            fill = (declared_total - sum(known)) / unknown_count
        elif known:
            fill = sum(known) / len(known)
        else:
            fill = (declared_total or fallback_total) / len(given)

        marks = [
            round(value if value is not None else fill, 2)
            for value in given
        ]
        total = declared_total or sum(marks) or fallback_total

        return marks, round(total, 2)

    @staticmethod
    def _question_topic(question: str) -> str:
        """The question without its number and "[5 Marks]" tag."""
        topic = _QUESTION_MARKS.sub(" ", question or "")
        return re.sub(
            r"^\s*(?:q(?:uestion)?\s*)?\d{1,2}\s*[\).:\-]?\s*",
            "",
            topic,
            flags=re.IGNORECASE,
        )

    @staticmethod
    def _term_covered(term: str, answer_lower: str) -> bool:
        if term in answer_lower:
            return True
        # "practices" ~ "practice", "learning" ~ "learn".
        stem = re.sub(r"(?:ies|es|s|ing|ed|ly)$", "", term)
        return len(stem) >= 4 and stem in answer_lower

    def _answer_quality(
        self,
        question: str,
        answer: str,
        max_marks: float | None = None,
    ) -> tuple[float, list[str]]:
        answer_words = re.findall(r"\w+", answer)
        word_count = len(answer_words)
        question_terms = self._important_terms(self._question_topic(question))

        if word_count == 0:
            return 0.0, question_terms

        answer_lower = answer.lower()
        covered_terms = [
            term
            for term in question_terms
            if self._term_covered(term, answer_lower)
        ]
        coverage_ratio = (
            len(covered_terms) / len(question_terms)
            if question_terms
            else 0.5
        )

        # Roughly 8 words per mark is a full-length answer.
        expected_words = max(20.0, (max_marks or 5.0) * 8)
        length_score = 0.3 + 0.65 * min(1.0, word_count / expected_words)

        structure_bonus = 0.0
        if "\n" in answer or re.search(r"(^|\n)\s*([-*]|\d+[.)])\s+", answer):
            structure_bonus += 0.05
        if self._looks_like_code_question(question):
            structure_bonus += 0.12 if self._contains_code(answer) else -0.12

        quality = (length_score * 0.65) + (coverage_ratio * 0.35) + structure_bonus
        missing_terms = [
            term
            for term in question_terms
            if term not in covered_terms
        ]

        return max(0.0, min(quality, 0.95)), missing_terms

    def _answer_feedback(
        self,
        question: str,
        answer: str,
        quality: float,
        missing_terms: list[str],
    ) -> str:
        word_count = len(re.findall(r"\w+", answer))

        if word_count == 0:
            return (
                "No answer text was found for this question in the extracted PDF."
            )

        if quality >= 0.75:
            feedback = (
                "Accurate answer: it is relevant to the question and gives "
                "enough detail to demonstrate understanding."
            )
        elif quality >= 0.5:
            feedback = (
                "Partially accurate answer: it is relevant, but it needs "
                "more explanation, examples, or clearer reasoning to be fully correct."
            )
        else:
            feedback = (
                "Wrong or incomplete answer: it is too brief or does not "
                "address enough of the question to demonstrate complete understanding."
            )

        if self._looks_like_code_question(question) and not self._contains_code(answer):
            feedback += (
                " The question appears to require Python code, but the "
                "submitted answer does not include a clear code solution."
            )

        if missing_terms:
            feedback += (
                " It should address: "
                + ", ".join(missing_terms[:4])
                + "."
            )

        return feedback

    @staticmethod
    def _looks_like_code_question(question: str) -> bool:
        return bool(
            re.search(
                r"\b(write|program|code|function|script|implement|python)\b",
                question.lower(),
            )
        )

    @staticmethod
    def _contains_code(answer: str) -> bool:
        return bool(
            re.search(
                r"(\bdef\b|\bfor\b|\bwhile\b|\bif\b|\bprint\s*\(|=|\bin\b|:)",
                answer,
            )
        )

    def question_answers_for(
        self,
        request: AssignmentEvaluationInput,
        processed_content: str,
    ) -> list[dict[str, str]]:
        """Questions with the student's answers.

        When the teacher published a question document, every question in
        it is returned, and questions the student left unanswered get an
        empty answer (scored 0). Otherwise questions are parsed from the
        submission alone.
        """
        template_questions = self._extract_template_questions(
            request.template_content
        )

        if not template_questions:
            return self._extract_question_answers(processed_content)

        return self._align_answers_with_template(
            processed_content,
            template_questions,
        )

    @staticmethod
    def is_unanswered(answer: str | None) -> bool:
        """Blank, whitespace-only or placeholder ("____", "...") answers."""
        return not _HAS_ANSWER_CONTENT.search(answer or "")

    def declared_total_marks(
        self,
        request: AssignmentEvaluationInput,
        processed_content: str,
    ) -> float | None:
        return self._extract_declared_total_marks(
            request.template_content
        ) or self._extract_declared_total_marks(processed_content)

    def _question_start_indices(
        self,
        lines: list[str],
    ) -> tuple[list[int], re.Pattern[str]]:
        explicit_indices = [
            index
            for index, line in enumerate(lines)
            if _EXPLICIT_QUESTION.match(line)
        ]
        # Bare "Q1" lines are often cells of a marks summary table, so
        # they only count as headings when nothing better is found.
        labelled_indices = [
            index
            for index in explicit_indices
            if re.search(
                r"[a-zA-Z]",
                _EXPLICIT_QUESTION.match(lines[index]).group(2),
            )
        ]

        if labelled_indices:
            return labelled_indices, _EXPLICIT_QUESTION

        section_start = self._answer_section_start(lines)
        numeric_indices = [
            index
            for index, line in enumerate(lines)
            if index >= section_start
            and _NUMERIC_QUESTION.match(line)
            and not self._looks_like_instruction(line)
        ]
        numeric_indices = self._drop_numbered_answer_lines(
            lines,
            numeric_indices,
        )

        if numeric_indices or not explicit_indices:
            return numeric_indices, _NUMERIC_QUESTION

        return explicit_indices, _EXPLICIT_QUESTION

    @staticmethod
    def _drop_numbered_answer_lines(
        lines: list[str],
        indices: list[int],
    ) -> list[int]:
        """Drop numbered list items written inside an answer.

        In the "1. Question? [5 Marks]" / "Answer: ..." format, a numbered
        line is a question only when it carries a marks tag or is followed
        by its own "Answer:" label before the next numbered line.
        """
        if not any(_ANSWER_START.match(line) for line in lines):
            return indices

        kept: list[int] = []

        for position, index in enumerate(indices):
            end = (
                indices[position + 1]
                if position + 1 < len(indices)
                else len(lines)
            )

            if _QUESTION_MARKS.search(lines[index]) or any(
                _ANSWER_START.match(line) for line in lines[index + 1:end]
            ):
                kept.append(index)

        return kept

    def _extract_template_questions(
        self,
        template_content: str,
    ) -> list[dict[str, Any]]:
        if not template_content or not template_content.strip():
            return []

        lines = self._candidate_answer_lines(template_content)
        start_indices, matcher = self._question_start_indices(lines)
        questions: list[dict[str, Any]] = []

        for position, start_index in enumerate(start_indices):
            end_index = (
                start_indices[position + 1]
                if position + 1 < len(start_indices)
                else len(lines)
            )
            block = lines[start_index:end_index]
            question_lines = [block[0]]

            for line in block[1:]:
                if not self._looks_like_question_continuation(line):
                    break
                question_lines.append(line)

            question = self.clean_join(question_lines)
            match = matcher.match(block[0])
            questions.append(
                {
                    "number": match.group(1) if match else "",
                    "heading": block[0],
                    "question": question,
                    "marks": self._extract_question_marks(question),
                    # The whole template, so page headers/footers that move
                    # once answers are added are not mistaken for answers.
                    "template_lines": lines,
                    # Instruction-like headings still bound the blocks
                    # around them but are not graded.
                    "graded": not self._looks_like_instruction(question),
                }
            )

        return questions

    def _align_answers_with_template(
        self,
        processed_content: str,
        template_questions: list[dict[str, Any]],
    ) -> list[dict[str, str]]:
        lines = self._candidate_answer_lines(processed_content)
        keys = [self.normalize_line(line) for line in lines]
        starts: list[int | None] = []
        cursor = 0

        for question in template_questions:
            index = self._find_heading(
                keys,
                self.normalize_line(question["heading"]),
                cursor,
            )
            starts.append(index)

            if index is not None:
                cursor = index + 1

        found = sorted(index for index in starts if index is not None)

        if not found:
            # The student did not edit the template (e.g. retyped the
            # questions), so match their answers by question number.
            by_number = {
                item.get("number"): item["answer"]
                for item in self._extract_question_answers(
                    processed_content,
                    heading_as_answer=True,
                )
            }
            return [
                {
                    "question": question["question"],
                    "answer": by_number.get(question["number"], ""),
                    "marks": question["marks"],
                }
                for question in template_questions
                if question["graded"]
            ]

        question_answers: list[dict[str, str]] = []

        for question, start in zip(template_questions, starts):
            if not question["graded"]:
                continue

            answer = ""

            if start is not None:
                end = next(
                    (index for index in found if index > start),
                    len(lines),
                )
                answer = self._answer_from_block(
                    lines[start:end],
                    question,
                )

            question_answers.append(
                {
                    "question": question["question"],
                    "answer": answer,
                    "marks": question["marks"],
                }
            )

        return question_answers

    @staticmethod
    def _find_heading(
        keys: list[str],
        heading_key: str,
        cursor: int,
    ) -> int | None:
        for index in range(cursor, len(keys)):
            key = keys[index]

            if (
                key == heading_key
                or key.startswith(heading_key)
                or SequenceMatcher(None, key, heading_key).ratio() >= 0.85
            ):
                return index

        return None

    def _answer_from_block(
        self,
        block: list[str],
        question: dict[str, Any],
    ) -> str:
        """Text the student added to a question's block of the template."""
        template_keys = {
            self.normalize_line(line)
            for line in question["template_lines"]
        }
        answer_lines: list[str] = []
        heading = question["heading"].strip()
        first_line = block[0].strip()
        body = block[1:]
        label_index = next(
            (
                index
                for index, line in enumerate(body)
                if _ANSWER_START.match(line.strip())
            ),
            None,
        )

        if label_index is not None:
            # Only the text after the "Answer:" label is the answer.
            body = body[label_index:]
        elif (
            len(first_line) > len(heading)
            and first_line.lower().startswith(heading.lower())
        ):
            # An answer typed on the same line as the question.
            answer_lines.append(first_line[len(heading):])

        for line in body:
            if self.normalize_line(line) in template_keys:
                continue

            if self._looks_like_metadata(line):
                continue

            answer_match = _ANSWER_LABEL.match(line)
            answer_lines.append(
                answer_match.group(1) if answer_match else line
            )

        question_key = self.normalize_line(question["question"])
        cleaned = [
            re.sub(r"_{2,}", " ", line).strip(" |\t")
            for line in answer_lines
        ]
        return self.clean_join(
            [
                line
                for line in cleaned
                if line
                and not self._is_question_fragment(line, question_key)
            ]
        )

    def _is_question_fragment(self, line: str, question_key: str) -> bool:
        """A piece of the question re-wrapped differently in the student's
        file, e.g. the tail "AI for learning. [10 Marks]"."""
        key = self.normalize_line(line)
        return bool(key) and (
            key in question_key
            or bool(_QUESTION_MARKS.search(line))
            and SequenceMatcher(
                None,
                key,
                question_key[-len(key):],
            ).ratio() >= 0.8
        )

    @staticmethod
    def normalize_line(line: str) -> str:
        line = re.sub(r"_{2,}", " ", line or "")
        return re.sub(r"\s+", " ", line).strip().lower()

    def _extract_question_answers(
        self,
        content: str,
        heading_as_answer: bool = False,
    ) -> list[dict[str, str]]:
        """Question/answer pairs parsed from the submission alone.

        heading_as_answer: the questions come from the teacher's template,
        so a numbered line with no answer below it ("1. Python is ...") is
        itself the student's answer to question 1.
        """
        lines = self._candidate_answer_lines(content)
        start_indices, matcher = self._question_start_indices(lines)

        if not start_indices:
            return []

        question_answers: list[dict[str, str]] = []

        for position, start_index in enumerate(start_indices):
            end_index = (
                start_indices[position + 1]
                if position + 1 < len(start_indices)
                else len(lines)
            )
            block = lines[start_index:end_index]

            if not block:
                continue

            match = matcher.match(block[0])

            if not match:
                continue

            question_lines = [block[0].strip()]
            answer_lines: list[str] = []
            in_answer = False
            has_label = any(
                _ANSWER_LABEL.match(line.strip()) for line in block[1:]
            )

            for raw_line in block[1:]:
                line = raw_line.strip()

                if not line or self._looks_like_metadata(line):
                    continue

                answer_match = _ANSWER_LABEL.match(line)

                if answer_match:
                    in_answer = True
                    answer_text = answer_match.group(1).strip()
                    if answer_text:
                        answer_lines.append(answer_text)
                    continue

                if not in_answer and self._looks_like_question_continuation(line):
                    question_lines.append(line)
                    continue

                # Text below the question is the answer even without an
                # "Answer:" label. When the block has a label, only the text
                # after it counts (earlier lines are a wrapped question).
                if not has_label:
                    in_answer = True

                if in_answer:
                    answer_lines.append(line)

            question = self.clean_join(question_lines)
            answer = self.clean_join(answer_lines)

            if not answer and heading_as_answer:
                answer = self.clean_join(
                    [match.group(2).strip()] + question_lines[1:]
                )

            # A question with an empty "Answer:" or a marks tag is a real
            # question the student left blank: keep it so it scores 0
            # instead of vanishing from the total.
            is_blank_question = not answer and (
                has_label or bool(_QUESTION_MARKS.search(question))
            )

            if (
                question
                and (answer or is_blank_question)
                and not self._looks_like_instruction(question)
            ):
                question_answers.append(
                    {
                        "number": match.group(1),
                        "question": question,
                        "answer": answer,
                        "marks": self._extract_question_marks(question),
                    }
                )

        return question_answers

    @staticmethod
    def _candidate_answer_lines(content: str) -> list[str]:
        lines: list[str] = []

        for raw_line in (content or "").splitlines():
            line = raw_line.strip()

            if not line:
                continue

            if line.startswith("### "):
                continue

            if line.startswith("--- Page "):
                continue

            if set(line) <= {"-", "_", "=", " "}:
                continue

            lines.append(line)

        return lines

    @staticmethod
    def _answer_section_start(lines: list[str]) -> int:
        markers = (
            "questions",
            "answer sheet",
            "student answers",
            "submitted answers",
            "submission answers",
        )

        for index, line in enumerate(lines):
            lowered = line.lower()
            if any(marker in lowered for marker in markers):
                return index + 1

        for index, line in enumerate(lines):
            if line.lower().startswith("instructions"):
                return index + 1

        return 0

    @staticmethod
    def _looks_like_metadata(line: str) -> bool:
        lowered = line.lower().strip()
        metadata_prefixes = (
            "student name",
            "student id",
            "course",
            "assignment no",
            "assigned date",
            "due date",
            "total marks",
            "instructions",
            "attached file",
        )
        return lowered.startswith(metadata_prefixes)

    @staticmethod
    def _looks_like_instruction(line: str) -> bool:
        lowered = line.lower()
        return any(
            phrase in lowered
            for phrase in (
                "answer all questions",
                "provide valid python code",
                "short explanation",
                "submit",
                "total marks",
                "instructions",
            )
        )

    @staticmethod
    def _looks_like_question_continuation(line: str) -> bool:
        lowered = line.lower()

        if re.match(r"^(?:answer|student\s*answer|ans)\b\s*[:\-]?", line, re.I):
            return False

        if lowered.startswith(("a)", "b)", "c)", "d)", "-", "*")):
            return True

        # The wrapped tail of a question, e.g. "each. [5 Marks]" or "Marks]".
        if re.search(
            r"(?:\[\s*\d+(?:\.\d+)?\s*)?(?:marks?|pts?|points?)\s*\]\s*$",
            line,
            re.IGNORECASE,
        ):
            return True

        return line.endswith("?")

    @staticmethod
    def clean_join(lines: list[str]) -> str:
        return re.sub(r"[ \t]+", " ", "\n".join(lines)).strip()

    @staticmethod
    def _extract_question_marks(question: str) -> str:
        match = re.search(
            r"\[\s*(\d+(?:\.\d+)?)\s*(?:marks?|pts?|points?)\s*\]",
            question,
            re.IGNORECASE,
        )

        return match.group(1) if match else ""

    @staticmethod
    def _has_extraction_problem(content: str) -> bool:
        lowered = content.lower()
        return any(
            marker in lowered
            for marker in (
                "no extractable text found in pdf",
                "pdf text extraction unavailable",
                "pdf text extraction failed",
                "unable to extract this file",
                "unsupported file type for text extraction",
                "ocr is not configured",
            )
        )

    @staticmethod
    def _meaningful_submission_text(content: str) -> str:
        lines = []
        for line in content.splitlines():
            stripped = line.strip()
            lowered = stripped.lower()

            if not stripped:
                continue
            if stripped.startswith("### "):
                continue
            if stripped.startswith("--- Page "):
                continue
            if stripped.startswith("[") and stripped.endswith("]"):
                continue
            if "no extractable text found in pdf" in lowered:
                continue
            if "pdf text extraction" in lowered:
                continue
            if "unable to extract this file" in lowered:
                continue
            if "unsupported file type" in lowered:
                continue
            if "ocr is not configured" in lowered:
                continue

            lines.append(stripped)

        return "\n".join(lines)

    def _non_evaluable_pdf_result(
        self,
        request: AssignmentEvaluationInput,
        rubric: list[RubricCriterion],
        total_marks: float | None = None,
    ) -> dict[str, Any]:
        max_score = total_marks or request.max_score
        criteria_scores = [
            CriterionEvaluation(
                criterion_name=criterion.name,
                score_awarded=0.0,
                max_score=criterion.max_score,
                feedback=(
                    "The submitted PDF did not contain readable text for "
                    "this criterion, so the AI could not evaluate the "
                    "answer accurately."
                ),
            )
            for criterion in rubric
        ]

        return {
            "marks_obtained": 0.0,
            "total_marks": max_score,
            "percentage": 0.0,
            "summary": (
                "The submitted PDF could not be evaluated accurately because "
                "no readable answer text was extracted. Ask the student to "
                "upload a text-based PDF/DOCX or provide OCR-readable text."
            ),
            "strengths": [],
            "weak_areas": ["Readable PDF submission"],
            "improvement_suggestions": [
                "Upload a text-based PDF or DOCX instead of a scanned/image-only PDF.",
                "Add the answer text in the submission comment if the file cannot be converted.",
            ],
            "criteria_scores": criteria_scores,
            "incorrect_or_incomplete": [
                {
                    "question_or_section": "Submitted PDF",
                    "issue_type": "UNREADABLE_ATTACHMENT",
                    "explanation": (
                        "No readable answer text could be extracted from "
                        "the submitted PDF."
                    ),
                }
            ],
        }

    @staticmethod
    def _extract_declared_total_marks(content: str) -> float | None:
        match = re.search(
            r"\btotal\s*marks?\s*[:\-]\s*(\d+(?:\.\d+)?)",
            content or "",
            re.IGNORECASE,
        )

        if not match:
            return None

        try:
            value = float(match.group(1))
        except ValueError:
            return None

        if value <= 0:
            return None

        return value
