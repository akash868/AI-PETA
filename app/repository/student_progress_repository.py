from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.course_progress_model import CourseProgress
from app.models.course_model import Course
from app.models.lesson_progress_model import LessonProgress
from app.models.student_profile_model import StudentProfile
from app.models.lesson_model import Lesson
from app.models.learning_activity_model import LearningActivity
from app.models.assessment_result_model import AssessmentResult
from app.models.assessment_submission_model import AssessmentSubmission
from app.models.lesson_progress_model import LessonProgress
from app.models.course_model import Course
from app.models.coursemodule_model import CourseModule
from app.models.skill_gap_item_model import SkillGapItem
from app.models.ai_recommendation_model import AIRecommendation
from app.models.topic_model import Topic
from app.models.module_topic_mapping_model import ModuleTopic
from app.models.skill_gap_analysis_model import SkillGapAnalysis
from app.core.enums import AIRecommendationStatus
from app.models.student_course_assessment_model import (
    StudentCourseAssessment,
    EnrollmentStatus,
)
from app.models.lesson_model import Lesson
from app.models.module_topic_mapping_model import ModuleTopic
from app.models.lesson_topic_mapping_model import LessonTopic
import calendar
from datetime import datetime, timedelta


def _one_month_earlier(moment: datetime) -> datetime:
    """Same day of the previous month, clamped to that month's length.

    Replaces this module's single dateutil.relativedelta call - the only use of
    that package anywhere in the app, so it is no longer a dependency.
    Clamping matches relativedelta's behavior: 31 March -> 28/29 February.
    """
    year = moment.year - 1 if moment.month == 1 else moment.year
    month = 12 if moment.month == 1 else moment.month - 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


def get_student_profile_by_user_id(
    db: Session,
    user_id: str,
):
    return db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()


def get_student_course_progress(
    db: Session,
    student_profile_id: str,
):
    return (
        db.query(CourseProgress, Course)
        .join(
            Course,
            Course.id == CourseProgress.course_id,
        )
        .join(
            StudentCourseAssessment,
            StudentCourseAssessment.course_id == Course.id,
        )
        .filter(
            CourseProgress.student_profile_id == student_profile_id,
            StudentCourseAssessment.student_profile_id == student_profile_id,
            StudentCourseAssessment.enrollment_status.in_(
                [
                    EnrollmentStatus.ACTIVE,
                    EnrollmentStatus.COMPLETED,
                ]
            ),
        )
        .order_by(CourseProgress.progress_percentage.desc())
        .all()
    )


def get_student_lesson_progress(
    db: Session,
    student_profile_id: str,
):
    return (
        db.query(LessonProgress)
        .filter(LessonProgress.student_profile_id == student_profile_id)
        .all()
    )


def get_course_topics(
    db: Session,
    course_id: str,
):
    return (
        db.query(Topic)
        .join(
            ModuleTopic,
            ModuleTopic.topic_id == Topic.id,
        )
        .join(
            CourseModule,
            CourseModule.id == ModuleTopic.module_id,
        )
        .filter(
            CourseModule.course_id == course_id,
            Topic.is_active == True,
        )
        .order_by(
            ModuleTopic.display_order.asc(),
            Topic.display_order.asc(),
        )
        .all()
    )


def get_topic_lessons(
    db: Session,
    topic_id: str,
):
    return (
        db.query(Lesson)
        .join(
            ModuleTopic,
            ModuleTopic.module_id == Lesson.module_id,
        )
        .filter(
            ModuleTopic.topic_id == topic_id,
        )
        .order_by(Lesson.display_order.asc())
        .all()
    )


# def get_student_lesson_progress(
#     db: Session,
#     student_profile_id: str,
#     lesson_id: str,
# ):
#     return (
#         db.query(LessonProgress)
#         .filter(
#             LessonProgress.student_profile_id
#             == student_profile_id,
#             LessonProgress.lesson_id
#             == lesson_id,
#         )
#         .first()
#     )


def get_student_courses_for_continue_learning(
    db: Session,
    student_profile_id: str,
):
    return (
        db.query(CourseProgress, Course)
        .join(
            Course,
            Course.id == CourseProgress.course_id,
        )
        .join(
            StudentCourseAssessment,
            StudentCourseAssessment.course_id == Course.id,
        )
        .filter(
            CourseProgress.student_profile_id == student_profile_id,
            StudentCourseAssessment.student_profile_id == student_profile_id,
            StudentCourseAssessment.enrollment_status == EnrollmentStatus.ACTIVE,
            Course.is_active == True,
        )
        .order_by(CourseProgress.progress_percentage.desc())
        .all()
    )


def get_course_for_curriculum(
    db: Session,
    student_profile_id: str,
    course_id: str,
):
    return (
        db.query(Course)
        .join(
            CourseProgress,
            CourseProgress.course_id == Course.id,
        )
        .filter(
            Course.id == course_id,
            CourseProgress.student_profile_id == student_profile_id,
        )
        .first()
    )


