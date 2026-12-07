

import re

from app.models import (StudentAdaptiveProfile,SkillGapAnalysis,AIRecommendation
                        ,Course,Lesson,CourseModule,ModuleTopic,AdaptiveLearningRecord,LessonProgress)
from app.core.enums import AIRecommendationType
from app.models.course_model import CourseStatus
from app.models.assessment_result_model import AssessmentResult
from app.models.assessment_submission_model import AssessmentSubmission
from app.models.student_course_assessment_model import (
    EnrollmentStatus,
    StudentCourseAssessment,
)
from sqlalchemy.orm import Session


def get_student_adaptive_profile(
    db: Session,
    student_profile_id: str,
):
    return (
        db.query(StudentAdaptiveProfile)
        .filter(
            StudentAdaptiveProfile.student_profile_id
            == student_profile_id
        )
        .first()
    )

def get_student_adaptive_learning_record(
    db: Session,
    student_profile_id: str,
):
    return (
        db.query(AdaptiveLearningRecord)
        .filter(
            AdaptiveLearningRecord.student_profile_id
            == student_profile_id
        )
        .order_by(
            AdaptiveLearningRecord.evaluated_at.desc()
        )
        .first()
    )

def get_student_adaptive_learning_history(
    db: Session,
    student_profile_id: str,
    limit: int = 10,
):
    return (
        db.query(AdaptiveLearningRecord)
        .filter(
            AdaptiveLearningRecord.student_profile_id
            == student_profile_id
        )
        .order_by(
            AdaptiveLearningRecord.evaluated_at.desc()
        )
        .limit(limit)
        .all()
    )

def get_skill_record(
    db: Session,
    student_profile_id: str,
):
    return (
        db.query(SkillGapAnalysis)
        .filter(
            SkillGapAnalysis.student_profile_id
            == student_profile_id
        )
        .first()
    )

def get_latest_enrolled_course(
    db: Session,
    student_profile_id: str,
):
    return (
        db.query(Course)
        .join(
            StudentCourseAssessment,
            StudentCourseAssessment.course_id == Course.id,
        )
        .filter(
            StudentCourseAssessment.student_profile_id == student_profile_id,
            StudentCourseAssessment.enrollment_status.in_(
                [
                    EnrollmentStatus.ACTIVE,
                    EnrollmentStatus.COMPLETED,
                ]
            ),
            Course.is_active == True,
            Course.status == CourseStatus.PUBLISHED,
        )
        .order_by(
            StudentCourseAssessment.updated_at.desc(),
            StudentCourseAssessment.created_at.desc(),
        )
        .first()
    )

def get_recommended_history(
    db: Session,
    student_profile_id: str,
):
    # Course recommendations belong to the AI Course Recommendations page;
    # adaptive history only covers lesson/topic/revision/quiz suggestions.
    return (
        db.query(AIRecommendation)
        .filter(
            AIRecommendation.student_profile_id
            == student_profile_id,
            AIRecommendation.recommendation_type
            != AIRecommendationType.COURSE,
        )
        .order_by(
            AIRecommendation.generated_at.desc()
        )
        .all()
    )

def get_recommended_lessons(
    db: Session,
    student_profile_id: str,
):
    recommendations = (
        db.query(AIRecommendation)
        .filter(
            AIRecommendation.student_profile_id == student_profile_id,
            AIRecommendation.recommendation_type == AIRecommendationType.LESSON,
            AIRecommendation.lesson_id.isnot(None),
        )
        .all()
    )

    recommended_lessons = []

    for recommendation in recommendations:
        lesson = (
            db.query(Lesson)
            .filter(
                Lesson.id == recommendation.lesson_id
            )
            .first()
        )

        if not lesson:
            continue

        difficulty = get_lesson_difficulty(
            db=db,
            lesson_id=recommendation.lesson_id,
        )
        lesson.status=recommendation.status
        lesson.recommendation_type=recommendation.recommendation_type
        lesson.difficulty_level = difficulty

        recommended_lessons.append(lesson)

    return recommended_lessons

def get_course_difficulty(
    db: Session,
    course_id: str,
    student_profile_id: str,
):
    course =db.query(Course).filter(Course.id == course_id).first()
    if not course:
        return None 
    return course.difficulty_level

def get_lesson_difficulty(
    db: Session,
    lesson_id: str
):
    lesson = db.query(Lesson).filter(Lesson.id == lesson_id).first()
    if not lesson:
        return None
    module = db.query(CourseModule).filter(CourseModule.id == lesson.module_id).first()
    if not module:
        return None
    course = db.query(Course).filter(Course.id == module.course_id).first()
    if not course:
        return None
    return course.difficulty_level

def get_topic_difficulty(
    db: Session,
    topic_id: str,
    student_profile_id: str,
):
    
    topic = db.query(ModuleTopic).filter(ModuleTopic.topic_id == topic_id).first()
    if not topic:
        return None
    module = db.query(CourseModule).filter(CourseModule.id == topic.module_id).first()
    if not module:
        return None
    course = db.query(Course).filter(Course.id == module.course_id).first()
    if not course:
        return None
    return course.difficulty_level

def get_lesson_progress(
    db: Session,
    student_profile_id: str,
    lesson_id: str,
):
    lesson_progress = (
        db.query(LessonProgress)
        .filter(
            LessonProgress.student_profile_id == student_profile_id,
            LessonProgress.lesson_id == lesson_id,
        )
        .first()
    )

    return lesson_progress.is_completed if lesson_progress else False


def get_latest_assessment_result(
    db: Session,
    student_profile_id: str,
):
    return (
        db.query(AssessmentResult)
        .join(
            AssessmentSubmission,
            AssessmentSubmission.id == AssessmentResult.submission_id,
        )
        .filter(
            AssessmentSubmission.student_profile_id == student_profile_id,
        )
        .order_by(
            AssessmentResult.evaluated_at.desc()
        )
        .first()
    )


def get_course_lesson_completion(
    db: Session,
    student_profile_id: str,
    course_id: str,
):
    lesson_ids = [
        row.id
        for row in db.query(Lesson.id)
        .join(CourseModule, Lesson.module_id == CourseModule.id)
        .filter(CourseModule.course_id == course_id)
        .all()
    ]
    if not lesson_ids:
        return None

    completed = (
        db.query(LessonProgress)
        .filter(
            LessonProgress.student_profile_id == student_profile_id,
            LessonProgress.lesson_id.in_(lesson_ids),
            LessonProgress.is_completed.is_(True),
        )
        .count()
    )
    return round(completed * 100 / len(lesson_ids), 2)


def get_completed_lesson_timings(
    db: Session,
    student_profile_id: str,
):
    # (time spent, lesson duration) pairs for completed lessons, used to
    # judge how quickly the student works through content.
    return (
        db.query(LessonProgress.time_spent_seconds, Lesson.duration_seconds)
        .join(Lesson, Lesson.id == LessonProgress.lesson_id)
        .filter(
            LessonProgress.student_profile_id == student_profile_id,
            LessonProgress.is_completed.is_(True),
            LessonProgress.time_spent_seconds > 0,
            Lesson.duration_seconds > 0,
        )
        .all()
    )
