from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.assessment_answer_model import AssessmentAnswer
from app.models.assessment_model import (
    AssessmentType,
    EvaluationMethod,
)
from app.models.assessment_submission_model import (
    AssessmentSubmissionStatus,
)
from app.models.assessment_result_model import (
    AssessmentResult,
    ResultStatus,
)
from app.models.user_model import User

from app.repository.manual_evaluation_repository import (
    get_assessment_by_id,
    get_assessment_result_by_submission_id,
    get_assessment_submissions,
    get_submission_by_id,
    save_question_evaluation,
)
from app.services.assessment_evaluation_service import (
    evaluate_submission as run_system_evaluation,
)

from app.schemas.manual_evaluation_schema import (
    AssessmentSubmissionsResponse,
    EvaluationOptionResponse,
    EvaluationQuestionResponse,
    FinalEvaluationRequest,
    LearnerSubmissionResponse,
    ManualEvaluationResponse,
    QuestionEvaluationRequest,
    QuestionEvaluationResponse,
    SubmissionDetailResponse,
)

def get_enum_value(value):
    if value is None:
        return None

    if hasattr(value, "value"):
        return value.value

    return str(value)

def is_manual_evaluation(
    Assessment,
) -> bool:

    return (
        get_enum_value(
            Assessment.evaluation_method
        )
        == EvaluationMethod.MANUAL.value
    )

def is_descriptive_assessment(
    assessment,
) -> bool:

    # Exams are descriptive; quizzes and multiple Q&A are objective.
    return (
        get_enum_value(
            assessment.assessment_type
        )
        == AssessmentType.EXAM.value
    )

def get_assessment_total_marks(
    assessment,
) -> float:

    total_marks = float(
        assessment.total_marks or 0
    )

    if total_marks <= 0:

        total_marks = sum(
            float(question.marks or 0)
            for question in assessment.questions
        )

    return round(
        total_marks,
        2,
    )

def is_result_published(result) -> bool:

    if result is None:
        return False

    return (
        str(
            get_enum_value(
                result.status
            )
        ).lower()
        == ResultStatus.PUBLISHED.value
    )

def is_answer_correct(
    question_marks: float,
    marks_obtained: float | None,
) -> bool | None:
    """The reviewer's only per-question verdict is the marks awarded, so full
    marks == correct. None means the reviewer never graded it."""

    if marks_obtained is None:
        return None

    return (
        question_marks > 0
        and float(marks_obtained) >= question_marks
    )


def get_submission_score_summary(
    assessment,
    answers,
) -> dict[str, float]:

    objective_score = 0.0
    objective_max = 0.0

    descriptive_score = 0.0
    descriptive_max = 0.0

    descriptive_assessment = is_descriptive_assessment(
        assessment
    )

    for answer in answers:

        question = answer.question

        if question is None:
            continue

        question_marks = float(
            question.marks or 0
        )

        score = 0.0

        if answer.marks_obtained is not None:

            score = float(
                answer.marks_obtained
            )

        if descriptive_assessment:

            descriptive_max += question_marks
            descriptive_score += score

        else:

            objective_max += question_marks
            objective_score += score

    return {
        "objective_score": round(
            objective_score,
            2,
        ),
        "objective_max": round(
            objective_max,
            2,
        ),
        "descriptive_score": round(
            descriptive_score,
            2,
        ),
        "descriptive_max": round(
            descriptive_max,
            2,
        ),
        "marks_obtained": round(
            objective_score + descriptive_score,
            2,
        ),
    }

