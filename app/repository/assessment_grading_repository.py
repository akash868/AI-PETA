from sqlalchemy.orm import Session

from app.models.assessment_answer_model import (
    AssessmentAnswer,
)
from app.models.assessment_question_model import (
    AssessmentQuestion,
)
from app.models.assessment_result_model import (
    AssessmentResult,
)
from app.models.assessment_submission_model import (
    AssessmentSubmission,
)
from app.models.assessment_topic_performance_model import (
    AssessmentTopicPerformance,
)


def get_submission_by_id(
    db: Session,
    submission_id: str,
) -> AssessmentSubmission | None:

    return (
        db.query(AssessmentSubmission)
        .filter(
            AssessmentSubmission.id
            == submission_id
        )
        .first()
    )


def get_questions_by_assessment_id(
    db: Session,
    assessment_id: str,
) -> list[AssessmentQuestion]:

    return (
        db.query(AssessmentQuestion)
        .filter(
            AssessmentQuestion.assessment_id
            == assessment_id
        )
        .order_by(
            AssessmentQuestion.display_order.asc()
        )
        .all()
    )


def get_answers_by_submission_id(
    db: Session,
    submission_id: str,
) -> list[AssessmentAnswer]:

    return (
        db.query(AssessmentAnswer)
        .filter(
            AssessmentAnswer.submission_id
            == submission_id
        )
        .all()
    )


def get_answer_by_question_id(
    db: Session,
    submission_id: str,
    question_id: str,
) -> AssessmentAnswer | None:

    return (
        db.query(AssessmentAnswer)
        .filter(
            AssessmentAnswer.submission_id
            == submission_id,
            AssessmentAnswer.question_id
            == question_id,
        )
        .first()
    )


def get_assessment_result(
    db: Session,
    submission_id: str,
) -> AssessmentResult | None:

    return (
        db.query(AssessmentResult)
        .filter(
            AssessmentResult.submission_id
            == submission_id
        )
        .first()
    )


def create_assessment_result(
    db: Session,
    result: AssessmentResult,
) -> AssessmentResult:

    db.add(result)

    return result


def get_topic_performances(
    db: Session,
    submission_id: str,
) -> list[AssessmentTopicPerformance]:

    return (
        db.query(AssessmentTopicPerformance)
        .filter(
            AssessmentTopicPerformance.submission_id
            == submission_id
        )
        .all()
    )


def delete_topic_performances(
    db: Session,
    submission_id: str,
) -> None:

    (
        db.query(AssessmentTopicPerformance)
        .filter(
            AssessmentTopicPerformance.submission_id
            == submission_id
        )
        .delete(
            synchronize_session=False
        )
    )


def create_topic_performance(
    db: Session,
    performance: AssessmentTopicPerformance,
) -> AssessmentTopicPerformance:

    db.add(performance)

    return performance