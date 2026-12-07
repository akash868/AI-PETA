from sqlalchemy.orm import Session

from app.models.assessment_submission_model import AssessmentSubmission
from app.models.assessment_model import Assessment
from datetime import datetime
from app.models.user_model import User

from sqlalchemy import func, exists, and_, or_
from sqlalchemy.orm import Session

from app.models.assessment_model import (
    Assessment,
    AssessmentStatus,
)
from app.models.assessment_submission_model import (
    AssessmentSubmission,
    AssessmentSubmissionStatus,
)
from app.models.assessment_result_model import AssessmentResult, ResultStatus
from app.models.student_course_assessment_model import (
    StudentCourseAssessment,
    EnrollmentStatus,
)
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User

from sqlalchemy.orm import Session, joinedload

from app.models.assessment_model import (
    Assessment,
    AssessmentStatus,
)
from app.models.assessment_question_model import AssessmentQuestion
from app.models.assessment_question_option_model import (
    AssessmentQuestionOption,
)
from app.models.student_course_assessment_model import (
    StudentCourseAssessment,
)
from app.models.assessment_submission_model import (
    AssessmentSubmission,
)
from app.models.assessment_answer_model import AssessmentAnswer

from app.models.course_model import Course, CourseStatus
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.subject_model import Subject


def _empty_timer_submission_filter():
    has_answers = exists().where(
        AssessmentAnswer.submission_id == AssessmentSubmission.id
    )
    return and_(
        AssessmentSubmission.submitted_at.isnot(None),
        AssessmentSubmission.expires_at.isnot(None),
        AssessmentSubmission.submitted_at == AssessmentSubmission.expires_at,
        ~has_answers,
    )


def _meaningful_submission_filter():
    return ~_empty_timer_submission_filter()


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


def get_student_profile(current_user:User,db:Session):
    return (
    db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
)
    

def get_completed_assessments_for_student(
    db: Session,
    student_profile_id: str,
):
    best_attempt_subquery = (
        db.query(
            AssessmentResult.submission_id,
            func.row_number()
            .over(
                partition_by=AssessmentSubmission.assessment_id,
                order_by=(
                    AssessmentResult.percentage.desc(),
                    AssessmentSubmission.attempt_number.desc(),
                ),
            )
            .label("row_number"),
        )
        .join(
            AssessmentSubmission,
            AssessmentSubmission.id
            == AssessmentResult.submission_id,
        )
        .filter(
            AssessmentSubmission.student_profile_id
            == student_profile_id,

            AssessmentSubmission.status
            == AssessmentSubmissionStatus.GRADED,

            _meaningful_submission_filter(),

            AssessmentResult.status == ResultStatus.PUBLISHED,
        )
        .subquery()
    )

    latest_attempt_subquery = (
        db.query(
            AssessmentSubmission.assessment_id,
            func.max(
                AssessmentSubmission.attempt_number
            ).label("latest_attempt_number"),
        )
        .filter(
            AssessmentSubmission.student_profile_id
            == student_profile_id,

            AssessmentSubmission.status
            == AssessmentSubmissionStatus.GRADED,

            _meaningful_submission_filter(),
        )
        .group_by(
            AssessmentSubmission.assessment_id
        )
        .subquery()
    )

    return (
        db.query(
            AssessmentSubmission,
            Assessment,
            AssessmentResult,
            User,
            latest_attempt_subquery.c.latest_attempt_number,
        )
        .join(
            Assessment,
            Assessment.id
            == AssessmentSubmission.assessment_id,
        )
        .join(
                User,
                User.id == Assessment.created_by,
            )
        .join(
            StudentCourseAssessment,
            StudentCourseAssessment.course_id
            == Assessment.course_id,
        )
        .join(
            AssessmentResult,
            AssessmentResult.submission_id
            == AssessmentSubmission.id,
        )
        .join(
            best_attempt_subquery,
            best_attempt_subquery.c.submission_id
            == AssessmentSubmission.id,
        )
        .join(
            latest_attempt_subquery,
            latest_attempt_subquery.c.assessment_id
            == Assessment.id,
        )
        .filter(
            StudentCourseAssessment.student_profile_id
            == student_profile_id,

            StudentCourseAssessment.enrollment_status
            == EnrollmentStatus.ACTIVE,

            Assessment.status
            == AssessmentStatus.PUBLISHED,

            AssessmentSubmission.student_profile_id
            == student_profile_id,

            AssessmentSubmission.status
            == AssessmentSubmissionStatus.GRADED,

            _meaningful_submission_filter(),

            best_attempt_subquery.c.row_number == 1,
        )
        .order_by(
             Assessment.due_date.asc()
        )
        .all()
    )