def get_submissions_for_evaluation(
    db: Session,
    assessment_id: str,
    current_user: User,
) -> AssessmentSubmissionsResponse:

    assessment = get_assessment_by_id(
        db=db,
        assessment_id=assessment_id,
    )

    if not assessment:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found.",
        )

    if assessment.created_by != current_user.id:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "You are not allowed to evaluate "
                "this assessment."
            ),
        )

    submissions = get_assessment_submissions(
        db=db,
        assessment_id=assessment_id,
    )

    total_submissions = len(
        submissions
    )

    evaluated = 0

    scores: list[float] = []

    learner_submissions = []

    total_marks = get_assessment_total_marks(
        assessment
    )

    for submission in submissions:

        student_name = ""

        student_email = None

        if (
            submission.student is not None
            and submission.student.user is not None
        ):

            student_name = (
                submission.student.user.full_name
            )

            student_email = (
                submission.student.user.email
            )

        score_percentage = None


        if (
            submission.status
            == AssessmentSubmissionStatus.GRADED
        ):

            evaluated += 1


            if (
                submission.result is not None
                and submission.result.percentage
                is not None
            ):

                score_percentage = float(
                    submission.result.percentage
                )


            elif (
                submission.marks_obtained is not None
                and total_marks > 0
            ):

                score_percentage = round(
                    (
                        float(
                            submission.marks_obtained
                        )
                        / total_marks
                    )
                    * 100,
                    2,
                )

            if score_percentage is not None:

                scores.append(
                    score_percentage
                )


        learner_submissions.append(
            LearnerSubmissionResponse(
                submission_id=submission.id,
                student_name=student_name,
                student_email=student_email,
                submitted_at=submission.submitted_at,
                score_percentage=score_percentage,
                status=get_enum_value(
                    submission.status
                ),
            )
        )

    pending_review = (
        total_submissions
        - evaluated
    )

    average_score = None

    if scores:

        average_score = round(
            sum(scores) / len(scores),
            2,
        )

    return AssessmentSubmissionsResponse(
        assessment_id=assessment.id,
        assessment_title=assessment.title,
        assessment_description=(
            assessment.description
        ),
        assessment_type=get_enum_value(
            assessment.assessment_type
        ),
        evaluation_method=get_enum_value(
            assessment.evaluation_method
        ),
        total_submissions=total_submissions,
        evaluated=evaluated,
        pending_review=pending_review,
        average_score=average_score,
        submissions=learner_submissions,
    )

def get_submission_details_for_evaluation(
    db: Session,
    submission_id: str,
    current_user: User,
) -> SubmissionDetailResponse:

    submission = get_submission_by_id(
        db=db,
        submission_id=submission_id,
    )

    if not submission:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Submission not found.",
        )

    assessment = submission.assessment

    if assessment is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found.",
        )

    if assessment.created_by != current_user.id:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "You are not allowed to evaluate "
                "this submission."
            ),
        )

    student_name = ""

    student_email = None

    if (
        submission.student is not None
        and submission.student.user is not None
    ):

        student_name = (
            submission.student.user.full_name
        )

        student_email = (
            submission.student.user.email
        )

    questions = []

    for answer in submission.answers:

        question = answer.question

        if question is None:
            continue

        question_type = get_enum_value(
            question.question_type
        )


        student_answer = answer.answer_text

        if answer.selected_option is not None:

            student_answer = (
                answer.selected_option.option_text
            )

        elif answer.selected_options:

            selected_options = []

            for selected_answer_option in (
                answer.selected_options
            ):

                question_option = (
                    selected_answer_option.question_option
                )

                if question_option is not None:

                    selected_options.append(
                        question_option
                    )

            selected_options.sort(
                key=lambda option:
                option.display_order
            )

            selected_option_texts = [
                option.option_text
                for option in selected_options
            ]

            if selected_option_texts:

                student_answer = ", ".join(
                    selected_option_texts
                )


        option_responses = []

        sorted_options = sorted(
            question.options or [],
            key=lambda option:
            option.display_order,
        )

        for option in sorted_options:

            option_responses.append(
                EvaluationOptionResponse(
                    option_id=option.id,
                    option_text=option.option_text,
                    is_correct=bool(
                        option.is_correct
                    ),
                    display_order=(
                        option.display_order
                    ),
                )
            )


        marks_obtained = None

        if answer.marks_obtained is not None:

            marks_obtained = float(
                answer.marks_obtained
            )


        questions.append(
            EvaluationQuestionResponse(
                question_id=question.id,
                question=question.question,
                question_type=question_type,
                student_name=student_name,
                student_answer=student_answer,
                sample_answer=question.sample_answer,
                marks=float(
                    question.marks or 0
                ),
                marks_obtained=marks_obtained,
                teacher_comment=(
                    answer.teacher_comment
                ),
                display_order=(
                    question.display_order
                ),
                options=option_responses,
            )
        )

    questions.sort(
        key=lambda item:
        item.display_order
    )

    total_marks = get_assessment_total_marks(
        assessment
    )

    score_summary = get_submission_score_summary(
        assessment,
        submission.answers,
    )

    marks_obtained = score_summary[
        "marks_obtained"
    ]

    score_percentage = None

    feedback = submission.feedback
    if (
        submission.status
        == AssessmentSubmissionStatus.GRADED
        and submission.marks_obtained is not None
    ):

        marks_obtained = float(
            submission.marks_obtained
        )
    if submission.result is not None:

        if (
            submission.result.marks_obtained
            is not None
        ):

            marks_obtained = float(
                submission.result.marks_obtained
            )

        if (
            submission.result.percentage
            is not None
        ):

            score_percentage = float(
                submission.result.percentage
            )

        if submission.result.feedback:

            feedback = (
                submission.result.feedback
            )

    if (
        score_percentage is None
        and marks_obtained is not None
        and total_marks > 0
    ):

        score_percentage = round(
            (
                marks_obtained
                / total_marks
            )
            * 100,
            2,
        )

    objective_score = score_summary[
        "objective_score"
    ]

    objective_max = score_summary[
        "objective_max"
    ]

    descriptive_score = score_summary[
        "descriptive_score"
    ]

    descriptive_max = score_summary[
        "descriptive_max"
    ]

    result_status = None

    if submission.result is not None:

        result_status = get_enum_value(
            submission.result.status
        )

    return SubmissionDetailResponse(
        submission_id=submission.id,
        student_name=student_name,
        student_email=student_email,
        assessment_id=assessment.id,
        assessment_title=assessment.title,
        assessment_description=(
            assessment.description
        ),
        assessment_type=get_enum_value(
            assessment.assessment_type
        ),
        evaluation_method=get_enum_value(
            assessment.evaluation_method
        ),
        passing_score=float(
            assessment.passing_score or 0
        ),
        objective_score=objective_score,
        objective_max=objective_max,
        descriptive_score=descriptive_score,
        descriptive_max=descriptive_max,
        total_marks=total_marks,
        marks_obtained=marks_obtained,
        score_percentage=score_percentage,
        feedback=feedback,
        status=get_enum_value(
            submission.status
        ),
        result_status=result_status,
        questions=questions,
    )

