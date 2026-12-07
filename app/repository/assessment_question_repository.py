from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.assessment_model import Assessment
from app.models.assessment_answer_model import AssessmentAnswer
from app.models.assessment_answer_option_model import AssessmentAnswerOption
from app.models.assessment_question_model import AssessmentQuestion
from app.models.assessment_question_option_model import AssessmentQuestionOption
from app.models.topic_model import Topic

def get_assessment_by_id(
    db: Session,
    assessment_id: str,
) -> Assessment | None:
    return (
        db.query(Assessment)
        .filter(Assessment.id == assessment_id)
        .first()
    )


def get_questions_for_assessment(
    db: Session,
    assessment_id: str,
) -> list[AssessmentQuestion]:
    return (
        db.query(AssessmentQuestion)
        .options(joinedload(AssessmentQuestion.options))
        .filter(AssessmentQuestion.assessment_id == assessment_id)
        .order_by(AssessmentQuestion.display_order.asc())
        .all()
    )


def get_next_display_order(
    db: Session,
    assessment_id: str,
) -> int:
    current_max = (
        db.query(func.max(AssessmentQuestion.display_order))
        .filter(AssessmentQuestion.assessment_id == assessment_id)
        .scalar()
    )

    return (current_max or 0) + 1


def get_question_by_id(
    db: Session,
    question_id: str,
) -> AssessmentQuestion | None:
    return (
        db.query(AssessmentQuestion)
        .options(joinedload(AssessmentQuestion.options))
        .filter(AssessmentQuestion.id == question_id)
        .first()
    )


def create_question(
    db: Session,
    assessment_id: str,
    topic_id:str,
    question_type,
    question_text: str,
    marks: float,
    difficulty,
    sample_answer: str | None,
    display_order: int,
) -> AssessmentQuestion:
    question = AssessmentQuestion(
        assessment_id=assessment_id,
        topic_id=topic_id,
        question_type=question_type,
        question=question_text,
        marks=marks,
        difficulty=difficulty,
        sample_answer=sample_answer,
        display_order=display_order,
    )

    db.add(question)
    db.flush()

    return question

def get_topic_by_id(
    db: Session,
    topic_id: str,
):
    return db.query(Topic).filter(
        Topic.id == topic_id
    ).first()

def replace_question_options(
    db: Session,
    question: AssessmentQuestion,
    options: list[tuple[str, bool]],
):
    # Delete existing options
    db.query(AssessmentQuestionOption).filter(
        AssessmentQuestionOption.assessment_question_id == question.id
    ).delete()

    for index, (option_text, is_correct) in enumerate(options, start=1):
        option = AssessmentQuestionOption(
            assessment_question_id=question.id,
            option_text=option_text,
            is_correct=is_correct,
            display_order=index,
        )

        db.add(option)

def update_question_fields(
    db: Session,
    question: AssessmentQuestion,
    question_type,
    question_text: str,
    topic_id:str,
    marks: float,
    difficulty,
    sample_answer: str | None,
) -> AssessmentQuestion:
    question.question_type = question_type
    question.question = question_text
    question.marks = marks
    question.difficulty = difficulty
    question.sample_answer = sample_answer
    question.topic_id = topic_id

    db.add(question)
    db.flush()

    return question


def delete_question(
    db: Session,
    question: AssessmentQuestion,
) -> None:
    option_ids = [
        option_id
        for (option_id,) in (
            db.query(AssessmentQuestionOption.id)
            .filter(
                AssessmentQuestionOption.assessment_question_id
                == question.id
            )
            .all()
        )
    ]
    answer_ids = [
        answer_id
        for (answer_id,) in (
            db.query(AssessmentAnswer.id)
            .filter(AssessmentAnswer.question_id == question.id)
            .all()
        )
    ]

    if answer_ids:
        db.query(AssessmentAnswerOption).filter(
            AssessmentAnswerOption.assessment_answer_id.in_(answer_ids)
        ).delete(synchronize_session=False)

    if option_ids:
        db.query(AssessmentAnswerOption).filter(
            AssessmentAnswerOption.assessment_question_option_id.in_(
                option_ids
            )
        ).delete(synchronize_session=False)

        db.query(AssessmentAnswer).filter(
            AssessmentAnswer.selected_option_id.in_(option_ids)
        ).update(
            {AssessmentAnswer.selected_option_id: None},
            synchronize_session=False,
        )

    if answer_ids:
        db.query(AssessmentAnswer).filter(
            AssessmentAnswer.id.in_(answer_ids)
        ).delete(synchronize_session=False)

    db.delete(question)
    db.flush()


def resequence_questions(
    db: Session,
    assessment_id: str,
) -> None:
    questions = (
        db.query(AssessmentQuestion)
        .filter(AssessmentQuestion.assessment_id == assessment_id)
        .order_by(AssessmentQuestion.display_order.asc())
        .all()
    )

    for index, question in enumerate(questions, start=1):
        if question.display_order != index:
            question.display_order = index
            db.add(question)

    db.flush()


def recompute_assessment_totals(
    db: Session,
    assessment: Assessment,
) -> tuple[int, float]:
    total_questions, total_marks = (
        db.query(
            func.count(AssessmentQuestion.id),
            func.coalesce(func.sum(AssessmentQuestion.marks), 0),
        )
        .filter(AssessmentQuestion.assessment_id == assessment.id)
        .first()
    )

    assessment.total_marks = float(total_marks or 0)
    db.add(assessment)
    db.flush()

    return int(total_questions or 0), float(total_marks or 0)
