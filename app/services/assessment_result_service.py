"""
Student-facing reads for evaluation status, results and answer review.

Every function here takes the authenticated user and resolves the submission
through that student's own profile, so a student can only ever read their own
work. Correct answers are withheld until a result exists.
"""

from collections import defaultdict

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.assessment_model import Assessment
from app.models.assessment_question_model import AssessmentQuestion
from app.models.assessment_result_model import AssessmentResult, ResultStatus
from app.models.assessment_submission_model import (
    AssessmentSubmission,
    AssessmentSubmissionStatus,
)
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User
from app.schemas.assessment_result_schema import (
    AnswerReviewItem,
    AnswerReviewResponse,
    AssessmentResultResponse,
    EvaluationStatusResponse,
    QuestionTypeBreakdown,
)


def _published(result: AssessmentResult | None) -> AssessmentResult | None:
    # Unpublished results (awaiting teacher publish, or edited after
    # publishing) are treated as not existing yet.
    if result is not None and result.status == ResultStatus.PUBLISHED:
        return result
    return None


def _student_profile(db: Session, current_user: User) -> StudentProfile:
    profile = (
        db.query(StudentProfile)
        .filter(StudentProfile.user_id == current_user.id)
        .first()
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found.",
        )
    return profile


def get_owned_submission(
    db: Session,
    current_user: User,
    submission_id: str,
) -> AssessmentSubmission:
    """
    Loads a submission only if it belongs to the caller. A submission owned by
    someone else is reported as missing rather than forbidden, so the endpoint
    does not confirm that another student's submission id exists.
    """
    profile = _student_profile(db, current_user)
    submission = (
        db.query(AssessmentSubmission)
        .filter(
            AssessmentSubmission.id == submission_id,
            AssessmentSubmission.student_profile_id == profile.id,
        )
        .first()
    )
    if submission is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Submission not found.",
        )
    return submission


def _question_count(db: Session, assessment_id: str) -> int:
    return (
        db.query(AssessmentQuestion)
        .filter(AssessmentQuestion.assessment_id == assessment_id)
        .count()
    )


def get_evaluation_status(
    db: Session,
    current_user: User,
    submission_id: str,
) -> EvaluationStatusResponse:
    submission = get_owned_submission(db, current_user, submission_id)
    assessment: Assessment = submission.assessment

    return EvaluationStatusResponse(
        submission_id=submission.id,
        assessment_id=assessment.id,
        assessment_title=assessment.title,
        evaluation_method=assessment.evaluation_method,
        status=submission.status,
        submitted_at=submission.submitted_at,
        graded_at=submission.graded_at,
        total_questions=_question_count(db, assessment.id),
        answered_questions=len(submission.answers),
        result_available=_published(submission.result) is not None,
    )


def get_assessment_result(
    db: Session,
    current_user: User,
    submission_id: str,
) -> AssessmentResultResponse:
    submission = get_owned_submission(db, current_user, submission_id)
    result = _published(submission.result)

    # No result row means evaluation has not finished. Nothing partial is
    # returned — the client shows a processing state instead.
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your result is still being processed.",
        )

    assessment: Assessment = submission.assessment
    questions = {
        question.id: question
        for question in db.query(AssessmentQuestion)
        .filter(AssessmentQuestion.assessment_id == assessment.id)
        .all()
    }

    grouped: dict[str, dict[str, int]] = defaultdict(
        lambda: {"total": 0, "correct": 0, "incorrect": 0}
    )
    answers_by_question = {a.question_id: a for a in submission.answers}

    for question in questions.values():
        key = (
            question.question_type.value
            if question.question_type is not None
            else "UNSPECIFIED"
        )
        grouped[key]["total"] += 1
        answer = answers_by_question.get(question.id)
        if answer is None or answer.is_correct is None:
            continue
        if answer.is_correct:
            grouped[key]["correct"] += 1
        else:
            grouped[key]["incorrect"] += 1

    breakdown = [
        QuestionTypeBreakdown(
            question_type=key,
            total=counts["total"],
            correct=counts["correct"],
            incorrect=counts["incorrect"],
            accuracy=(
                round((counts["correct"] / counts["total"]) * 100, 2)
                if counts["total"]
                else 0.0
            ),
        )
        for key, counts in sorted(grouped.items())
    ]

    return AssessmentResultResponse(
        submission_id=submission.id,
        assessment_id=assessment.id,
        assessment_title=assessment.title,
        course=assessment.course.title if assessment.course else None,
        subject=assessment.subject.name if assessment.subject else None,
        evaluation_method=assessment.evaluation_method,
        total_questions=len(questions),
        answered_questions=len(submission.answers),
        unanswered=result.unanswered,
        correct_answers=result.correct_answers,
        incorrect_answers=result.incorrect_answers,
        marks_obtained=result.marks_obtained,
        total_marks=result.total_marks,
        percentage=result.percentage,
        accuracy=result.accuracy,
        passing_score=assessment.passing_score,
        # Pass/fail is only meaningful when the teacher set a threshold.
        passed=result.passed if assessment.passing_score is not None else None,
        submitted_at=submission.submitted_at,
        evaluated_at=result.evaluated_at,
        breakdown=breakdown,
    )


def get_answer_review(
    db: Session,
    current_user: User,
    submission_id: str,
) -> AnswerReviewResponse:
    submission = get_owned_submission(db, current_user, submission_id)
    result = _published(submission.result)

    # Correct answers stay hidden until the result is published.
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Answer review will be available once evaluation is complete.",
        )

    questions = (
        db.query(AssessmentQuestion)
        .filter(AssessmentQuestion.assessment_id == submission.assessment_id)
        .order_by(AssessmentQuestion.display_order)
        .all()
    )
    answers_by_question = {a.question_id: a for a in submission.answers}

    items: list[AnswerReviewItem] = []
    for question in questions:
        answer = answers_by_question.get(question.id)
        options = {option.id: option for option in question.options}

        selected_ids: set[str] = set()
        if answer is not None:
            selected_ids = {
                link.assessment_question_option_id
                for link in answer.selected_options
                if link.assessment_question_option_id is not None
            }
            if answer.selected_option_id:
                selected_ids.add(answer.selected_option_id)

        your_answer = [
            options[option_id].option_text
            for option_id in selected_ids
            if option_id in options
        ]
        if answer is not None and answer.answer_text:
            your_answer.append(answer.answer_text)

        items.append(
            AnswerReviewItem(
                question_id=question.id,
                display_order=question.display_order,
                question=question.question,
                question_type=(
                    question.question_type.value
                    if question.question_type is not None
                    else None
                ),
                your_answer=sorted(your_answer),
                correct_answer=sorted(
                    option.option_text
                    for option in question.options
                    if option.is_correct
                ),
                is_correct=answer.is_correct if answer is not None else None,
                marks_obtained=answer.marks_obtained if answer is not None else 0.0,
                maximum_marks=float(question.marks),
            )
        )

    return AnswerReviewResponse(
        submission_id=submission.id,
        assessment_title=submission.assessment.title,
        marks_obtained=result.marks_obtained,
        total_marks=result.total_marks,
        accuracy=result.accuracy,
        answers=items,
    )


def ensure_evaluation_started(
    submission: AssessmentSubmission,
) -> bool:
    """True when this submission should enter the system-evaluation workflow."""
    return submission.status in (
        AssessmentSubmissionStatus.SUBMITTED,
        AssessmentSubmissionStatus.AUTO_SUBMITTED,
    )
