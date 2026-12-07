from datetime import datetime, timezone

from sqlalchemy import select, func, case, or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.models.assessment_model import Assessment, AssessmentType, EvaluationMethod
from app.models.course_model import Course
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.subject_model import Subject
from app.models.assessment_submission_model import AssessmentSubmission, AssessmentSubmissionStatus
from app.schemas.assessment_schema import (
    AssessmentCreateRequest,
    AssessmentUpdateRequest,
)
from app.models.assessment_question_model import AssessmentQuestion
from app.models.student_course_assessment_model import StudentCourseAssessment, EnrollmentStatus


def _get_enrolled_learner_counts(
    db: Session,
    course_ids: set[str],
) -> dict[str, int]:
    learner_rows = (
        db.query(
            StudentCourseAssessment.course_id,
            func.count(
                StudentCourseAssessment.student_profile_id
            ).label("total_learners"),
        )
        .filter(
            StudentCourseAssessment.course_id.in_(
                course_ids
            ),
            StudentCourseAssessment.enrollment_status.in_(
                [
                    EnrollmentStatus.ACTIVE,
                    EnrollmentStatus.COMPLETED,
                ]
            ),
        )
        .group_by(
            StudentCourseAssessment.course_id
        )
        .all()
    )

    return {
        row.course_id: int(row.total_learners or 0)
        for row in learner_rows
    }


def _get_entitled_learner_counts(
    db: Session,
    course_ids: set[str],
) -> dict[str, int]:
    now = datetime.utcnow()

    learner_rows = (
        db.query(
            Entitlement.course_id,
            func.count(
                func.distinct(Entitlement.student_id)
            ).label("total_learners"),
        )
        .filter(
            Entitlement.course_id.in_(course_ids),
            Entitlement.status == EntitlementStatus.ACTIVE,
            Entitlement.access_start_at <= now,
            or_(
                Entitlement.access_expires_at.is_(None),
                Entitlement.access_expires_at >= now,
            ),
        )
        .group_by(Entitlement.course_id)
        .all()
    )

    return {
        row.course_id: int(row.total_learners or 0)
        for row in learner_rows
    }


def _get_learner_counts(
    db: Session,
    course_ids: set[str],
) -> dict[str, int]:
    if not course_ids:
        return {}

    try:
        return _get_enrolled_learner_counts(db, course_ids)
    except SQLAlchemyError:
        db.rollback()

    try:
        return _get_entitled_learner_counts(db, course_ids)
    except SQLAlchemyError:
        db.rollback()
        return {}


def _ensure_evaluation_method_allowed(assessment_type, evaluation_method) -> None:
    # Exam answers are free text, which the system cannot grade.
    if (
        assessment_type == AssessmentType.EXAM
        and evaluation_method == EvaluationMethod.SYSTEM
    ):
        raise ValueError("Exams must use manual evaluation")


def create_assessment(
    db: Session,
    payload: AssessmentCreateRequest,
    current_user,
) -> Assessment:

    course = db.scalar(
        select(Course).where(
            Course.id == payload.course_id
        )
    )

    if not course:
        raise ValueError("Course not found")

    subject = db.scalar(
        select(Subject).where(
            Subject.id == payload.subject_id
        )
    )

    if not subject:
        raise ValueError("Subject not found")

    if (
    payload.status.value == "PUBLISHED"
    and payload.passing_score is None
    ):
        raise ValueError(
            "Passing score is required when publishing an assessment"
        )
    
    _ensure_evaluation_method_allowed(
        payload.assessment_type,
        payload.evaluation_method,
    )

    assessment = Assessment(
        course_id=payload.course_id,
        subject_id=payload.subject_id,

        difficulty=payload.difficulty,

        created_by=current_user.id,

        title=payload.title,
        description=payload.description,

        assessment_type=payload.assessment_type,
        evaluation_method=payload.evaluation_method,

        shuffle_questions=payload.shuffle_questions,
        shuffle_answers=payload.shuffle_answers,

        instructions=payload.instructions,

        duration_minutes=payload.duration_minutes,
        passing_score=payload.passing_score,
        max_attempts=payload.max_attempts,
        start_date=payload.start_date,
        due_date=payload.due_date,
        total_marks=payload.total_marks,

        status=payload.status,
    )

    if payload.status == "PUBLISHED":
        assessment.published_at = datetime.now(timezone.utc)

    db.add(assessment)
    db.commit()
    db.refresh(assessment)

    return assessment


