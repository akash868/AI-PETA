from datetime import datetime

from sqlalchemy.orm import Session, joinedload

from app.models.assessment_model import Assessment
from app.models.assessment_answer_model import AssessmentAnswer
from app.models.assessment_answer_option_model import AssessmentAnswerOption
from app.models.assessment_question_model import AssessmentQuestion
from app.models.assessment_submission_model import (
    AssessmentSubmission,
    AssessmentSubmissionStatus,
)
from app.models.student_profile_model import StudentProfile


def get_assessment_by_id(
    db: Session,
    assessment_id: str,
) -> Assessment | None:

    return (
        db.query(Assessment)
        .filter(
            Assessment.id == assessment_id,
        )
        .first()
    )


def get_assessment_submissions(
    db: Session,
    assessment_id: str,
) -> list[AssessmentSubmission]:

    return (
        db.query(AssessmentSubmission)
        .options(
            # Student -> User
            joinedload(
                AssessmentSubmission.student
            ).joinedload(
                StudentProfile.user
            ),

            # Result
            joinedload(
                AssessmentSubmission.result
            ),

            # Assessment
            joinedload(
                AssessmentSubmission.assessment
            ),
        )
        .filter(
            AssessmentSubmission.assessment_id == assessment_id,
            AssessmentSubmission.status.in_(
                [
                    AssessmentSubmissionStatus.SUBMITTED,
                    AssessmentSubmissionStatus.AUTO_SUBMITTED,
                    AssessmentSubmissionStatus.EVALUATING,
                    AssessmentSubmissionStatus.GRADED,
                ]
            ),
        )
        .order_by(
            AssessmentSubmission.submitted_at.desc()
        )
        .all()
    )


def get_submission_by_id(
    db: Session,
    submission_id: str,
) -> AssessmentSubmission | None:

    return (
        db.query(AssessmentSubmission)
        .options(
            # ---------------------------------------------------------
            # Student -> User
            # ---------------------------------------------------------
            joinedload(
                AssessmentSubmission.student
            ).joinedload(
                StudentProfile.user
            ),

            # ---------------------------------------------------------
            # Assessment
            # ---------------------------------------------------------
            joinedload(
                AssessmentSubmission.assessment
            ),

            # ---------------------------------------------------------
            # Answers -> Question
            #                  -> Question Options
            # ---------------------------------------------------------
            joinedload(
                AssessmentSubmission.answers
            )
            .joinedload(
                AssessmentAnswer.question
            )
            .joinedload(
                AssessmentQuestion.options
            ),

            # ---------------------------------------------------------
            # Answers -> Selected single option
            # ---------------------------------------------------------
            joinedload(
                AssessmentSubmission.answers
            )
            .joinedload(
                AssessmentAnswer.selected_option
            ),

            # ---------------------------------------------------------
            # Answers -> Selected multiple options
            #                         -> Question Option
            # ---------------------------------------------------------
            joinedload(
                AssessmentSubmission.answers
            )
            .joinedload(
                AssessmentAnswer.selected_options
            )
            .joinedload(
                AssessmentAnswerOption.question_option
            ),

            # ---------------------------------------------------------
            # Result
            # ---------------------------------------------------------
            joinedload(
                AssessmentSubmission.result
            ),
        )
        .filter(
            AssessmentSubmission.id == submission_id,
        )
        .first()
    )


def save_question_evaluation(
    db: Session,
    answer: AssessmentAnswer,
    marks_obtained: float,
    teacher_comment: str | None,
) -> AssessmentAnswer:

    answer.marks_obtained = marks_obtained
    answer.teacher_comment = teacher_comment

    db.commit()
    db.refresh(answer)

    return answer


def save_manual_evaluation(
    db: Session,
    submission: AssessmentSubmission,
    marks_obtained: float,
    score_percentage: float,
    feedback: str | None,
) -> AssessmentSubmission:

    current_time = datetime.now()

    # ---------------------------------------------------------
    # Submission
    # ---------------------------------------------------------

    submission.marks_obtained = marks_obtained
    submission.feedback = feedback
    submission.status = AssessmentSubmissionStatus.GRADED
    submission.graded_at = current_time

    # ---------------------------------------------------------
    # Result
    # ---------------------------------------------------------

    if submission.result is not None:

        submission.result.total_marks = (
            submission.assessment.total_marks
        )

        submission.result.marks_obtained = (
            marks_obtained
        )

        submission.result.percentage = (
            score_percentage
        )

        submission.result.feedback = feedback

        submission.result.evaluated_at = (
            current_time
        )

        # -----------------------------------------------------
        # Pass / Fail
        # -----------------------------------------------------

        if submission.assessment.passing_score is not None:

            submission.result.passed = (
                score_percentage
                >= float(
                    submission.assessment.passing_score
                )
            )

    db.commit()
    db.refresh(submission)

    return submission


def get_assessment_result_by_submission_id(
    db: Session,
    submission_id: str,
) -> AssessmentSubmission | None:

    return (
        db.query(AssessmentSubmission)
        .options(
            joinedload(
                AssessmentSubmission.assessment
            ),

            joinedload(
                AssessmentSubmission.result
            ),
        )
        .filter(
            AssessmentSubmission.id == submission_id,
        )
        .first()
    )