def save_question_evaluation_service(
    db: Session,
    submission_id: str,
    question_id: str,
    payload: QuestionEvaluationRequest,
    current_user: User,
) -> QuestionEvaluationResponse:

    submission = get_submission_by_id(
        db=db,
        submission_id=submission_id,
    )

    if not submission:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Submission not found.",
        )

    assessment = submission.assessment

    if assessment is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found.",
        )

    if assessment.created_by != current_user.id:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "You are not allowed to evaluate "
                "this submission."
            ),
        )

    if not is_manual_evaluation(
        assessment
    ):

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Manual question evaluation is only "
                "available for manual assessments."
            ),
        )

    if (
        submission.status
        == AssessmentSubmissionStatus.IN_PROGRESS
    ):

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Student has not submitted "
                "this assessment yet."
            ),
        )

    answer: AssessmentAnswer | None = None

    for submission_answer in submission.answers:

        if (
            submission_answer.question_id
            == question_id
        ):

            answer = submission_answer
            break

    if answer is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                "Question does not belong "
                "to this submission."
            ),
        )

    question = answer.question

    if question is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Question not found.",
        )

    max_marks = float(
        question.marks or 0
    )

    marks_obtained = round(
        float(
            payload.marks_obtained
        ),
        2,
    )

    if marks_obtained < 0:

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Marks obtained cannot be negative."
            ),
        )

    if marks_obtained > max_marks:

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Marks obtained cannot be greater "
                f"than {max_marks}"
            ),
        )

    if is_result_published(
        submission.result
    ):
        # Hide the edited result from the student until it is republished;
        # committed together with the answer below.
        submission.result.status = ResultStatus.PENDING

    try:

        answer = save_question_evaluation(
            db=db,
            answer=answer,
            marks_obtained=marks_obtained,
            teacher_comment=(
                payload.teacher_comment
            ),
        )

    except Exception:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Failed to save question evaluation."
            ),
        )

    return QuestionEvaluationResponse(
        message=(
            "Question evaluation saved successfully."
        ),
        submission_id=submission.id,
        question_id=question.id,
        marks_obtained=marks_obtained,
        max_marks=max_marks,
        teacher_comment=(
            answer.teacher_comment
        ),
    )

