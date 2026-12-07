from datetime import datetime
from unittest import result

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.assessment_model import EvaluationMethod
from app.models.assessment_question_model import (
    AssessmentQuestionType,
)


from app.models.assessment_answer_model import (
    AssessmentAnswer,
)
from app.models.assessment_result_model import (
    AssessmentResult,
    ResultStatus,
)
from app.models.assessment_submission_model import (
    AssessmentSubmissionStatus,
)
from app.models.assessment_topic_performance_model import (
    AssessmentTopicPerformance,
    EvaluationSource,
)
from app.models.user_model import User

from app.repository.assessment_grading_repository import (
    get_submission_by_id,
    get_questions_by_assessment_id,
    get_answers_by_submission_id,
    get_assessment_result,
    create_assessment_result,
    get_topic_performances,
    delete_topic_performances,
    create_topic_performance,
)


from app.schemas.assessment_grading_schema import (
    AssessmentResultResponse,
    AssessmentQuestionResultResponse,
    AssessmentTopicPerformanceResponse,
)


class AssessmentGradingService:
    def _is_manual_evaluation(self, submission) -> bool:
        assessment = submission.assessment
        return (
            assessment is not None
            and assessment.evaluation_method == EvaluationMethod.MANUAL
        )

    def _is_empty_timer_submission(self, submission) -> bool:
        return (
            submission.status
            in (
                AssessmentSubmissionStatus.AUTO_SUBMITTED,
                AssessmentSubmissionStatus.GRADED,
                AssessmentSubmissionStatus.FAILED,
            )
            and not submission.answers
            and submission.submitted_at is not None
            and submission.expires_at is not None
            and submission.submitted_at == submission.expires_at
        )

    def grade_submission(
        self,
        db: Session,
        submission_id: str,
    ):

        submission = get_submission_by_id(
            db,
            submission_id,
        )

        if submission is None:
            raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Assessment submission not found.",
    )

        if self._is_empty_timer_submission(submission):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "No answers were submitted for this attempt. "
                    "Please start the assessment again."
                ),
            )

        # The teacher's chosen evaluation method decides who grades.
        if self._is_manual_evaluation(submission):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This assessment must be evaluated by the teacher.",
            )

        if submission.status not in [
            AssessmentSubmissionStatus.SUBMITTED,
            AssessmentSubmissionStatus.AUTO_SUBMITTED,
        ]:
            if submission.status == AssessmentSubmissionStatus.GRADED:
                return submission

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Assessment is not ready for grading.",
            )

        try:

            submission.status = (
                AssessmentSubmissionStatus.EVALUATING
            )

            db.flush()

            questions = get_questions_by_assessment_id(
                db,
                submission.assessment_id,
            )

            answers = get_answers_by_submission_id(
                db,
                submission.id,
            )

            answers_map = {
                answer.question_id: answer
                for answer in answers
            }

            total_marks = 0
            marks_obtained = 0

            correct_answers = 0
            incorrect_answers = 0
            unanswered = 0

            topic_data = {}

            for question in questions:

                # Story 4 automatically grades objective questions only.
                if question.question_type not in [
                    AssessmentQuestionType.MCQ,
                    AssessmentQuestionType.TRUE_FALSE,
                    AssessmentQuestionType.MULTIPLE_ANSWER,
                    ]:
                    continue

                total_marks += float(
                    question.marks
                )

                answer = answers_map.get(
                    question.id
                )

                if answer is None:
                    unanswered += 1

                    self.add_topic_result(
                        topic_data,
                        question,
                        None,
                        False,
                    )

                    continue

                is_correct = self.evaluate_objective_answer(
                    question,
                    answer,
                )

                if is_correct:
                    question_marks = float(
                        question.marks
                    )

                    answer.is_correct = True
                    answer.marks_obtained = (
                        question_marks
                    )

                    marks_obtained += (
                        question_marks
                    )

                    correct_answers += 1

                else:
                    answer.is_correct = False
                    answer.marks_obtained = 0

                    incorrect_answers += 1

                self.add_topic_result(
                    topic_data,
                    question,
                    answer,
                    is_correct,
                )

            percentage = self.calculate_percentage(
                marks_obtained,
                total_marks,
            )

            accuracy = self.calculate_accuracy(
                correct_answers,
                incorrect_answers,
                unanswered,
            )

            passed = self.calculate_passed(
                db,
                submission.assessment_id,
                percentage,
            )

            result = get_assessment_result(
                db,
                submission.id,
            )

            if result is None:

                result = AssessmentResult(
                    submission_id=submission.id,
                    total_marks=total_marks,
                    marks_obtained=marks_obtained,
                    percentage=percentage,
                    correct_answers=correct_answers,
                    incorrect_answers=incorrect_answers,
                    unanswered=unanswered,
                    accuracy=accuracy,
                    passed=passed,
                    time_taken_seconds=(
                        self.calculate_time_taken(
                            submission
                        )
                    ),
                    evaluated_at=datetime.utcnow(),
                    # No teacher review step for system-graded attempts.
                    status=ResultStatus.PUBLISHED,
                )

                create_assessment_result(
                    db,
                    result,
                )

            else:

                result.total_marks = total_marks
                result.marks_obtained = marks_obtained
                result.percentage = percentage
                result.correct_answers = (
                    correct_answers
                )
                result.incorrect_answers = (
                    incorrect_answers
                )
                result.unanswered = unanswered
                result.accuracy = accuracy
                result.passed = passed
                result.time_taken_seconds = (
                    self.calculate_time_taken(
                        submission
                    )
                )
                result.evaluated_at = (
                    datetime.utcnow()
                )

            submission.marks_obtained = (
                marks_obtained
            )

            submission.graded_at = (
                datetime.utcnow()
            )

            submission.status = (
                AssessmentSubmissionStatus.GRADED
            )

            self.save_topic_performance(
                db,
                submission.id,
                topic_data,
            )

            db.commit()

            db.refresh(submission)

            return submission

        except Exception:

            db.rollback()

            submission.status = (
                AssessmentSubmissionStatus.FAILED
            )

            db.commit()

            raise

    def evaluate_objective_answer(
        self,
        question,
        answer: AssessmentAnswer,
    ) -> bool:

        correct_options = [
            option
            for option in question.options
            if option.is_correct
        ]

        correct_option_ids = {
            option.id
            for option in correct_options
        }

        selected_option_ids = set()

        if answer.selected_option_id:
            selected_option_ids.add(
                answer.selected_option_id
            )

        for selected_option in (
            answer.selected_options
        ):
            selected_option_ids.add(
                selected_option.assessment_question_option_id
            )

        return (
            selected_option_ids
            == correct_option_ids
        )

    def calculate_percentage(
        self,
        marks_obtained: float,
        total_marks: float,
    ) -> float:

        if total_marks <= 0:
            return 0.0

        percentage = (
            marks_obtained
            / total_marks
        ) * 100

        return round(
            percentage,
            2,
        )

    def calculate_accuracy(
        self,
        correct_answers: int,
        incorrect_answers: int,
        unanswered: int,
    ) -> float:

        total_questions = (
            correct_answers
            + incorrect_answers
            + unanswered
        )

        if total_questions <= 0:
            return 0.0

        accuracy = (
            correct_answers
            / total_questions
        ) * 100

        return round(
            accuracy,
            2,
        )

    def calculate_passed(
        self,
        db: Session,
        assessment_id: str,
        percentage: float,
    ) -> bool:

        from app.models.assessment_model import (
            Assessment,
        )

        Assessment = (
            db.query(Assessment)
            .filter(
                Assessment.id
                == assessment_id
            )
            .first()
        )

        if Assessment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment not found.",
            )

        if Assessment.passing_score is None:
            return False

        return percentage >= float(
            Assessment.passing_score
        )

    def calculate_time_taken(
        self,
        submission,
    ) -> int | None:

        if (
            submission.started_at is None
            or submission.submitted_at is None
        ):
            return None

        time_taken = (
            submission.submitted_at
            - submission.started_at
        )

        return int(
            time_taken.total_seconds()
        )

    def add_topic_result(
        self,
        topic_data: dict,
        question,
        answer,
        is_correct: bool,
    ) -> None:

        topic_id = question.topic_id

        if topic_id not in topic_data:

            topic_data[topic_id] = {
                "question_count": 0,
                "attempted_count": 0,
                "correct_count": 0,
                "total_marks": 0.0,
                "marks_obtained": 0.0,
                "time_spent_seconds": 0,
            }

        topic = topic_data[
            topic_id
        ]

        question_marks = float(
            question.marks
        )

        topic["question_count"] += 1

        topic["total_marks"] += (
            question_marks
        )

        if answer is not None:

            topic["attempted_count"] += 1

            if is_correct:
                topic["correct_count"] += 1

                topic["marks_obtained"] += (
                    question_marks
                )

            if answer.time_taken_seconds:
                topic[
                    "time_spent_seconds"
                ] += answer.time_taken_seconds

    def save_topic_performance(
        self,
        db: Session,
        submission_id: str,
        topic_data: dict,
    ) -> None:

        delete_topic_performances(
            db,
            submission_id,
        )

        for topic_id, data in (
            topic_data.items()
        ):

            performance_percentage = (
                self.calculate_percentage(
                    data["marks_obtained"],
                    data["total_marks"],
                )
            )

            accuracy_percentage = 0.0

            if data["attempted_count"] > 0:

                accuracy_percentage = round(
                    (
                        data["correct_count"]
                        / data["attempted_count"]
                    )
                    * 100,
                    2,
                )

            performance = (
                AssessmentTopicPerformance(
                    submission_id=submission_id,
                    topic_id=topic_id,
                    question_count=data[
                        "question_count"
                    ],
                    attempted_count=data[
                        "attempted_count"
                    ],
                    correct_count=data[
                        "correct_count"
                    ],
                    total_marks=data[
                        "total_marks"
                    ],
                    marks_obtained=data[
                        "marks_obtained"
                    ],
                    performance_percentage=(
                        performance_percentage
                    ),
                    mastery_percentage=None,
                    accuracy_percentage=(
                        accuracy_percentage
                    ),
                    confidence=None,
                    evidence=None,
                    time_spent_seconds=data[
                        "time_spent_seconds"
                    ],
                    evaluation_source=(
                        EvaluationSource.SYSTEM
                    ),
                    evaluated_at=datetime.utcnow(),
                )
            )

            create_topic_performance(
                db,
                performance,
            )


    def get_student_result(
        self,
        db: Session,
        current_user: User,
        submission_id: str,
    ) -> AssessmentResultResponse:

        submission = get_submission_by_id(
            db,
            submission_id,
        )

        if submission is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment attempt not found.",
            )

        self.validate_student_access(
            submission,
            current_user,
        )

        if self._is_empty_timer_submission(submission):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "No answers were submitted for this attempt. "
                    "Please start the assessment again."
                ),
            )

        # Grade the submission if it has not been graded yet
        if submission.status in [
            AssessmentSubmissionStatus.SUBMITTED,
            AssessmentSubmissionStatus.AUTO_SUBMITTED,
        ]:

            if not self._is_manual_evaluation(submission):
                self.grade_submission(
                    db=db,
                    submission_id=submission.id,
                )

            submission = get_submission_by_id(
                db,
                submission_id,
            )

        elif submission.status == AssessmentSubmissionStatus.IN_PROGRESS:

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Assessment has not been submitted yet.",
            )

        elif submission.status == AssessmentSubmissionStatus.FAILED:

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Assessment grading failed.",
            )

        result = get_assessment_result(
            db,
            submission.id,
        )

        if result is None or result.status != ResultStatus.PUBLISHED:
            if result is not None or self._is_manual_evaluation(submission):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Your assessment has been submitted and is waiting for teacher evaluation.",
                )

            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Assessment result could not be generated.",
            )

        questions = (
            get_questions_by_assessment_id(
                db,
                submission.assessment_id,
            )
        )

        answers = get_answers_by_submission_id(
            db,
            submission.id,
        )

        answers_map = {
            answer.question_id: answer
            for answer in answers
        }

        question_results = []

        for question in questions:

            answer = answers_map.get(
                question.id
            )

            selected_option_ids = []

            if answer:

                for selected_option in (
                    answer.selected_options
                ):
                    selected_option_ids.append(
                        selected_option.assessment_question_option_id
                    )

            question_results.append(
                AssessmentQuestionResultResponse(
                    question_id=question.id,
                    question=question.question,
                    topic_id=question.topic_id,
                    question_type=(
                        question.question_type.value
                        if question.question_type
                        else ""
                    ),
                    selected_option_id=(
                        answer.selected_option_id
                        if answer
                        else None
                    ),
                    selected_option_ids=(
                        selected_option_ids
                    ),
                    is_correct=(
                        answer.is_correct
                        if answer
                        else None
                    ),
                    marks=float(
                        question.marks
                    ),
                    marks_obtained=(
                        float(
                            answer.marks_obtained
                        )
                        if answer
                        else 0.0
                    ),
                )
            )

        topic_performances = (
            get_topic_performances(
                db,
                submission.id,
            )
        )

        topic_results = []

        for performance in (
            topic_performances
        ):

            topic_results.append(
                AssessmentTopicPerformanceResponse(
                    topic_id=performance.topic_id,
                    question_count=(
                        performance.question_count
                    ),
                    attempted_count=(
                        performance.attempted_count
                    ),
                    correct_count=(
                        performance.correct_count
                    ),
                    total_marks=float(
                        performance.total_marks
                    ),
                    marks_obtained=float(
                        performance.marks_obtained
                    ),
                    performance_percentage=float(
                        performance.performance_percentage
                    ),
                    accuracy_percentage=(
                        float(
                            performance.accuracy_percentage
                        )
                        if performance.accuracy_percentage
                        is not None
                        else None
                    ),
                    time_spent_seconds=(
                        performance.time_spent_seconds
                    ),
                )
            )

        return AssessmentResultResponse(
            submission_id=submission.id,
            total_marks=float(
                result.total_marks
            ),
            marks_obtained=float(
                result.marks_obtained
            ),
            percentage=float(
                result.percentage
            ),
            correct_answers=(
                result.correct_answers
            ),
            incorrect_answers=(
                result.incorrect_answers
            ),
            unanswered=result.unanswered,
            accuracy=float(
                result.accuracy
            ),
            passed=result.passed,
            time_taken_seconds=(
                result.time_taken_seconds
            ),
            feedback=result.feedback,
            evaluated_at=result.evaluated_at,
            questions=question_results,
            topic_performances=topic_results,
        )

    def validate_student_access(
        self,
        submission,
        current_user: User,
    ) -> None:

        if (
            submission.student.user_id
            != current_user.id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not allowed to view this result.",
            )
