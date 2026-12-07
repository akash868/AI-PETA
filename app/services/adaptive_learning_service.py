
from datetime import datetime, timezone

from fastapi import HTTPException, status
from app.schemas.adaptive_learning_schema import (StudentAdaptiveProfileResponse,
                                                  StudentPerformanceSummaryResponse,StudentRecommendedHistoryResponse,StudentRecommendedHistoryListResponse,StudentRecommendedLessonResponse,StudentRecommendedLessonListResponse)
from app.repository.adaptive_learning_repository import (get_skill_record, get_student_adaptive_profile,get_recommended_history,
                                                         get_course_difficulty,get_lesson_difficulty,get_topic_difficulty
                                                         ,get_recommended_lessons,get_student_adaptive_learning_record,get_student_adaptive_learning_history,get_lesson_progress,
                                                         get_latest_enrolled_course,get_latest_assessment_result,
                                                         get_course_lesson_completion,get_completed_lesson_timings)
from app.models.student_adaptive_profile_model import LearningPace
from sqlalchemy.orm import Session
from app.core.enums import AdaptiveDifficulty, AIRecommendationStatus, LearningPathStatus
from app.models.course_model import Course, CourseStatus
from app.models.coursemodule_model import CourseModule
from app.models.learning_path_model import LearningPath
from app.models.lesson_model import Lesson
from app.models.lesson_topic_mapping_model import LessonTopic
from app.models.module_topic_mapping_model import ModuleTopic


LOW_SCORE_THRESHOLD = 40
HIGH_SCORE_THRESHOLD = 75
DIFFICULTY_ORDER = [
    AdaptiveDifficulty.BEGINNER,
    AdaptiveDifficulty.INTERMEDIATE,
    AdaptiveDifficulty.ADVANCED,
]


def _level_from_percentage(percentage):
    if percentage is None:
        return None
    if percentage < LOW_SCORE_THRESHOLD:
        return AdaptiveDifficulty.BEGINNER
    if percentage < HIGH_SCORE_THRESHOLD:
        return AdaptiveDifficulty.INTERMEDIATE
    return AdaptiveDifficulty.ADVANCED


def _shift_difficulty(difficulty, step: int):
    if difficulty not in DIFFICULTY_ORDER:
        return difficulty
    index = DIFFICULTY_ORDER.index(difficulty) + step
    return DIFFICULTY_ORDER[max(0, min(index, len(DIFFICULTY_ORDER) - 1))]


def _get_proficiency_level(skill_record, adaptive_profile, recent_quiz_score=None):
    if skill_record and skill_record.overall_mastery_percentage is not None:
        return _level_from_percentage(skill_record.overall_mastery_percentage)

    if recent_quiz_score is not None:
        return _level_from_percentage(recent_quiz_score)

    if adaptive_profile:
        return adaptive_profile.current_difficulty

    return None


def _get_recent_quiz_score(db: Session, student_profile_id: str, adaptive_profile):
    if adaptive_profile and adaptive_profile.recent_quiz_score is not None:
        return round(float(adaptive_profile.recent_quiz_score), 2)

    latest_result = get_latest_assessment_result(db, student_profile_id)
    if latest_result and latest_result.percentage is not None:
        return round(float(latest_result.percentage), 2)

    return None


FAST_PACE_RATIO = 0.9
SLOW_PACE_RATIO = 1.5


def _get_lesson_completion(db: Session, student_profile_id: str, enrolled_course, adaptive_profile):
    if enrolled_course:
        completion = get_course_lesson_completion(db, student_profile_id, enrolled_course.id)
        if completion is not None:
            return completion

    if adaptive_profile and adaptive_profile.lesson_completion_rate is not None:
        return round(float(adaptive_profile.lesson_completion_rate), 2)

    return None


def _get_learning_pace(db: Session, student_profile_id: str, adaptive_profile):
    # Pace = time spent on completed lessons relative to their length.
    timings = get_completed_lesson_timings(db, student_profile_id)
    if timings:
        time_spent = sum(spent for spent, _ in timings)
        duration = sum(length for _, length in timings)
        ratio = time_spent / duration
        if ratio <= FAST_PACE_RATIO:
            return LearningPace.FAST
        if ratio <= SLOW_PACE_RATIO:
            return LearningPace.MODERATE
        return LearningPace.SLOW

    if adaptive_profile and adaptive_profile.learning_pace:
        return adaptive_profile.learning_pace

    return None


