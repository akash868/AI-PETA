"""
System evaluation for Assessment submissions.

The score is calculated and persisted here, never in the browser. A submission
is graded once: the AssessmentResult row is the completion marker, so a repeat
call returns the existing result instead of regrading.

Evaluation runs inline rather than on a queue — the project has no worker
infrastructure, and grading a submission is a handful of indexed reads plus one
insert. Move it behind a job runner if Assessments ever grow large enough for
the request latency to matter.
"""

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.assessment_answer_model import AssessmentAnswer
from app.models.assessment_model import Assessment, EvaluationMethod
from app.models.assessment_question_model import (
    AssessmentQuestion,
    AssessmentQuestionType,
)
from app.models.assessment_result_model import AssessmentResult, ResultStatus
from app.models.assessment_submission_model import (
    AssessmentSubmission,
    AssessmentSubmissionStatus,
)

# Question types the engine can grade without a human. DESCRIPTIVE is
# deliberately excluded: it needs a teacher.
AUTO_GRADABLE = {
    AssessmentQuestionType.MCQ,
    AssessmentQuestionType.TRUE_FALSE,
    AssessmentQuestionType.MULTIPLE_ANSWER,
}


def _correct_option_ids(question: AssessmentQuestion) -> set[str]:
    return {
        option.id
        for option in question.options
        if option.is_correct
    }


def _selected_option_ids(answer: AssessmentAnswer) -> set[str]:
    """
    MULTIPLE_ANSWER stores its picks in selected_options; single-choice types
    use selected_option_id. Reading both keeps one grading path for all three.
    """
    selected = {
        link.assessment_question_option_id
        for link in answer.selected_options
        if link.assessment_question_option_id is not None
    }
    if answer.selected_option_id:
        selected.add(answer.selected_option_id)
    return selected


def _grade_answer(
    answer: AssessmentAnswer,
    question: AssessmentQuestion,
) -> tuple[bool, float]:
    """
    Returns (is_correct, marks_awarded) for one answer.

    Multiple-answer questions are all-or-nothing: every correct option and no
    incorrect one. There is no partial-credit column on the model, so awarding
    partial marks would have nowhere truthful to live.
    """
    correct = _correct_option_ids(question)
    selected = _selected_option_ids(answer)

    if not selected:
        return False, 0.0

    is_correct = bool(correct) and selected == correct
    return is_correct, float(question.marks) if is_correct else 0.0


def evaluate_submission(
    db: Session,
    submission: AssessmentSubmission,
) -> AssessmentResult:
    """
    Grade every auto-gradable answer, persist per-answer marks, then store the
    result. Idempotent: an already-evaluated submission returns its result.
    """
    if submission.result is not None:
        return submission.result

    assessment: Assessment = submission.assessment # type: ignore

    if assessment.evaluation_method != EvaluationMethod.SYSTEM:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This assessment is evaluated manually.",
        )

    if submission.status not in (
        AssessmentSubmissionStatus.SUBMITTED,
        AssessmentSubmissionStatus.AUTO_SUBMITTED,
        AssessmentSubmissionStatus.EVALUATING,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This submission is not ready for evaluation.",
        )

    submission.status = AssessmentSubmissionStatus.EVALUATING
    db.add(submission)
    db.flush()

    questions = (
        db.query(AssessmentQuestion)
        .filter(AssessmentQuestion.assessment_id == assessment.id)
        .all()
    )
    answers_by_question = {
        answer.question_id: answer for answer in submission.answers
    }

    total_marks = 0.0
    marks_obtained = 0.0
    correct_count = 0
    incorrect_count = 0
    unanswered_count = 0

    try:
        for question in questions:
            total_marks += float(question.marks)
            answer = answers_by_question.get(question.id)

            if answer is None:
                unanswered_count += 1
                continue

            # A descriptive answer is left for the teacher, so it scores
            # nothing here and is not counted as wrong.
            if question.question_type not in AUTO_GRADABLE:
                continue

            is_correct, awarded = _grade_answer(answer, question)
            answer.is_correct = is_correct
            answer.marks_obtained = awarded
            db.add(answer)

            marks_obtained += awarded
            if is_correct:
                correct_count += 1
            else:
                incorrect_count += 1

        attempted = correct_count + incorrect_count
        percentage = (
            round((marks_obtained / total_marks) * 100, 2) if total_marks else 0.0
        )
        # Accuracy measures the answers actually attempted; percentage measures
        # the whole paper. They differ whenever a question is left blank.
        accuracy = (
            round((correct_count / attempted) * 100, 2) if attempted else 0.0
        )
        passing = assessment.passing_score
        passed = percentage >= float(passing) if passing is not None else False

        result = AssessmentResult(
            submission_id=submission.id,
            total_marks=total_marks,
            marks_obtained=marks_obtained,
            percentage=percentage,
            correct_answers=correct_count,
            incorrect_answers=incorrect_count,
            unanswered=unanswered_count,
            accuracy=accuracy,
            passed=passed,
            evaluated_at=datetime.now(timezone.utc),
            # No teacher review step for system-graded attempts.
            status=ResultStatus.PUBLISHED,
        )
        db.add(result)

        submission.marks_obtained = marks_obtained
        submission.status = AssessmentSubmissionStatus.GRADED
        submission.graded_at = datetime.now(timezone.utc)
        db.add(submission)

        db.commit()
        db.refresh(result)

    except Exception:
        db.rollback()
        submission.status = AssessmentSubmissionStatus.FAILED
        db.add(submission)
        db.commit()
        raise

    return result