def get_pending_assessment_count(student_profile_id: str, db: Session):

    now = datetime.now()

    return (
        db.query(func.count(Assessment.id))
        .join(
            StudentCourseAssessment,
            StudentCourseAssessment.course_id == Assessment.course_id,
        )
        .outerjoin(
            AssessmentSubmission,
            and_(
                AssessmentSubmission.assessment_id == Assessment.id,
                AssessmentSubmission.student_profile_id == student_profile_id,
                _meaningful_submission_filter(),
            ),
        )
        .filter(
            StudentCourseAssessment.student_profile_id == student_profile_id,
            StudentCourseAssessment.enrollment_status == EnrollmentStatus.ACTIVE,
            Assessment.status == AssessmentStatus.PUBLISHED,
            Assessment.due_date >= now,
            AssessmentSubmission.id.is_(None),
        )
        .scalar()
        or 0
    )


def get_overdue_assessment_count(student_profile_id: str,db: Session):

    now = datetime.now()

    return (
        db.query(func.count(Assessment.id))
        .join(
            StudentCourseAssessment,
            StudentCourseAssessment.course_id
            == Assessment.course_id,
        )
        .filter(
            StudentCourseAssessment.student_profile_id == student_profile_id,

            StudentCourseAssessment.enrollment_status == EnrollmentStatus.ACTIVE,

            Assessment.status == AssessmentStatus.PUBLISHED,

            Assessment.due_date < now,

            ~db.query(AssessmentSubmission.id)
            .filter(
                AssessmentSubmission.assessment_id
                == Assessment.id,

                AssessmentSubmission.student_profile_id
                == student_profile_id,

                _meaningful_submission_filter(),
            )
            .exists(),
        )
        .scalar()
        or 0
    )


def get_completed_assessment_count(student_profile_id: str,db: Session):

    return (
        db.query(func.count(Assessment.id.distinct()))
        .join(StudentCourseAssessment,StudentCourseAssessment.course_id == Assessment.course_id,
        )
        .join(
            AssessmentSubmission,
            (
                AssessmentSubmission.assessment_id == Assessment.id
            )
            & (
                AssessmentSubmission.student_profile_id == student_profile_id
            ),
        )
        .join(
            AssessmentResult,
            AssessmentResult.submission_id
            == AssessmentSubmission.id,
        )
        .filter(
            StudentCourseAssessment.student_profile_id == student_profile_id,

            StudentCourseAssessment.enrollment_status == EnrollmentStatus.ACTIVE,

            Assessment.status == AssessmentStatus.PUBLISHED,

            AssessmentSubmission.status  == AssessmentSubmissionStatus.GRADED,

            AssessmentResult.status == ResultStatus.PUBLISHED,

            _meaningful_submission_filter(),

            # AssessmentResult.passed == True,
        )
        .scalar()
        or 0
    )

def get_completed_assessment_details(
    assessment_id: str,
    attempt_id: str,
    student_profile_id: str,
    db: Session,
):
    latest_attempt_subquery = (
        db.query(
            AssessmentSubmission.assessment_id,
            func.max(
                AssessmentSubmission.attempt_number
            ).label("latest_attempt_number"),
        )
        .filter(
            AssessmentSubmission.student_profile_id
            == student_profile_id,

            AssessmentSubmission.status
            == AssessmentSubmissionStatus.GRADED,

            _meaningful_submission_filter(),
        )
        .group_by(
            AssessmentSubmission.assessment_id
        )
        .subquery()
    )

    return (
        db.query(
            AssessmentSubmission,
            Assessment,
            User,
            AssessmentResult,
            latest_attempt_subquery.c.latest_attempt_number,
        )
        .join(
            Assessment,
            Assessment.id
            == AssessmentSubmission.assessment_id,
        )
        .join(
            User,
            User.id == Assessment.created_by,
        )
        .join(
            AssessmentResult,
            AssessmentResult.submission_id
            == AssessmentSubmission.id,
        )
        .join(
            StudentCourseAssessment,
            StudentCourseAssessment.course_id
            == Assessment.course_id,
        )
        .join(
            latest_attempt_subquery,
            latest_attempt_subquery.c.assessment_id
            == Assessment.id,
        )
        .options(
            joinedload(Assessment.questions)
            .joinedload(AssessmentQuestion.options),

            joinedload(AssessmentSubmission.answers)
            .joinedload(AssessmentAnswer.question)
            .joinedload(AssessmentQuestion.options),
        )
        .filter(
            Assessment.id == assessment_id,

            AssessmentSubmission.id == attempt_id,

            AssessmentSubmission.student_profile_id
            == student_profile_id,

            AssessmentSubmission.status
            == AssessmentSubmissionStatus.GRADED,

            _meaningful_submission_filter(),

            StudentCourseAssessment.student_profile_id
            == student_profile_id,

            StudentCourseAssessment.enrollment_status
            == EnrollmentStatus.ACTIVE,

            Assessment.status
            == AssessmentStatus.PUBLISHED,

            AssessmentResult.status == ResultStatus.PUBLISHED,
        )
        .first()
    )