def _get_performance_based_recommendation(
    current_difficulty,
    current_proficiency_level,
    recent_quiz_score,
    adaptive_profile,
):
    if recent_quiz_score is not None and current_difficulty:
        if recent_quiz_score >= HIGH_SCORE_THRESHOLD:
            return _shift_difficulty(current_difficulty, 1)
        if recent_quiz_score < LOW_SCORE_THRESHOLD:
            return _shift_difficulty(current_difficulty, -1)
        return current_difficulty

    if adaptive_profile and adaptive_profile.recommended_difficulty:
        return adaptive_profile.recommended_difficulty

    if (
        current_difficulty in DIFFICULTY_ORDER
        and current_proficiency_level in DIFFICULTY_ORDER
        and DIFFICULTY_ORDER.index(current_proficiency_level)
        > DIFFICULTY_ORDER.index(current_difficulty)
    ):
        return current_proficiency_level

    return current_difficulty or current_proficiency_level


def _format_level(level) -> str:
    value = getattr(level, "value", level)
    return value.capitalize() if value else ""


def _build_recommendation_message(
    current_difficulty,
    current_proficiency_level,
    recommended_difficulty,
    recent_quiz_score,
) -> str:
    if (
        current_difficulty not in DIFFICULTY_ORDER
        or recommended_difficulty not in DIFFICULTY_ORDER
    ):
        return "Complete a lesson or quiz so we can personalize your learning path."

    if recent_quiz_score is not None:
        basis = f"your recent quiz score of {recent_quiz_score:g}%"
    elif current_proficiency_level:
        basis = f"your {_format_level(current_proficiency_level)} proficiency level"
    else:
        basis = "your progress so far"

    current_rank = DIFFICULTY_ORDER.index(current_difficulty)
    recommended_rank = DIFFICULTY_ORDER.index(recommended_difficulty)

    if recommended_rank > current_rank:
        return (
            f"Great progress! Based on {basis}, you're ready to move up to "
            f"{_format_level(recommended_difficulty)} content."
        )
    if recommended_rank < current_rank:
        return (
            f"Based on {basis}, we recommend revisiting "
            f"{_format_level(recommended_difficulty)} content to strengthen your fundamentals."
        )
    if recommended_difficulty == AdaptiveDifficulty.ADVANCED:
        return f"Excellent work! Based on {basis}, keep challenging yourself with Advanced content."
    if recent_quiz_score is None:
        return (
            f"Keep learning at the {_format_level(current_difficulty)} level and take a quiz "
            "to unlock a personalized recommendation."
        )
    return (
        f"Based on {basis}, keep practicing at the {_format_level(current_difficulty)} "
        f"level. Score {HIGH_SCORE_THRESHOLD}% or more to move up."
    )


def _difficulty_change_reason(current_difficulty, recommended_difficulty, quiz_score=None) -> str:
    if (
        current_difficulty not in DIFFICULTY_ORDER
        or recommended_difficulty not in DIFFICULTY_ORDER
    ):
        return "Initial Assessment"

    current_rank = DIFFICULTY_ORDER.index(current_difficulty)
    recommended_rank = DIFFICULTY_ORDER.index(recommended_difficulty)

    if recommended_rank > current_rank:
        return "Strong Quiz Score" if quiz_score is not None else "Improved Progress"
    if recommended_rank < current_rank:
        return "Low Quiz Score" if quiz_score is not None else "Needs Revision"
    if recommended_difficulty == AdaptiveDifficulty.ADVANCED:
        return "Excellent Performance"
    if quiz_score is None:
        return "No Quiz Attempted Yet"
    return "Steady Progress"


def _difficulty_change_title(current_difficulty, recommended_difficulty) -> str:
    if (
        current_difficulty not in DIFFICULTY_ORDER
        or recommended_difficulty not in DIFFICULTY_ORDER
    ):
        return f"Start at {_format_level(recommended_difficulty or current_difficulty) or 'Beginner'}"

    current_rank = DIFFICULTY_ORDER.index(current_difficulty)
    recommended_rank = DIFFICULTY_ORDER.index(recommended_difficulty)

    if recommended_rank > current_rank:
        return f"Move up to {_format_level(recommended_difficulty)}"
    if recommended_rank < current_rank:
        return f"Revisit {_format_level(recommended_difficulty)}"
    return f"Continue at {_format_level(current_difficulty)}"


