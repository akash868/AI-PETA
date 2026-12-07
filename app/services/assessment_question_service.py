from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.assessment_model import Assessment, AssessmentStatus
from app.models.assessment_question_model import (
    AssessmentQuestion,
    AssessmentQuestionType,
)
from app.models.user_model import User

from app.repository.assessment_question_repository import (
    create_question,
    delete_question,
    get_assessment_by_id,
    get_next_display_order,
    get_question_by_id,
    get_questions_for_assessment,
    recompute_assessment_totals,
    replace_question_options,
    resequence_questions,
    update_question_fields,
    get_topic_by_id,
)

from app.schemas.assessment_question_schema import (
    AssessmentReviewResponse,
    AssessmentStatusResponse,
    AssessmentTotalsResponse,
    AssessmentQuestionCreateRequest,
    AssessmentQuestionCreateResponse,
    AssessmentQuestionListResponse,
    AssessmentQuestionResponse,
    AssessmentQuestionUpdateRequest,
    ReviewQuestionSummary,
)


# ============================================================
# Ownership Helpers
# ============================================================

def get_owned_assessment(
    db: Session,
    current_user: User,
    assessment_id: str,
) -> Assessment:
    """
    Get an Assessment and make sure it belongs to the current user.
    """

    assessment = get_assessment_by_id(db, assessment_id)

    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assessment not found.",
        )

    if assessment.created_by != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this assessment.",
        )

    return assessment


def get_owned_question(
    db: Session,
    current_user: User,
    question_id: str,
) -> AssessmentQuestion:
    """
    Get a question and make sure its parent Assessment
    belongs to the current user.
    """

    question = get_question_by_id(db, question_id)

    if question is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Question not found.",
        )

    get_owned_assessment(
        db,
        current_user,
        question.assessment_id,
    )

    return question


# ============================================================
# Response Helpers
# ============================================================

def build_question_response(
    question: AssessmentQuestion,
) -> AssessmentQuestionResponse:

    topic_name = (question.topic.name if question.topic else None
    )
    response = AssessmentQuestionResponse.model_validate(question)
    response.topic_name = topic_name
    return response


MAX_TOTAL_MARKS = 100


def ensure_total_marks_within_limit(total_marks: float) -> None:
    """
    Reject a change that pushes the assessment past MAX_TOTAL_MARKS.
    Called inside the try block so the caller's rollback undoes it.
    """

    if float(total_marks) > MAX_TOTAL_MARKS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Total marks for an assessment cannot exceed "
                f"{MAX_TOTAL_MARKS}."
            ),
        )


def build_totals_response(
    assessment_id: str,
    total_questions: int,
    total_marks: float,
) -> AssessmentTotalsResponse:
    return AssessmentTotalsResponse(
        assessment_id=assessment_id,
        total_questions=total_questions,
        total_marks=float(total_marks),
    )


# ============================================================
# Option Helper
# ============================================================

def _resolve_options_for_type(
    payload: (
        AssessmentQuestionCreateRequest
        | AssessmentQuestionUpdateRequest
    ),
) -> list[tuple[str, bool]]:
    """
    Convert request options into the format expected by the repository.

    Pydantic already validates:
    - MCQ option count
    - Multiple Answer option count
    - Correct answer count
    - True/False rules
    - Descriptive rules
    """

    if payload.question_type in (
        AssessmentQuestionType.MCQ,
        AssessmentQuestionType.MULTIPLE_ANSWER,
    ):
        return [
            (
                option.option_text,
                option.is_correct,
            )
            for option in (payload.options or [])
        ]

    if payload.question_type == AssessmentQuestionType.TRUE_FALSE:
        return [
            ("True", payload.correct_answer is True),
            ("False", payload.correct_answer is False),
        ]

    return []


# ============================================================
# Add Question
# ============================================================