def get_curriculum_topics(
    db: Session,
    course_id: str,
):
    return (
        db.query(Topic)
        .filter(
            Topic.course_id == course_id,
            Topic.is_active == True,
        )
        .order_by(Topic.display_order.asc())
        .all()
    )


def get_curriculum_modules(
    db: Session,
    course_id: str,
):
    return (
        db.query(CourseModule)
        .filter(
            CourseModule.course_id == course_id,
        )
        .order_by(CourseModule.display_order.asc())
        .all()
    )


def get_curriculum_lessons(
    db: Session,
    module_id: str,
):
    return (
        db.query(Lesson)
        .filter(
            Lesson.module_id == module_id,
        )
        .order_by(Lesson.display_order.asc())
        .all()
    )


def get_completed_lesson_ids(
    db: Session,
    student_profile_id: str,
):
    records = (
        db.query(LessonProgress.lesson_id)
        .filter(
            LessonProgress.student_profile_id == student_profile_id,
            LessonProgress.is_completed == True,
        )
        .all()
    )

    return {lesson_id for lesson_id, in records}


def get_student_learning_activities(
    db: Session,
    student_profile_id: str,
):
    return (
        db.query(LearningActivity)
        .filter(LearningActivity.student_profile_id == student_profile_id)
        .all()
    )


def get_student_assessment_results(
    db: Session,
    student_profile_id: str,
):
    # Every evaluated attempt, with the submission for its submitted_at date.
    return (
        db.query(AssessmentResult, AssessmentSubmission)
        .join(
            AssessmentSubmission,
            AssessmentSubmission.id == AssessmentResult.submission_id,
        )
        .filter(AssessmentSubmission.student_profile_id == student_profile_id)
        .all()
    )


def get_pending_ai_recommendations(
    db: Session,
    student_profile_id: str,
):
    # Find the oldest batch that still has
    # PENDING or VIEWED recommendations.
    current_batch = (
        db.query(
            AIRecommendation.batch_id,
            func.min(AIRecommendation.generated_at).label("batch_created_at"),
        )
        .filter(
            AIRecommendation.student_profile_id == student_profile_id,
            AIRecommendation.status.in_(
                [
                    AIRecommendationStatus.PENDING,
                    AIRecommendationStatus.VIEWED,
                ]
            ),
        )
        .group_by(AIRecommendation.batch_id)
        .order_by(func.min(AIRecommendation.generated_at).asc())
        .first()
    )

    # No pending/viewed recommendations
    if not current_batch:
        return []

    # Get recommendations only from the current batch
    return (
        db.query(AIRecommendation)
        .filter(
            AIRecommendation.student_profile_id == student_profile_id,
            AIRecommendation.batch_id == current_batch.batch_id,
            AIRecommendation.status.in_(
                [
                    AIRecommendationStatus.PENDING,
                    AIRecommendationStatus.VIEWED,
                ]
            ),
        )
        .order_by(
            AIRecommendation.priority.asc(),
            AIRecommendation.generated_at.desc(),
        )
        .all()
    )


def get_module_by_id(
    db: Session,
    module_id: str,
):
    return db.query(CourseModule).filter(CourseModule.id == module_id).first()


def get_topic_by_id(
    db: Session,
    topic_id: str,
):
    return db.query(Topic).filter(Topic.id == topic_id).first()


def get_course_by_id(
    db: Session,
    course_id: str,
):
    return db.query(Course).filter(Course.id == course_id).first()


def get_student_learning_history(
    db: Session,
    student_profile_id: str,
):
    return (
        db.query(LessonProgress, Lesson)
        .join(
            Lesson,
            Lesson.id == LessonProgress.lesson_id,
        )
        .filter(LessonProgress.student_profile_id == student_profile_id)
        .order_by(LessonProgress.last_accessed_at.desc())
        .all()
    )


def get_student_completed_course_history(
    db: Session,
    student_profile_id: str,
):
    return (
        db.query(CourseProgress, Course)
        .join(
            Course,
            Course.id == CourseProgress.course_id,
        )
        .filter(
            CourseProgress.student_profile_id == student_profile_id,
            (
                (CourseProgress.is_completed == True)
                | (CourseProgress.progress_percentage >= 100)
            ),
        )
        .order_by(
            CourseProgress.completed_at.desc(),
            CourseProgress.updated_at.desc(),
        )
        .all()
    )