def run_system_evaluation_service(
    db: Session,
    submission_id: str,
    current_user: User,
) -> ManualEvaluationResponse:

    submission = get_submission_by_id(
        db=db,
        submission_id=submission_id,
    )

    if not submission:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Submission not found.",
        )

    assessment = submission.assessment

    if assessment is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found.",
        )

    if assessment.created_by != current_user.id:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "You are not allowed to evaluate "
                "this submission."
            ),
        )

    if assessment.evaluation_method != EvaluationMethod.SYSTEM:

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "This assessment is configured for "
                "teacher evaluation."
            ),
        )

    if submission.status not in (
        AssessmentSubmissionStatus.SUBMITTED,
        AssessmentSubmissionStatus.AUTO_SUBMITTED,
        AssessmentSubmissionStatus.EVALUATING,
        AssessmentSubmissionStatus.GRADED,
    ):

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "This submission is not ready for "
                "system evaluation."
            ),
        )

    result = run_system_evaluation(
        db,
        submission,
    )

    total_marks = float(
        result.total_marks or 0
    )

    return ManualEvaluationResponse(
        message="System evaluation completed successfully.",
        submission_id=submission.id,
        marks_obtained=round(
            float(
                result.marks_obtained or 0
            ),
            2,
        ),
        total_marks=round(
            total_marks,
            2,
        ),
        score_percentage=round(
            float(
                result.percentage or 0
            ),
            2,
        ),
        status=get_enum_value(
            submission.status
        ),
        feedback=result.feedback,
    )

