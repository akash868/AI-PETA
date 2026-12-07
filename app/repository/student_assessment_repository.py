from datetime import datetime
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session, joinedload

from app.models.assessment_model import Assessment, AssessmentStatus
from app.models.assessment_question_model import AssessmentQuestion
from app.models.assessment_question_option_model import AssessmentQuestionOption
from app.models.assessment_submission_model import (
    AssessmentSubmission,
    AssessmentSubmissionStatus,
)
from app.models.assessment_answer_model import AssessmentAnswer
from app.models.assessment_answer_option_model import AssessmentAnswerOption
from app.models.course_model import Course, CourseStatus
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.student_profile_model import StudentProfile


def _filter_student_accessible_courses(
    query,
    db: Session,
    student_profile_id: str,
):
    now = datetime.utcnow()

    # Students can only access courses they have purchased.
    query = query.join(Course, Course.id == Assessment.course_id).join(
        Entitlement,
        and_(
            Entitlement.course_id == Course.id,
            Entitlement.student_id == student_profile_id,
            Entitlement.status == EntitlementStatus.ACTIVE,
            Entitlement.access_start_at <= now,
            or_(
                Entitlement.access_expires_at.is_(None),
                Entitlement.access_expires_at >= now,
            ),
        ),
    )

    return query.filter(
        Course.is_active.is_(True),
        Course.status == CourseStatus.PUBLISHED,
    )


def get_student_profile_by_user_id(
    db: Session, user_id: str
) -> StudentProfile | None:
    return (
        db.query(StudentProfile)
        .filter(StudentProfile.user_id == user_id)
        .first()
    )


def get_student_enrolled_course_ids(
    db: Session, student_profile_id: str
) -> list[str]:
    query = db.query(Assessment.course_id)
    records = (
        _filter_student_accessible_courses(query, db, student_profile_id)
        .distinct()
        .all()
    )
    return [r[0] for r in records]


def student_has_active_course_assessment(
    db: Session, student_profile_id: str, course_id: str
) -> bool:
    return (
        _filter_student_accessible_courses(
            db.query(Assessment.course_id),
            db,
            student_profile_id,
        )
        .filter(Assessment.course_id == course_id)
        .first()
        is not None
    )


def get_available_assessments(
    db: Session, course_ids: list[str] | None = None
) -> list[Assessment]:
    query = (
        db.query(Assessment)
        .options(
            joinedload(Assessment.course),
            joinedload(Assessment.subject),
        )
        .filter(Assessment.status == AssessmentStatus.PUBLISHED)
    )
    if course_ids is not None:
        if not course_ids:
            return []
        query = query.filter(Assessment.course_id.in_(course_ids))
    return query.order_by(Assessment.created_at.desc()).all()


def get_assessment_by_id(
    db: Session, assessment_id: str
) -> Assessment | None:
    return (
        db.query(Assessment)
        .options(
            joinedload(Assessment.course),
            joinedload(Assessment.subject),
            joinedload(Assessment.questions).joinedload(
                AssessmentQuestion.options
            ),
        )
        .filter(Assessment.id == assessment_id)
        .first()
    )


def get_student_submissions_for_assessment(
    db: Session, assessment_id: str, student_profile_id: str
) -> list[AssessmentSubmission]:
    return (
        db.query(AssessmentSubmission)
        .filter(
            AssessmentSubmission.assessment_id == assessment_id,
            AssessmentSubmission.student_profile_id == student_profile_id,
        )
        .order_by(AssessmentSubmission.attempt_number.asc())
        .all()
    )


def get_active_submission_for_student(
    db: Session, assessment_id: str, student_profile_id: str
) -> AssessmentSubmission | None:
    return (
        db.query(AssessmentSubmission)
        .filter(
            AssessmentSubmission.assessment_id == assessment_id,
            AssessmentSubmission.student_profile_id == student_profile_id,
            AssessmentSubmission.status == AssessmentSubmissionStatus.IN_PROGRESS,
        )
        .first()
    )