def add_question_service(
    db: Session,
    current_user: User,
    assessment_id: str,
    payload: AssessmentQuestionCreateRequest,
) -> AssessmentQuestionCreateResponse:

    assessment = get_owned_assessment(
        db,
        current_user,
        assessment_id,
    )
    topic = get_topic_by_id(
        db,
        payload.topic_id,
    )

    if topic is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topic not found.",
        )
    # If this logic is needed, uncomment this section. this will ensure that the topic belongs to the same course as the assessment.
    # if topic.course_id != assessment.course_id:
    #     raise HTTPException(
    #         status_code=status.HTTP_400_BAD_REQUEST,
    #         detail="Topic does not belong to this course.",
    #     )
    
    try:
        display_order = get_next_display_order(
            db,
            assessment.id,
        )

        question = create_question(
            db,
            assessment_id=assessment.id,
            topic_id=payload.topic_id,
            question_type=payload.question_type,
            question_text=payload.question_text,
            marks=payload.marks,
            difficulty=payload.difficulty,
            sample_answer=payload.sample_answer,
            display_order=display_order,
        )

        options = _resolve_options_for_type(payload)

        if options:
            replace_question_options(
                db,
                question,
                options,
            )

        total_questions, total_marks = recompute_assessment_totals(
            db,
            assessment,
        )

        ensure_total_marks_within_limit(total_marks)

        db.commit()
        db.refresh(question)

    except Exception:
        db.rollback()
        raise

    return AssessmentQuestionCreateResponse(
        **build_question_response(question).model_dump(),
        totals=build_totals_response(
            assessment.id,
            total_questions,
            total_marks,
        ),
    )

# ============================================================
# List Questions
# ============================================================

def list_questions_service(
    db: Session,
    current_user: User,
    assessment_id: str,
) -> AssessmentQuestionListResponse:

    assessment = get_owned_assessment(
        db,
        current_user,
        assessment_id,
    )

    questions = get_questions_for_assessment(
        db,
        assessment.id,
    )

    return AssessmentQuestionListResponse(
        assessment_id=assessment.id,
        title=assessment.title,
        assessment_type=assessment.assessment_type,
        course_id=assessment.course_id,
        subject_id=assessment.subject_id,
        course_name=assessment.course.title if assessment.course else None,
        subject_name=assessment.subject.name if assessment.subject else None,
        difficulty=assessment.difficulty,
        evaluation_method=assessment.evaluation_method,
        description=assessment.description,
        duration_minutes=assessment.duration_minutes,
        passing_score=assessment.passing_score,
        max_attempts=assessment.max_attempts,
        due_date=assessment.due_date,
        status=assessment.status,
        startDate=assessment.start_date,
        total_questions=len(questions),
        total_marks=float(assessment.total_marks or 0),
        questions=[
            build_question_response(question)
            for question in questions
        ],
    )


# ============================================================
# Get Question By ID
# ============================================================

def get_question_service(
    db: Session,
    current_user: User,
    question_id: str,
) -> AssessmentQuestionResponse:

    question = get_owned_question(
        db,
        current_user,
        question_id,
    )

    return build_question_response(question)


# ============================================================
# Update Question
# ============================================================

def update_question_service(
    db: Session,
    current_user: User,
    question_id: str,
    payload: AssessmentQuestionUpdateRequest,
) -> AssessmentQuestionCreateResponse:

    question = get_owned_question(
        db,
        current_user,
        question_id,
    )

    assessment = get_owned_assessment(
        db,
        current_user,
        question.assessment_id,
    )
    topic = get_topic_by_id(
        db,
        payload.topic_id,
    )

    if topic is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topic not found.",
        )
        
    try:
        update_question_fields(
            db,
            question,
            question_type=payload.question_type,
            question_text=payload.question_text,
            topic_id=payload.topic_id,
            marks=payload.marks,
            difficulty=payload.difficulty,
            sample_answer=payload.sample_answer,
        )

        options = _resolve_options_for_type(payload)

        replace_question_options(
            db,
            question,
            options,
        )

        total_questions, total_marks = recompute_assessment_totals(
            db,
            assessment,
        )

        ensure_total_marks_within_limit(total_marks)

        db.commit()
        db.refresh(question)

    except Exception:
        db.rollback()
        raise

    return AssessmentQuestionCreateResponse(
        **build_question_response(question).model_dump(),
        totals=build_totals_response(
            assessment.id,
            total_questions,
            total_marks,
        ),
    )