def finalize_evaluation(
    db: Session,
    submission_id: str,
    payload: FinalEvaluationRequest,
    current_user: User,
) -> ManualEvaluationResponse:

    submission = get_submission_by_id(
        db=db,
        submission_id=submission_id,
    )

    if not submission:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Submission not found.",
        )

    assessment = submission.assessment

    if assessment is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found.",
        )

    if assessment.created_by != current_user.id:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "You are not allowed to evaluate "
                "this submission."
            ),
        )

    if (
        submission.status
        == AssessmentSubmissionStatus.IN_PROGRESS
    ):

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Student has not submitted "
                "this assessment yet."
            ),
        )

    if not submission.answers:

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This submission has no answers.",
        )

    if is_manual_evaluation(
        assessment
    ):

        missing_questions = []

        for answer in submission.answers:

            if answer.question is None:
                continue

            if answer.marks_obtained is None:

                missing_questions.append(
                    answer.question_id
                )

        if missing_questions:

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Please evaluate all questions "
                    "before finalizing. "
                    f"Missing questions: "
                    f"{missing_questions}"
                ),
            )

    objective_score = 0.0
    descriptive_score = 0.0

    objective_max = 0.0
    descriptive_max = 0.0

    if is_descriptive_assessment(
        assessment
    ):

        for answer in submission.answers:

            question = answer.question

            if question is None:
                continue

            question_marks = float(
                question.marks or 0
            )

            descriptive_max += (
                question_marks
            )

            descriptive_score += float(
                answer.marks_obtained or 0
            )

    else:

        for answer in submission.answers:

            question = answer.question

            if question is None:
                continue

            question_marks = float(
                question.marks or 0
            )

            objective_max += (
                question_marks
            )

            objective_score += float(
                answer.marks_obtained or 0
            )

    # The reviewer's only per-question verdict is the marks awarded, so full
    # marks == correct. Without this the result row kept the hardcoded zeros
    # below and the scorecard showed 0 correct for a fully correct submission.
    correct_answers = 0
    incorrect_answers = 0
    unanswered = 0

    for answer in submission.answers:

        question = answer.question

        if question is None:
            continue

        is_correct = is_answer_correct(
            float(question.marks or 0),
            answer.marks_obtained,
        )

        if is_correct is None:
            unanswered += 1
            continue

        answer.is_correct = is_correct

        if is_correct:
            correct_answers += 1
        else:
            incorrect_answers += 1

    objective_score = round(
        objective_score,
        2,
    )

    descriptive_score = round(
        descriptive_score,
        2,
    )

    objective_max = round(
        objective_max,
        2,
    )

    descriptive_max = round(
        descriptive_max,
        2,
    )

    total_marks = get_assessment_total_marks(
        assessment
    )

    total_marks_obtained = round(
        objective_score
        + descriptive_score,
        2,
    )

    if total_marks <= 0:

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Assessment total marks must "
                "be greater than 0."
            ),
        )

    score_percentage = round(
        (
            total_marks_obtained
            / total_marks
        )
        * 100,
        2,
    )

    score_percentage = min(
        max(score_percentage, 0),
        100,
    )

    passed = None

    if assessment.passing_score is not None:

        passed = (
            score_percentage
            >= float(
                assessment.passing_score
            )
        )

    current_time = datetime.now(
        timezone.utc
    )

    feedback = payload.feedback

    submission.marks_obtained = (
        total_marks_obtained
    )

    submission.feedback = feedback

    submission.status = (
        AssessmentSubmissionStatus.GRADED
    )

    submission.graded_at = current_time

    if submission.result is None:

        submission.result = AssessmentResult(
            submission_id=submission.id,
            total_marks=total_marks,
            marks_obtained=total_marks_obtained,
            percentage=score_percentage,
            correct_answers=correct_answers,
            incorrect_answers=incorrect_answers,
            unanswered=unanswered,
            accuracy=score_percentage,
            passed=bool(passed),
            feedback=feedback,
            evaluated_at=current_time,
        )

    submission.result.total_marks = (
        total_marks
    )

    submission.result.marks_obtained = (
        total_marks_obtained
    )

    submission.result.percentage = (
        score_percentage
    )

    submission.result.correct_answers = (
        correct_answers
    )

    submission.result.incorrect_answers = (
        incorrect_answers
    )

    submission.result.unanswered = unanswered

    submission.result.accuracy = score_percentage

    submission.result.feedback = feedback

    submission.result.passed = bool(
        passed
    )

    submission.result.evaluated_at = (
        current_time
    )

    # Edited after publishing: hidden again until the teacher republishes.
    submission.result.status = ResultStatus.PENDING

    try:

        db.add(submission)

        db.commit()

        db.refresh(submission)

    except Exception:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to finalize evaluation.",
        )

    return ManualEvaluationResponse(
        message=(
            "Evaluation finalized successfully."
        ),
        submission_id=submission.id,
        marks_obtained=total_marks_obtained,
        total_marks=total_marks,
        score_percentage=score_percentage,
        status=get_enum_value(
            submission.status
        ),
        feedback=feedback,
    )

def publish_result(
    db: Session,
    submission_id: str,
    current_user: User,
) -> ManualEvaluationResponse:

    submission = get_assessment_result_by_submission_id(
        db=db,
        submission_id=submission_id,
    )

    if not submission:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Submission not found.",
        )

    assessment = submission.assessment

    if assessment is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found.",
        )

    if assessment.created_by != current_user.id:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "You are not allowed to publish "
                "this result."
            ),
        )

    if submission.result is None:

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Cannot publish result for "
                "unevaluated submission."
            ),
        )

    if (
        submission.status
        != AssessmentSubmissionStatus.GRADED
    ):

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Submission must be finalized "
                "before publishing the result."
            ),
        )

    submission.result.status = ResultStatus.PUBLISHED

    try:

        db.add(submission)

        db.commit()

        db.refresh(submission)

    except Exception:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to publish result.",
        )

    total_marks = float(
        submission.result.total_marks or 0
    )

    if total_marks <= 0:

        total_marks = get_assessment_total_marks(
            assessment
        )

    return ManualEvaluationResponse(
        message="Result published successfully.",
        submission_id=submission.id,
        marks_obtained=round(
            float(
                submission.result.marks_obtained
                or 0
            ),
            2,
        ),
        total_marks=round(
            total_marks,
            2,
        ),
        score_percentage=round(
            float(
                submission.result.percentage
                or 0
            ),
            2,
        ),
        status="PUBLISHED",
        feedback=submission.result.feedback,
    )