def get_assessments(
    db: Session,
    current_user,
):
    assessment_query = (
        select(Assessment)
        .options(
            selectinload(Assessment.questions),
            selectinload(Assessment.course),
            selectinload(Assessment.subject),
        )
        .where(
            Assessment.created_by == current_user.id
        )
        .order_by(
            Assessment.created_at.desc()
        )
    )

    assessment_records = (
        db.execute(assessment_query)
        .scalars()
        .all()
    )

    assessment_ids = [
        assessment.id
        for assessment in assessment_records
    ]
    course_ids = {
        assessment.course_id
        for assessment in assessment_records
    }

    submission_counts: dict[str, dict[str, int]] = {}

    if assessment_ids:
        submission_rows = (
            db.query(
                AssessmentSubmission.assessment_id,
                func.count(
                    AssessmentSubmission.id
                ).label("submission_count"),
                func.count(
                    func.distinct(
                        AssessmentSubmission.student_profile_id
                    )
                ).label("submitted_learners"),
                # Empty timer auto-submits can't be finalized, so they
                # would keep the badge up forever.
                func.sum(
                    case(
                        (
                            AssessmentSubmission.status.in_(
                                [
                                    AssessmentSubmissionStatus.SUBMITTED,
                                    AssessmentSubmissionStatus.AUTO_SUBMITTED,
                                ]
                            )
                            & AssessmentSubmission.answers.any(),
                            1,
                        ),
                        else_=0,
                    )
                ).label("pending_evaluation_count"),
            )
            .filter(
                AssessmentSubmission.assessment_id.in_(
                    assessment_ids
                )
            )
            .group_by(
                AssessmentSubmission.assessment_id
            )
            .all()
        )

        submission_counts = {
            row.assessment_id: {
                "submission_count": int(row.submission_count or 0),
                "submitted_learners": int(row.submitted_learners or 0),
                "pending_evaluation_count": int(
                    row.pending_evaluation_count or 0
                ),
            }
            for row in submission_rows
        }

    learner_counts = _get_learner_counts(db, course_ids)

    assessments = []

    for assessment in assessment_records:
        counts = submission_counts.get(
            assessment.id,
            {
                "submission_count": 0,
                "submitted_learners": 0,
                "pending_evaluation_count": 0,
            },
        )

        assessments.append({
            "id": assessment.id,
            "title": assessment.title,
            "assessment_type": assessment.assessment_type,
            "status": assessment.status,

            "submission_count": counts["submission_count"],
            "submitted_learners": counts["submitted_learners"],
            # System-graded submissions only get graded when the learner
            # opens the result, so they never wait on the teacher.
            "pending_evaluation_count": (
                counts["pending_evaluation_count"]
                if assessment.evaluation_method == EvaluationMethod.MANUAL
                else 0
            ),

            "course_id": assessment.course_id,
            "subject_id": assessment.subject_id,

            "course_name": (
                assessment.course.title
                if assessment.course
                else "Unknown course"
            ),

            "subject_name": (
                assessment.subject.name
                if assessment.subject
                else "Unknown subject"
            ),

            "evaluation_method": assessment.evaluation_method,
            "difficulty": assessment.difficulty,
            "duration_minutes": assessment.duration_minutes,
            "passing_score": assessment.passing_score,
            "max_attempts": assessment.max_attempts,
            "due_date": assessment.due_date,
            "start_date": assessment.start_date,
            "total_marks": assessment.total_marks,

            "total_learners": learner_counts.get(
                assessment.course_id,
                0,
            ),

            "published_at": assessment.published_at,
            "created_at": assessment.created_at,
            "updated_at": assessment.updated_at,

            "total_questions": len(assessment.questions),
        })

    return {
        "total_assessments": len(assessments),
        "total_submissions": sum(
            item["submission_count"]
            for item in assessments
        ),
        "pending_evaluation": sum(
            item["pending_evaluation_count"]
            for item in assessments
        ),
        "assessments": assessments,
    }


def get_assessment_by_id(
    db: Session,
    assessment_id: str,
    current_user,
) -> Assessment:

    assessment = db.scalar(
        select(Assessment).where(
            Assessment.id == assessment_id,
            Assessment.created_by == current_user.id,
        )
    )

    if not assessment:
        raise ValueError("Assessment not found")

    return assessment


def update_assessment(
    db: Session,
    assessment_id: str,
    payload: AssessmentUpdateRequest,
    current_user,
) -> Assessment:

    assessment = db.scalar(
        select(Assessment).where(
            Assessment.id == assessment_id,
            Assessment.created_by == current_user.id,
        )
    )

    if not assessment:
        raise ValueError("Assessment not found")

    update_data = payload.model_dump(
        exclude_unset=True
    )

    if "course_id" in update_data:

        course = db.scalar(
            select(Course).where(
                Course.id == update_data["course_id"]
            )
        )

        if not course:
            raise ValueError("Course not found")

    if "subject_id" in update_data:

        subject = db.scalar(
            select(Subject).where(
                Subject.id == update_data["subject_id"]
            )
        )

        if not subject:
            raise ValueError("Subject not found")

    _ensure_evaluation_method_allowed(
        update_data.get("assessment_type", assessment.assessment_type),
        update_data.get("evaluation_method", assessment.evaluation_method),
    )

    for field, value in update_data.items():
        setattr(
            assessment,
            field,
            value,
        )

    if (
        "status" in update_data
        and update_data["status"] == "PUBLISHED"
    ):
        if assessment.published_at is None:
            assessment.published_at = datetime.now(
                timezone.utc
            )

    if (
        "status" in update_data
        and update_data["status"] != "PUBLISHED"
    ):
        assessment.published_at = None

    db.commit()
    db.refresh(assessment)

    return assessment

def delete_assessment(
    db: Session,
    assessment_id: str,
    current_user,
) -> None:

    assessment = db.scalar(
        select(Assessment).where(
            Assessment.id == assessment_id,
            Assessment.created_by == current_user.id,
        )
    )

    if not assessment:
        raise ValueError("Assessment not found")

    db.delete(assessment)
    db.commit()
    return {"message": "Assessment deleted successfully."}