def _adaptive_history_reason(record) -> str:
    if record.reason:
        return record.reason

    return _difficulty_change_reason(
        record.current_difficulty,
        record.recommended_difficulty,
    )


def _get_recommended_difficulty(current_proficiency_level):
    if current_proficiency_level == AdaptiveDifficulty.BEGINNER:
        return AdaptiveDifficulty.INTERMEDIATE
    if current_proficiency_level == AdaptiveDifficulty.INTERMEDIATE:
        return AdaptiveDifficulty.ADVANCED
    return current_proficiency_level


def _to_adaptive_difficulty(course_difficulty):
    if not course_difficulty:
        return None

    value = getattr(course_difficulty, "value", course_difficulty)
    try:
        return AdaptiveDifficulty(value)
    except ValueError:
        return None


def _get_default_recommended_lessons(
    db: Session,
    student_profile_id: str,
    limit: int = 5,
):
    learning_path = (
        db.query(LearningPath)
        .filter(
            LearningPath.student_profile_id == student_profile_id,
            LearningPath.status == LearningPathStatus.ACTIVE,
        )
        .order_by(LearningPath.generated_at.desc())
        .first()
    )

    if learning_path and learning_path.items:
        topic_ids = [item.topic_id for item in learning_path.items]
        module_topic_rows = (
            db.query(ModuleTopic)
            .filter(ModuleTopic.topic_id.in_(topic_ids))
            .all()
        )
        module_ids = [row.module_id for row in module_topic_rows]
        allowed_lesson_ids = {
            row.lesson_id
            for row in db.query(LessonTopic.lesson_id)
            .filter(LessonTopic.topic_id.in_(topic_ids))
            .all()
        }

        if module_ids and allowed_lesson_ids:
            lessons = (
                db.query(Lesson)
                .join(CourseModule, Lesson.module_id == CourseModule.id)
                .filter(
                    Lesson.module_id.in_(module_ids),
                    Lesson.id.in_(allowed_lesson_ids),
                )
                .order_by(CourseModule.display_order, Lesson.display_order)
                .limit(limit)
                .all()
            )
            if lessons:
                return lessons

    enrolled_course = get_latest_enrolled_course(
        db,
        student_profile_id,
    )

    if enrolled_course:
        lessons = (
            db.query(Lesson)
            .join(CourseModule, Lesson.module_id == CourseModule.id)
            .filter(CourseModule.course_id == enrolled_course.id)
            .order_by(CourseModule.display_order, Lesson.display_order)
            .limit(limit)
            .all()
        )
        if lessons:
            return lessons

    return (
        db.query(Lesson)
        .join(CourseModule, Lesson.module_id == CourseModule.id)
        .join(Course, CourseModule.course_id == Course.id)
        .filter(
            Course.status == CourseStatus.PUBLISHED,
            Course.is_active.is_(True),
        )
        .order_by(Course.created_at.desc(), CourseModule.display_order, Lesson.display_order)
        .limit(limit)
        .all()
    )


def get_student_adaptive_profile_service(
    db: Session,
    student_profile_id: str,
):
    adaptive_profile = get_student_adaptive_profile(
        db,
        student_profile_id,
    )
    skill_record = get_skill_record(
        db,
        student_profile_id,
    )
    enrolled_course = get_latest_enrolled_course(
        db,
        student_profile_id,
    )
    recent_quiz_score = _get_recent_quiz_score(
        db,
        student_profile_id,
        adaptive_profile,
    )

    if (
        not adaptive_profile
        and not skill_record
        and not enrolled_course
        and recent_quiz_score is None
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Adaptive profile not found.",
        )

    enrolled_course_difficulty = _to_adaptive_difficulty(
        enrolled_course.difficulty_level if enrolled_course else None
    )
    current_proficiency_level = _get_proficiency_level(
        skill_record,
        adaptive_profile,
        recent_quiz_score,
    ) or enrolled_course_difficulty
    current_difficulty = (
        enrolled_course_difficulty
        or (
            adaptive_profile.current_difficulty
            if adaptive_profile
            else current_proficiency_level
        )
    )
    recommended_difficulty = _get_performance_based_recommendation(
        current_difficulty,
        current_proficiency_level,
        recent_quiz_score,
        adaptive_profile,
    )

    return StudentAdaptiveProfileResponse(
        current_difficulty=current_difficulty,
        current_proficiency_level=current_proficiency_level,
        recommended_difficulty=recommended_difficulty,
        recent_quiz_score=recent_quiz_score,
        recommendation_message=_build_recommendation_message(
            current_difficulty,
            current_proficiency_level,
            recommended_difficulty,
            recent_quiz_score,
        ),
    )

