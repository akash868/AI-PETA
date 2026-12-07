from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.models.assessment_answer_model import AssessmentAnswer
from app.models.assessment_model import Assessment, AssessmentStatus
from app.models.assessment_question_model import AssessmentQuestion
from app.models.assessment_submission_model import (
    AssessmentSubmission,
    AssessmentSubmissionStatus,
)
from app.models.course_progress_model import CourseProgress
from app.models.coursemodule_model import CourseModule
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.lesson_model import Lesson
from app.models.lesson_progress_model import LessonProgress
from app.models.lesson_topic_mapping_model import LessonTopic
from app.models.module_topic_mapping_model import ModuleTopic
from app.models.skill_gap_analysis_model import SkillGapAnalysis
from app.models.skill_gap_item_model import SkillGapItem
from app.models.student_course_assessment_model import (
    EnrollmentStatus,
    StudentCourseAssessment,
)
from app.models.student_profile_model import StudentProfile
from app.models.topic_model import Topic

def get_student_profile_by_id(
    db: Session,
    student_profile_id: str,
) -> StudentProfile | None:
    return (
        db.query(StudentProfile)
        .filter(StudentProfile.id == student_profile_id)
        .first()
    )

def get_total_lesson_duration_seconds_for_topic(
    db: Session,
    topic_id: str,
) -> int:
   
    total = (
        db.query(func.sum(Lesson.duration_seconds))
        .join(
            CourseModule,
            CourseModule.id == Lesson.module_id,
        )
        .join(
            ModuleTopic,
            ModuleTopic.module_id == CourseModule.id,
        )
        .filter(ModuleTopic.topic_id == topic_id)
        .scalar()
    )

    return total or 0

def get_latest_analysis_for_student(
    db: Session,
    student_profile_id: str,
) -> SkillGapAnalysis | None:
    return (
        db.query(SkillGapAnalysis)
        .options(
            selectinload(SkillGapAnalysis.items)
            .selectinload(SkillGapItem.topic)
            .selectinload(Topic.course)
        )
        .filter(
            SkillGapAnalysis.student_profile_id == student_profile_id,
        )
        .order_by(SkillGapAnalysis.generated_at.desc())
        .first()
    )


def get_analysis_history_for_student(
    db: Session,
    student_profile_id: str,
) -> list[SkillGapAnalysis]:
    return (
        db.query(SkillGapAnalysis)
        .options(
            selectinload(SkillGapAnalysis.items)
            .selectinload(SkillGapItem.topic)
            .selectinload(Topic.course)
        )
        .filter(
            SkillGapAnalysis.student_profile_id == student_profile_id,
        )
        .order_by(SkillGapAnalysis.generated_at.asc())
        .all()
    )



# ------------------------------------------------------------------
# Inputs for computing a skill gap analysis
# ------------------------------------------------------------------

def get_engaged_course_ids_for_student(
    db: Session,
    student_profile_id: str,
) -> set[str]:
    """Courses the student is enrolled in, has progress in, or was graded in."""
    course_ids: set[str] = set()

    course_ids.update(
        row[0]
        for row in db.query(Entitlement.course_id).filter(
            Entitlement.student_id == student_profile_id,
            Entitlement.status == EntitlementStatus.ACTIVE,
        )
    )

    course_ids.update(
        row[0]
        for row in db.query(StudentCourseAssessment.course_id).filter(
            StudentCourseAssessment.student_profile_id == student_profile_id,
            StudentCourseAssessment.enrollment_status.in_(
                [EnrollmentStatus.ACTIVE, EnrollmentStatus.COMPLETED]
            ),
        )
    )

    course_ids.update(
        row[0]
        for row in db.query(CourseProgress.course_id).filter(
            CourseProgress.student_profile_id == student_profile_id,
        )
    )

    course_ids.update(
        row[0]
        for row in db.query(Assessment.course_id)
        .join(
            AssessmentSubmission,
            AssessmentSubmission.assessment_id == Assessment.id,
        )
        .filter(
            AssessmentSubmission.student_profile_id == student_profile_id,
            AssessmentSubmission.status == AssessmentSubmissionStatus.GRADED,
        )
    )

    return course_ids