# ============================================================
# Delete Question
# ============================================================

def delete_question_service(
    db: Session,
    current_user: User,
    question_id: str,
) -> AssessmentTotalsResponse:

    question = get_owned_question(
        db,
        current_user,
        question_id,
    )

    assessment = get_owned_assessment(
        db,
        current_user,
        question.assessment_id,
    )

    try:
        delete_question(
            db,
            question,
        )

        resequence_questions(
            db,
            assessment.id,
        )

        total_questions, total_marks = recompute_assessment_totals(
            db,
            assessment,
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    return build_totals_response(
        assessment.id,
        total_questions,
        total_marks,
    )


# ============================================================
# Review Assessment
# ============================================================

def _build_answer_summary(
    question: AssessmentQuestion,
) -> str:

    if question.question_type == AssessmentQuestionType.DESCRIPTIVE:
        return question.sample_answer or "Manual grading required"

    correct_options = [
        option.option_text
        for option in question.options
        if option.is_correct
    ]

    return ", ".join(correct_options) if correct_options else "-"


def review_assessment_service(
    db: Session,
    current_user: User,
    assessment_id: str,
) -> AssessmentReviewResponse:

    assessment = get_owned_assessment(
        db,
        current_user,
        assessment_id,
    )

    questions = get_questions_for_assessment(
        db,
        assessment.id,
    )

    total_marks = sum(
        float(question.marks)
        for question in questions
    )

    return AssessmentReviewResponse(
        assessment_id=assessment.id,
        title=assessment.title,
        description=assessment.description,
        course=assessment.course.title
        if assessment.course
        else None,
        assessment_type=assessment.assessment_type,
        subject=assessment.subject.name
        if assessment.subject
        else None,
        difficulty=assessment.difficulty,
        duration_minutes=assessment.duration_minutes,
        passing_score=assessment.passing_score,
        max_attempts=assessment.max_attempts,
        due_date=assessment.due_date,
        evaluation_type=assessment.evaluation_method,
        shuffle_questions=assessment.shuffle_questions,
        shuffle_answers=assessment.shuffle_answers,
        status=assessment.status,
        total_questions=len(questions),
        total_marks=total_marks,
        questions=[
            ReviewQuestionSummary(
                id=question.id,
                question=question.question,
                question_type=question.question_type,
                marks=question.marks,
                difficulty=question.difficulty,
                answer=_build_answer_summary(question),
            )
            for question in questions
        ],
    )


# ============================================================
# Save Assessment Draft
# ============================================================

def save_assessment_draft_service(
    db: Session,
    current_user: User,
    assessment_id: str,
) -> AssessmentStatusResponse:

    assessment = get_owned_assessment(
        db,
        current_user,
        assessment_id,
    )

    try:
        assessment.status = AssessmentStatus.DRAFT

        total_questions, total_marks = recompute_assessment_totals(
            db,
            assessment,
        )

        db.commit()
        db.refresh(assessment)

    except Exception:
        db.rollback()
        raise

    return AssessmentStatusResponse(
        assessment_id=assessment.id,
        status=assessment.status,
        total_questions=total_questions,
        total_marks=float(total_marks),
    )


# Publish Assessment
def publish_assessment_service(
    db: Session,
    current_user: User,
    assessment_id: str,
) -> AssessmentStatusResponse:

    assessment = get_owned_assessment(
        db,
        current_user,
        assessment_id,
    )

    questions = get_questions_for_assessment(
        db,
        assessment.id,
    )

    if not questions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Add at least one question before publishing "
                "the assessment."
            ),
        )

    try:
        assessment.status = AssessmentStatus.PUBLISHED

        total_questions, total_marks = recompute_assessment_totals(
            db,
            assessment,
        )

        db.commit()
        db.refresh(assessment)

    except Exception:
        db.rollback()
        raise

    return AssessmentStatusResponse(
        assessment_id=assessment.id,
        status=assessment.status,
        total_questions=total_questions,
        total_marks=float(total_marks),
    )