def get_performance_summary_service(
    db: Session,
    student_profile_id: str,
):
    adaptive_profile = get_student_adaptive_profile(
        db,
        student_profile_id,
    )
    skill_record = get_skill_record(
        db,
        student_profile_id,
    )
    enrolled_course = get_latest_enrolled_course(
        db,
        student_profile_id,
    )

    
    recent_quiz_score = _get_recent_quiz_score(
        db,
        student_profile_id,
        adaptive_profile,
    )

    if recent_quiz_score is None and not adaptive_profile and not skill_record and not enrolled_course:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Adaptive profile not found.",
        )

    enrolled_course_difficulty = _to_adaptive_difficulty(
        enrolled_course.difficulty_level if enrolled_course else None
    )
    current_proficiency_level = _get_proficiency_level(
        skill_record,
        adaptive_profile,
        recent_quiz_score,
    ) or enrolled_course_difficulty
    current_difficulty = (
        enrolled_course_difficulty
        or (
            adaptive_profile.current_difficulty
            if adaptive_profile
            else current_proficiency_level
        )
    )

    recommended_difficulty = _get_performance_based_recommendation(
        current_difficulty,
        current_proficiency_level,
        recent_quiz_score,
        adaptive_profile,
    )

    return StudentPerformanceSummaryResponse(
        current_difficulty=current_difficulty,
        current_proficiency_level=current_proficiency_level,
        recommended_difficulty=recommended_difficulty,
        learning_pace=_get_learning_pace(
            db,
            student_profile_id,
            adaptive_profile,
        ),
        lesson_completion=_get_lesson_completion(
            db,
            student_profile_id,
            enrolled_course,
            adaptive_profile,
        ),
        quiz_score=recent_quiz_score,
        recommendation_message=_build_recommendation_message(
            current_difficulty,
            current_proficiency_level,
            recommended_difficulty,
            recent_quiz_score,
        ),
    )