def get_submission_by_id(
    db: Session, submission_id: str
) -> AssessmentSubmission | None:
    return (
        db.query(AssessmentSubmission)
        .options(
            joinedload(AssessmentSubmission.assessment).joinedload(
                Assessment.questions
            ).joinedload(AssessmentQuestion.options),
            joinedload(AssessmentSubmission.answers).joinedload(
                AssessmentAnswer.selected_options
            ),
        )
        .filter(AssessmentSubmission.id == submission_id)
        .first()
    )


def create_submission(
    db: Session, submission: AssessmentSubmission
) -> AssessmentSubmission:
    db.add(submission)
    db.commit()
    db.refresh(submission)
    return submission


def get_question_by_id(
    db: Session, question_id: str
) -> AssessmentQuestion | None:
    return (
        db.query(AssessmentQuestion)
        .options(joinedload(AssessmentQuestion.options))
        .filter(AssessmentQuestion.id == question_id)
        .first()
    )


def get_assessment_questions_for_attempt(
    db: Session, assessment_id: str
) -> list[AssessmentQuestion]:
    return (
        db.query(AssessmentQuestion)
        .options(joinedload(AssessmentQuestion.options))
        .filter(AssessmentQuestion.assessment_id == assessment_id)
        .order_by(AssessmentQuestion.display_order.asc())
        .all()
    )


def get_answer_for_question(
    db: Session, submission_id: str, question_id: str
) -> AssessmentAnswer | None:
    return (
        db.query(AssessmentAnswer)
        .options(joinedload(AssessmentAnswer.selected_options))
        .filter(
            AssessmentAnswer.submission_id == submission_id,
            AssessmentAnswer.question_id == question_id,
        )
        .first()
    )


def save_or_update_answer(
    db: Session,
    submission_id: str,
    question_id: str,
    selected_option_id: str | None = None,
    selected_option_ids: list[str] | None = None,
    answer_text: str | None = None,
    time_taken_seconds: int | None = None,
) -> AssessmentAnswer:
    existing_answer = get_answer_for_question(db, submission_id, question_id)
    if existing_answer:
        if selected_option_id is not None or (selected_option_ids is None and answer_text is None):
            existing_answer.selected_option_id = selected_option_id
        if answer_text is not None:
            existing_answer.answer_text = answer_text
        if time_taken_seconds is not None:
            existing_answer.time_taken_seconds = time_taken_seconds

        # Handle multiple selected options if provided
        if selected_option_ids is not None:
            # Remove existing selected options
            db.query(AssessmentAnswerOption).filter(
                AssessmentAnswerOption.assessment_answer_id == existing_answer.id
            ).delete()
            for opt_id in selected_option_ids:
                answer_opt = AssessmentAnswerOption(
                    assessment_answer_id=existing_answer.id,
                    assessment_question_option_id=opt_id,
                )
                db.add(answer_opt)

        db.commit()
        db.refresh(existing_answer)
        return existing_answer
    else:
        new_answer = AssessmentAnswer(
            submission_id=submission_id,
            question_id=question_id,
            selected_option_id=selected_option_id,
            answer_text=answer_text,
            time_taken_seconds=time_taken_seconds,
        )
        db.add(new_answer)
        db.flush()

        if selected_option_ids:
            for opt_id in selected_option_ids:
                answer_opt = AssessmentAnswerOption(
                    assessment_answer_id=new_answer.id,
                    assessment_question_option_id=opt_id,
                )
                db.add(answer_opt)

        db.commit()
        db.refresh(new_answer)
        return new_answer


def update_submission(
    db: Session,
    submission: AssessmentSubmission,
    status: AssessmentSubmissionStatus | None = None,
    submitted_at: datetime | None = None,
) -> AssessmentSubmission:
    if status is not None:
        submission.status = status
    if submitted_at is not None:
        submission.submitted_at = submitted_at
    db.commit()
    db.refresh(submission)
    return submission