def get_active_topics_for_courses(
    db: Session,
    course_ids: set[str],
) -> list[Topic]:
    if not course_ids:
        return []

    return (
        db.query(Topic)
        .filter(
            Topic.course_id.in_(course_ids),
            Topic.is_active.is_(True),
        )
        .order_by(Topic.course_id, Topic.display_order)
        .all()
    )


def get_lesson_ids_by_topic(
    db: Session,
    topic_ids: list[str],
) -> dict[str, set[str]]:
    """Lessons covering each topic: direct lesson mappings, else the lessons
    of every module mapped to the topic."""
    lessons_by_topic: dict[str, set[str]] = {}

    if not topic_ids:
        return lessons_by_topic

    for topic_id, lesson_id in db.query(
        LessonTopic.topic_id,
        LessonTopic.lesson_id,
    ).filter(LessonTopic.topic_id.in_(topic_ids)):
        lessons_by_topic.setdefault(topic_id, set()).add(lesson_id)

    unmapped = [t for t in topic_ids if t not in lessons_by_topic]

    if unmapped:
        for topic_id, lesson_id in (
            db.query(ModuleTopic.topic_id, Lesson.id)
            .join(Lesson, Lesson.module_id == ModuleTopic.module_id)
            .filter(ModuleTopic.topic_id.in_(unmapped))
        ):
            lessons_by_topic.setdefault(topic_id, set()).add(lesson_id)

    return lessons_by_topic


def get_lesson_progress_for_student(
    db: Session,
    student_profile_id: str,
    lesson_ids: set[str],
) -> dict[str, LessonProgress]:
    if not lesson_ids:
        return {}

    return {
        progress.lesson_id: progress
        for progress in db.query(LessonProgress).filter(
            LessonProgress.student_profile_id == student_profile_id,
            LessonProgress.lesson_id.in_(lesson_ids),
        )
    }


def get_assessed_topic_ids(
    db: Session,
    topic_ids: list[str],
) -> set[str]:
    """Topics that at least one assessment question is written against."""
    if not topic_ids:
        return set()

    return {
        row[0]
        for row in db.query(AssessmentQuestion.topic_id)
        .join(Assessment, Assessment.id == AssessmentQuestion.assessment_id)
        .filter(
            AssessmentQuestion.topic_id.in_(topic_ids),
            Assessment.status.in_(
                [AssessmentStatus.PUBLISHED, AssessmentStatus.CLOSED]
            ),
        )
        .distinct()
    }


def get_latest_graded_submissions_for_student(
    db: Session,
    student_profile_id: str,
    course_ids: set[str],
) -> list[AssessmentSubmission]:
    """The most recent graded attempt of each assessment."""
    if not course_ids:
        return []

    latest_attempt = (
        db.query(
            AssessmentSubmission.assessment_id,
            func.max(AssessmentSubmission.attempt_number).label("attempt_number"),
        )
        .join(Assessment, Assessment.id == AssessmentSubmission.assessment_id)
        .filter(
            AssessmentSubmission.student_profile_id == student_profile_id,
            AssessmentSubmission.status == AssessmentSubmissionStatus.GRADED,
            Assessment.course_id.in_(course_ids),
        )
        .group_by(AssessmentSubmission.assessment_id)
        .subquery()
    )

    return (
        db.query(AssessmentSubmission)
        .join(
            latest_attempt,
            (AssessmentSubmission.assessment_id == latest_attempt.c.assessment_id)
            & (AssessmentSubmission.attempt_number == latest_attempt.c.attempt_number),
        )
        .filter(
            AssessmentSubmission.student_profile_id == student_profile_id,
            AssessmentSubmission.status == AssessmentSubmissionStatus.GRADED,
        )
        .all()
    )


def get_questions_for_assessments(
    db: Session,
    assessment_ids: set[str],
) -> list[AssessmentQuestion]:
    if not assessment_ids:
        return []

    return (
        db.query(AssessmentQuestion)
        .filter(AssessmentQuestion.assessment_id.in_(assessment_ids))
        .all()
    )


def get_answers_for_submissions(
    db: Session,
    submission_ids: list[str],
) -> list[AssessmentAnswer]:
    if not submission_ids:
        return []

    return (
        db.query(AssessmentAnswer)
        .filter(AssessmentAnswer.submission_id.in_(submission_ids))
        .all()
    )