def get_recommended_history_service(
    db: Session,
    student_profile_id: str,
):
    adaptive_profile = get_student_adaptive_profile(
        db,
        student_profile_id,
    )
    skill_record = get_skill_record(
        db,
        student_profile_id,
    )
    enrolled_course = get_latest_enrolled_course(
        db,
        student_profile_id,
    )
    recommended_history_items = get_recommended_history(
        db,
        student_profile_id,
    )
    adaptive_history_items = get_student_adaptive_learning_history(
        db,
        student_profile_id,
    )

    recent_quiz_score = _get_recent_quiz_score(
        db,
        student_profile_id,
        adaptive_profile,
    )

    # Same derivation as get_student_adaptive_profile_service so the history
    # page agrees with the Adaptive Learning overview.
    enrolled_course_difficulty = _to_adaptive_difficulty(
        enrolled_course.difficulty_level if enrolled_course else None
    )
    current_proficiency_level = _get_proficiency_level(
        skill_record,
        adaptive_profile,
        recent_quiz_score,
    ) or enrolled_course_difficulty
    current_level = (
        enrolled_course_difficulty
        or (
            adaptive_profile.current_difficulty
            if adaptive_profile
            else current_proficiency_level
        )
    )

    # (sort key, entry) pairs so both sources merge in date order.
    entries = []

    for item in recommended_history_items:
        difficulty = None
        if item.topic_id:
            difficulty = get_topic_difficulty(
                db=db,
                topic_id=item.topic_id,
                student_profile_id=student_profile_id,
            )
        elif item.lesson_id:
            difficulty = get_lesson_difficulty(
                db=db,
                lesson_id=item.lesson_id
            )
        elif item.course_id:
            difficulty = get_course_difficulty(
                db=db,
                course_id=item.course_id,
                student_profile_id=student_profile_id,
            )

        entries.append((
            item.generated_at,
            StudentRecommendedHistoryResponse(
                date=item.generated_at.strftime("%d-%b-%Y"),
                reason=item.reason,
                recommendation_type=item.recommendation_type,
                title=item.title,
                status=item.status,
                difficulty=_to_adaptive_difficulty(difficulty),
            ),
        ))

    for item in adaptive_history_items:
        entries.append((
            item.evaluated_at,
            StudentRecommendedHistoryResponse(
                date=item.evaluated_at.strftime("%d-%b-%Y"),
                reason=_adaptive_history_reason(item),
                recommendation_type="ADAPTIVE_LEARNING",
                title=_difficulty_change_title(
                    item.current_difficulty,
                    item.recommended_difficulty,
                ),
                status=(
                    AIRecommendationStatus.COMPLETED
                    if item.current_difficulty == item.recommended_difficulty
                    else AIRecommendationStatus.PENDING
                ),
                difficulty=item.recommended_difficulty,
            ),
        ))

    entries.sort(key=lambda entry: entry[0].replace(tzinfo=None), reverse=True)
    history = [entry for _, entry in entries]

    if not history and current_level:
        recommended_difficulty = _get_performance_based_recommendation(
            current_level,
            current_proficiency_level,
            recent_quiz_score,
            adaptive_profile,
        )
        recommendation_date = (
            adaptive_profile.updated_at
            if adaptive_profile and adaptive_profile.updated_at
            else adaptive_profile.created_at
            if adaptive_profile and adaptive_profile.created_at
            else datetime.now(timezone.utc)
        )
        history.append(
            StudentRecommendedHistoryResponse(
                date=recommendation_date.strftime("%d-%b-%Y"),
                reason=_difficulty_change_reason(
                    current_level,
                    recommended_difficulty,
                    recent_quiz_score,
                ),
                recommendation_type="ADAPTIVE_LEARNING",
                title=_difficulty_change_title(
                    current_level,
                    recommended_difficulty,
                ),
                status=AIRecommendationStatus.PENDING,
                difficulty=recommended_difficulty,
            )
        )

    return StudentRecommendedHistoryListResponse(
        history=history,
        current_level=current_level,
    )


def get_recommended_lessons_service(
    db: Session,
    student_profile_id: str,
):
    adaptive_learning_record = get_student_adaptive_learning_record(
        db,
        student_profile_id,
    )

    adaptive_profile = get_student_adaptive_profile(
        db,
        student_profile_id,
    )

    recommended_lessons = get_recommended_lessons(
        db,
        student_profile_id,
    )

    if not recommended_lessons:
        recommended_lessons = _get_default_recommended_lessons(
            db,
            student_profile_id,
        )

    if not recommended_lessons:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recommended lessons not found.",
        )

    current_level = (
        adaptive_profile.current_difficulty
        if adaptive_profile
        else AdaptiveDifficulty.BEGINNER
    )
    previous_level = (
        adaptive_learning_record.previous_difficulty
        if adaptive_learning_record
        else current_level
    )
    recommended_difficulty = (
        adaptive_learning_record.recommended_difficulty
        if adaptive_learning_record
        else (
            adaptive_profile.recommended_difficulty
            if adaptive_profile
            else _get_recommended_difficulty(current_level)
        )
    )

    return StudentRecommendedLessonListResponse(
        lessons=[
            StudentRecommendedLessonResponse(
                lesson_id=lesson.id,
                title=lesson.lesson_title,
                difficulty=_to_adaptive_difficulty(
                    getattr(
                        lesson,
                        "difficulty_level",
                        None,
                    )
                    or get_lesson_difficulty(
                        db=db,
                        lesson_id=lesson.id,
                    )
                ),
                is_lesson_completed=get_lesson_progress(
                    db=db,
                    student_profile_id=student_profile_id,
                    lesson_id=lesson.id
                ),
                recommendation_type=getattr(
                    lesson,
                    "recommendation_type",
                    "LESSON",
                ),
                status=getattr(lesson, "status", None),
                duration=lesson.duration_seconds,
            )
            for lesson in recommended_lessons
        ],
        previous_level=previous_level,
        current_level=current_level,
        recommended_difficulty=recommended_difficulty,
    )