def get_student_skill_growth_data(
    db: Session,
    student_profile_id: str,
):
    current_analysis = (
        db.query(SkillGapAnalysis)
        .filter(SkillGapAnalysis.student_profile_id == student_profile_id)
        .order_by(SkillGapAnalysis.generated_at.desc())
        .first()
    )

    if not current_analysis:
        return None, None

    last_month_date = _one_month_earlier(current_analysis.generated_at)

    last_month_start = last_month_date.replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )

    last_month_end = last_month_start + timedelta(days=1)

    last_month_analysis = (
        db.query(SkillGapAnalysis)
        .filter(
            SkillGapAnalysis.student_profile_id == student_profile_id,
            SkillGapAnalysis.generated_at >= last_month_start,
            SkillGapAnalysis.generated_at < last_month_end,
        )
        .order_by(SkillGapAnalysis.generated_at.desc())
        .first()
    )

    return current_analysis, last_month_analysis


def get_student_ai_recommendations(
    db: Session,
    student_profile_id: str,
):
    return (
        db.query(AIRecommendation)
        .filter(
            AIRecommendation.student_profile_id == student_profile_id,
        )
        .order_by(
            AIRecommendation.priority.asc(),
            AIRecommendation.generated_at.desc(),
        )
        .all()
    )


def get_ai_recommendation_batches(
    db: Session,
    student_profile_id: str,
):
    return (
        db.query(
            AIRecommendation.batch_id,
            func.min(AIRecommendation.generated_at).label("batch_created_at"),
        )
        .filter(
            AIRecommendation.student_profile_id == student_profile_id,
        )
        .group_by(AIRecommendation.batch_id)
        .order_by(func.min(AIRecommendation.generated_at).asc())
        .all()
    )


def get_ai_recommendations_by_batch(
    db: Session,
    student_profile_id: str,
    batch_id: str,
):
    return (
        db.query(AIRecommendation)
        .filter(
            AIRecommendation.student_profile_id == student_profile_id,
            AIRecommendation.batch_id == batch_id,
        )
        .order_by(
            AIRecommendation.priority.asc(),
            AIRecommendation.generated_at.desc(),
        )
        .all()
    )


def get_new_pending_ai_recommendations(
    db: Session,
    student_profile_id: str,
):
    return (
        db.query(AIRecommendation)
        .filter(
            AIRecommendation.student_profile_id == student_profile_id,
            AIRecommendation.status == AIRecommendationStatus.PENDING,
        )
        .order_by(
            AIRecommendation.priority.asc(),
            AIRecommendation.generated_at.desc(),
        )
        .all()
    )


def get_ai_recommendation_by_id(
    db: Session,
    recommendation_id: str,
    student_profile_id: str,
):
    return (
        db.query(AIRecommendation)
        .filter(
            AIRecommendation.id == recommendation_id,
            AIRecommendation.student_profile_id == student_profile_id,
        )
        .first()
    )


def get_recommended_course(
    db: Session,
    course_id: str,
):
    return (
        db.query(Course)
        .filter(
            Course.id == course_id,
            Course.is_active == True,
        )
        .first()
    )


def get_recommended_course_modules(
    db: Session,
    course_id: str,
):
    return (
        db.query(CourseModule)
        .filter(
            CourseModule.course_id == course_id,
        )
        .order_by(CourseModule.display_order.asc())
        .all()
    )


def get_recommended_module_lessons(
    db: Session,
    module_id: str,
):
    return (
        db.query(Lesson)
        .filter(
            Lesson.module_id == module_id,
        )
        .order_by(Lesson.display_order.asc())
        .all()
    )


def get_course_modules_for_continue_learning(
    db: Session,
    course_id: str,
):
    return (
        db.query(CourseModule)
        .filter(
            CourseModule.course_id == course_id,
        )
        .order_by(CourseModule.display_order.asc())
        .all()
    )


def get_module_lessons_for_continue_learning(
    db: Session,
    module_id: str,
):
    return (
        db.query(Lesson)
        .filter(
            Lesson.module_id == module_id,
        )
        .order_by(Lesson.display_order.asc())
        .all()
    )


def get_recommended_topic(
    db: Session,
    topic_id: str,
):
    return (
        db.query(Topic)
        .filter(
            Topic.id == topic_id,
            Topic.is_active == True,
        )
        .first()
    )


def get_lesson_by_id(
    db: Session,
    lesson_id: str,
):
    return (
        db.query(Lesson)
        .filter(
            Lesson.id == lesson_id
        )
        .first()
    )


def get_topic_modules_for_recommendation(
    db: Session,
    topic_id: str,
):
    return (
        db.query(CourseModule)
        .join(
            ModuleTopic,
            ModuleTopic.module_id == CourseModule.id,
        )
        .filter(
            ModuleTopic.topic_id == topic_id,
        )
        .order_by(
            ModuleTopic.display_order.asc(),
        )
        .all()
    )


def get_topic_lessons_for_recommendation(
    db: Session,
    topic_id: str,
    module_id: str,
):
    return (
        db.query(Lesson)
        .join(
            LessonTopic,
            LessonTopic.lesson_id == Lesson.id,
        )
        .filter(
            LessonTopic.topic_id == topic_id,
            Lesson.module_id == module_id,
        )
        .order_by(
            Lesson.display_order.asc(),
        )
        .all()
    )
