
from datetime import date, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.user_model import User
from app.services.content_url_service import resolve_secure_content_url
from app.repository.student_progress_repository import (
    get_lesson_by_id,
    get_student_profile_by_user_id,
    get_student_course_progress,
    get_student_lesson_progress,
    get_student_learning_history,
    get_student_profile_by_user_id,
    get_student_lesson_progress,
    get_student_learning_activities,
    get_student_completed_course_history,

    get_module_by_id,
    get_topic_by_id,
    get_course_by_id,
    get_pending_ai_recommendations,
    get_completed_lesson_ids,
    get_student_courses_for_continue_learning,
    get_course_topics,
    get_topic_lessons,
    get_ai_recommendation_batches,
    get_ai_recommendations_by_batch,
    get_course_for_curriculum,
    get_curriculum_topics,
    get_curriculum_modules,
    get_curriculum_lessons,
    # get_pending_ai_recommendations
    get_recommended_course,
    get_recommended_course_modules,
    get_recommended_module_lessons,
    get_course_modules_for_continue_learning,
    get_module_lessons_for_continue_learning,
    get_recommended_topic,
    get_topic_modules_for_recommendation,
    get_topic_lessons_for_recommendation,
    get_ai_recommendation_by_id,
    get_student_skill_growth_data,
    get_student_assessment_results,

)
from app.models.ai_recommendation_model import AIRecommendation
from app.models.lesson_model import Lesson
from app.models.coursemodule_model import CourseModule
from app.models.learning_path_model import LearningPath
from app.models.lesson_progress_model import LessonProgress
from app.models.lesson_topic_mapping_model import LessonTopic
from app.models.topic_model import Topic
from app.models.module_topic_mapping_model import ModuleTopic

from app.core.enums import (
    LearningActivityStatus,
    AIRecommendationStatus,
    AIRecommendationType,
    LearningPathStatus,
)
from app.schemas.student_progress_schema import (
    CourseProgressItem,
    RecommendedNextStep,
    StudentLearningProgressResponse,
    # CourseProgressDetail,
    # StudentCourseProgressResponse,
    WeeklyActivityItem,
    StudentActivityResponse,
    SkillGrowthItem,
    StudentSkillGrowthResponse,
    AIRecommendedStep,
    AIRecommendedStepsResponse,
    LearningHistoryItem,
    StudentLearningHistoryResponse,
    CourseProgressDetail,
    StudentCourseProgressResponse,
    ContinueLearningResponse,
    CurriculumLessonResponse,
    CurriculumModuleResponse,
    CurriculumTopicResponse,
    StudentCurriculumResponse,
    RecommendedCourseResponse,
    RecommendedModuleResponse,
    RecommendedLessonResponse,
    RecommendedTopicResponse,
    RecommendedTopicModuleResponse,
    RecommendedTopicLessonResponse,
)
from app.core.enums import LearningActivityStatus

import csv
from io import StringIO

from app.core.enums import LearningActivityType
# from app.core.enums import LearningActivityType
class StudentProgressService:
    def _get_fallback_skill_growth(
        self,
        db: Session,
        student_profile_id: str,
    ) -> StudentSkillGrowthResponse:
        learning_path = (
            db.query(LearningPath)
            .filter(
                LearningPath.student_profile_id == student_profile_id,
                LearningPath.status == LearningPathStatus.ACTIVE,
            )
            .order_by(LearningPath.generated_at.desc())
            .first()
        )

        if not learning_path or not learning_path.items:
            return StudentSkillGrowthResponse(
                overall_improvement=0,
                skills=[],
            )

        # Was N+1: this loop ran a Lesson query and a LessonProgress query per
        # learning-path item, plus a lazy load of item.topic for the name. Same
        # rows, same output, now three queries regardless of item count.
        topic_ids = [item.topic_id for item in learning_path.items]

        lesson_rows = (
            db.query(Lesson, LessonTopic.topic_id)
            .join(
                LessonTopic,
                LessonTopic.lesson_id == Lesson.id,
            )
            .filter(LessonTopic.topic_id.in_(topic_ids))
            .order_by(Lesson.display_order.asc())
            .all()
        )

        lessons_by_topic_id: dict[str, list[Lesson]] = {}
        for lesson, topic_id in lesson_rows:
            lessons_by_topic_id.setdefault(topic_id, []).append(lesson)

        all_lesson_ids = [lesson.id for lesson, _ in lesson_rows]

        progress_by_lesson_id = {}
        if all_lesson_ids:
            progress_by_lesson_id = {
                progress.lesson_id: progress
                for progress in (
                    db.query(LessonProgress)
                    .filter(
                        LessonProgress.student_profile_id == student_profile_id,
                        LessonProgress.lesson_id.in_(all_lesson_ids),
                    )
                    .all()
                )
            }

        topic_names = {
            topic.id: topic.name
            for topic in db.query(Topic).filter(Topic.id.in_(topic_ids)).all()
        }

        skills = []

        for item in learning_path.items:
            lessons = lessons_by_topic_id.get(item.topic_id, [])

            if lessons:
                total_progress = 0
                for lesson in lessons:
                    progress = progress_by_lesson_id.get(lesson.id)
                    if progress and progress.is_completed:
                        total_progress += 100
                    elif progress and progress.watch_percentage is not None:
                        total_progress += progress.watch_percentage

                current_level = round(total_progress / len(lessons))
            else:
                current_level = 0

            last_month_level = 0
            skills.append(
                SkillGrowthItem(
                    skill_name=topic_names.get(item.topic_id),
                    current_level=current_level,
                    last_month_level=last_month_level,
                    improvement_percentage=current_level - last_month_level,
                )
            )

        overall_improvement = (
            round(
                sum(skill.current_level for skill in skills)
                / len(skills)
            )
            if skills
            else 0
        )

        return StudentSkillGrowthResponse(
            overall_improvement=overall_improvement,
            skills=skills,
        )

    def get_my_learning_progress(self,current_user: User,db: Session):
        try:

            student_profile = get_student_profile_by_user_id(db,current_user.id)

            if not student_profile:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Student profile not found.")

            course_progress_records = get_student_course_progress(db,student_profile.id)

            course_progress = []

            total_completed_lessons = 0
            total_lessons = 0

            for progress, course in course_progress_records:

                course_progress.append(
                    CourseProgressItem(
                        course_id=course.id,
                        course_name=course.title,
                        progress_percentage=progress.progress_percentage
                    ))

                total_completed_lessons += progress.completed_lessons
                
                total_lessons += progress.total_lessons

            if total_lessons > 0:
                overall_progress = round((total_completed_lessons/ total_lessons)* 100)
            else:
                overall_progress = 0

            lesson_progress_records = get_student_lesson_progress(db,student_profile.id)
            activity_records = get_student_learning_activities(db,student_profile.id)

            total_learning_seconds = (
                self._get_total_learning_seconds(
                    lesson_progress_records,
                    activity_records,
                )
            )
            total_learning_time = (
                self._format_learning_time(total_learning_seconds)
            )

            activity_dates = self._get_activity_dates(
                lesson_progress_records,
                activity_records,
            )
            learning_streak = self._calculate_learning_streak(activity_dates)

            recommendation_records = get_pending_ai_recommendations(db,student_profile.id)

            recommended_next_step = None

            if recommendation_records:

                recommendation = recommendation_records[0]

                recommended_next_step = (
                    RecommendedNextStep(
                        title=recommendation.title,
                        course_id=recommendation.course_id,
                        topic_id=recommendation.topic_id,
                        lesson_id=recommendation.lesson_id
                    )
                )

            latest_activity_datetime = self._get_latest_activity_datetime(
                lesson_progress_records,
                activity_records,
            )
                        
            if latest_activity_datetime:

                last_updated_at = latest_activity_datetime.isoformat()

            else:

                last_updated_at = None

            assessment_results = get_student_assessment_results(
                db,
                student_profile.id,
            )
            assessment_accuracy = self._average_result_field(
                assessment_results,
                "accuracy",
            )

            skill_improvement = self._build_skill_growth(
                db,
                student_profile.id,
            ).overall_improvement

            return StudentLearningProgressResponse(
                overall_progress=overall_progress,
                learning_streak=learning_streak,
                total_learning_time=total_learning_time,
                assessment_accuracy=assessment_accuracy,
                skill_improvement=skill_improvement,
                course_progress=course_progress,
                recommended_next_step=recommended_next_step,
                last_updated_at=last_updated_at
            )

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    @staticmethod
    def _average_result_field(assessment_results, field: str) -> int:
        values = [
            float(getattr(result, field) or 0)
            for result, _submission in assessment_results
        ]

        return round(sum(values) / len(values)) if values else 0

    @staticmethod
    def _get_total_learning_seconds(
        lesson_progress_records,
        activity_records,
    ):
        lesson_progress_seconds = sum(
            progress.time_spent_seconds or 0
            for progress in lesson_progress_records
        )

        activity_seconds = sum(
            activity.time_spent_seconds or 0
            for activity in activity_records
        )

        return lesson_progress_seconds + activity_seconds

    @staticmethod
    def _get_learning_seconds_by_date(
        lesson_progress_records,
        activity_records,
    ):
        learning_seconds_by_date = {}

        for progress in lesson_progress_records:
            activity_at = (
                progress.last_accessed_at
                or progress.completed_at
            )

            if not activity_at:
                continue

            activity_date = activity_at.date()
            learning_seconds_by_date[activity_date] = (
                learning_seconds_by_date.get(activity_date, 0)
                + (progress.time_spent_seconds or 0)
            )

        for activity in activity_records:
            activity_at = activity.started_at

            if (
                activity.status == LearningActivityStatus.COMPLETED
                and activity.completed_at
            ):
                activity_at = activity.completed_at

            if not activity_at:
                continue

            activity_date = activity_at.date()
            learning_seconds_by_date[activity_date] = (
                learning_seconds_by_date.get(activity_date, 0)
                + (activity.time_spent_seconds or 0)
            )

        return learning_seconds_by_date

    @staticmethod
    def _get_activity_dates(
        lesson_progress_records,
        activity_records,
    ):
        activity_dates = set()

        for progress in lesson_progress_records:
            if progress.last_accessed_at:
                activity_dates.add(progress.last_accessed_at.date())

            if progress.completed_at:
                activity_dates.add(progress.completed_at.date())

        for activity in activity_records:
            if activity.started_at:
                activity_dates.add(activity.started_at.date())

            if activity.completed_at:
                activity_dates.add(activity.completed_at.date())

        return activity_dates

    @staticmethod
    def _get_latest_activity_datetime(
        lesson_progress_records,
        activity_records,
    ):
        latest_activity_datetime = None

        for progress in lesson_progress_records:
            for timestamp in (
                progress.last_accessed_at,
                progress.completed_at,
            ):
                if timestamp and (
                    latest_activity_datetime is None
                    or timestamp > latest_activity_datetime
                ):
                    latest_activity_datetime = timestamp

        for activity in activity_records:
            for timestamp in (
                activity.started_at,
                activity.completed_at,
            ):
                if timestamp and (
                    latest_activity_datetime is None
                    or timestamp > latest_activity_datetime
                ):
                    latest_activity_datetime = timestamp

        return latest_activity_datetime

    @staticmethod
    def _calculate_learning_streak(activity_dates: set[date]):
        if not activity_dates:
            return 0

        today = date.today()
        yesterday = today - timedelta(days=1)

        if today not in activity_dates and yesterday not in activity_dates:
            return 0

        current_date = today if today in activity_dates else yesterday
        streak = 0

        while current_date in activity_dates:
            streak += 1
            current_date -= timedelta(days=1)

        return streak


    def get_my_course_progress(self,current_user: User,db: Session):
        try:
            student_profile = get_student_profile_by_user_id(db,current_user.id)

            if not student_profile:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Student profile not found.",)

            course_progress_records = get_student_course_progress(db,student_profile.id)
            
            courses = []

            total_completed_lessons = 0
            total_lessons = 0

            for progress, course in course_progress_records:

                if progress.progress_percentage == 100:
                    course_status = "COMPLETED"

                elif progress.progress_percentage > 0 and progress.progress_percentage<=99:
                    course_status = "IN_PROGRESS"

                else:
                    course_status = "NOT_STARTED"

                courses.append(
                    CourseProgressDetail(
                        course_id=course.id,
                        course_name=course.title,
                        progress_percentage=progress.progress_percentage,
                        status=course_status,
                    )
                )

                total_completed_lessons += progress.completed_lessons
                total_lessons += progress.total_lessons

            if total_lessons > 0:
                overall_completion = round(
                    (
                        total_completed_lessons
                        / total_lessons
                    )
                    * 100)
            else:
                overall_completion = 0

            return StudentCourseProgressResponse(
                courses=courses,
                overall_completion=overall_completion)

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def get_continue_learning(self,current_user: User,db: Session):
        try:

            student_profile = get_student_profile_by_user_id(db,current_user.id)

            if not student_profile:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Student profile not found.",
                )

            course_progress_records = (
                get_student_courses_for_continue_learning(
                    db,
                    student_profile.id,
                )
            )

            completed_lesson_ids = get_completed_lesson_ids(
                db,
                student_profile.id,
            )

            for progress, course in course_progress_records:

                # Skip completed courses
                if progress.progress_percentage == 100:
                    continue

                modules = get_course_modules_for_continue_learning(
                    db,
                    course.id,
                )

                for module in modules:

                    lessons = get_module_lessons_for_continue_learning(
                        db,
                        module.id,
                    )

                    if not lessons:
                        continue

                    for lesson in lessons:

                        if lesson.id not in completed_lesson_ids:

                            return ContinueLearningResponse(
                                course_id=course.id,
                                 module_id=module.id,
                                lesson_id=lesson.id,
                            )

            return None

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def get_my_curriculum(
    self,
    current_user: User,
    course_id: str,
    db: Session,
):
        try:

            student_profile = get_student_profile_by_user_id(
                db,
                current_user.id,
            )

            if not student_profile:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Student profile not found.",
                )

            course = get_course_for_curriculum(
                db,
                student_profile.id,
                course_id,
            )

            if not course:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Course not found.",
                )

            completed_lesson_ids = get_completed_lesson_ids(
                db,
                student_profile.id,
            )

            modules = get_curriculum_modules(
                db,
                course.id,
            )

            module_response = []

            for module in modules:

                lessons = get_curriculum_lessons(
                    db,
                    module.id,
                )

                lesson_response = []

                for lesson in lessons:

                    lesson_response.append(
                        CurriculumLessonResponse(
                            lesson_id=lesson.id,
                            lesson_title=lesson.lesson_title,
                            lesson_type=lesson.lesson_type.value,
                            duration_seconds=lesson.duration_seconds,
                            display_order=lesson.display_order,
                            is_completed=(
                                lesson.id
                                in completed_lesson_ids
                            ),
                        )
                    )

                module_response.append(
                    CurriculumModuleResponse(
                        module_id=module.id,
                        module_name=module.module_name,
                        display_order=module.display_order,
                        lessons=lesson_response,
                    )
                )

            return StudentCurriculumResponse(
                course_id=course.id,
                course_name=course.title,
                modules=module_response,
            )

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def get_recommended_course_details(
    self,
    course_id: str,
    current_user: User,
    db: Session,
):
        try:

            course = get_recommended_course(
                db,
                course_id,
            )

            if not course:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Course not found.",
                )

            modules = get_recommended_course_modules(
                db,
                course.id,
            )

            module_response = []

            for module in modules:

                lessons = get_recommended_module_lessons(
                    db,
                    module.id,
                )

                lesson_response = []

                for lesson in lessons:

                    lesson_response.append(
                        RecommendedLessonResponse(
                            lesson_id=lesson.id,
                            lesson_title=lesson.lesson_title,
                            lesson_description=lesson.lesson_description,
                            lesson_type=lesson.lesson_type.value,
                            duration_seconds=lesson.duration_seconds,
                            display_order=lesson.display_order,
                            is_preview=lesson.is_preview,
                        )
                    )

                module_response.append(
                    RecommendedModuleResponse(
                        module_id=module.id,
                        module_name=module.module_name,
                        description=module.description,
                        display_order=module.display_order,
                        lessons=lesson_response,
                    )
                )

            return RecommendedCourseResponse(
                course_id=course.id,
                course_name=course.title,
                description=course.description,
                thumbnail_url=resolve_secure_content_url(course.thumbnail_url),
                difficulty_level=course.difficulty_level.value,
                modules=module_response,
            )

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def get_recommended_topic_details(
    self,
    current_user: User,
    id: str,
    type: str,
    db: Session,
):
        try:
            if type == "TOPIC":
                topic = get_recommended_topic(
                    db,
                    id,
                )

                if not topic:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Recommended topic not found.",
                    )

                modules = get_topic_modules_for_recommendation(
                    db,
                    topic.id,
                )

                module_response = []

                for module in modules:
                    lessons = get_topic_lessons_for_recommendation(
                        db,
                        topic.id,
                        module.id,
                    )

                    lesson_response = []

                    for lesson in lessons:
                        lesson_response.append(
                            RecommendedTopicLessonResponse(
                                lesson_id=lesson.id,
                                lesson_title=lesson.lesson_title,
                                lesson_description=lesson.lesson_description,
                                lesson_type=lesson.lesson_type,
                                duration_seconds=lesson.duration_seconds,
                                display_order=lesson.display_order,
                                is_preview=lesson.is_preview,
                            )
                        )

                    module_response.append(
                        RecommendedTopicModuleResponse(
                            module_id=module.id,
                            module_name=module.module_name,
                            description=module.description,
                            display_order=module.display_order,
                            lessons=lesson_response,
                        )
                    )

                return RecommendedTopicResponse(
                    topic_id=topic.id,
                    topic_name=topic.name,
                    topic_description=topic.description,
                    course_id=topic.course_id,
                    modules=module_response,
                )

            elif type == "LESSON":

                lesson = get_lesson_by_id(
                    db,
                    id,
                )

                if not lesson:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Lesson not found.",
                    )

                module = get_module_by_id(
                    db,
                    lesson.module_id,
                )

                if not module:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Module not found.",
                    )

                course = get_course_by_id(
                    db,
                    module.course_id,
                )

                if not course:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Course not found.",
                    )

                lesson_response = RecommendedLessonResponse(
                    lesson_id=lesson.id,
                    lesson_title=lesson.lesson_title,
                    lesson_description=lesson.lesson_description,
                    lesson_type=lesson.lesson_type,
                    duration_seconds=lesson.duration_seconds,
                    display_order=lesson.display_order,
                    is_preview=lesson.is_preview,
                )

                module_response = RecommendedModuleResponse(
                    module_id=module.id,
                    module_name=module.module_name,
                    description=module.description,
                    display_order=module.display_order,
                    lessons=[lesson_response],
                )

                return RecommendedCourseResponse(
                    course_id=course.id,
                    course_name=course.title,
                    description=course.description,
                    thumbnail_url=resolve_secure_content_url(course.thumbnail_url),
                    difficulty_level=course.difficulty_level,
                    modules=[module_response],
                )

            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid recommendation type.",
                )

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def get_my_activity(self,current_user: User,db: Session):
        try:

            student_profile = get_student_profile_by_user_id(db,current_user.id)

            if not student_profile:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Student profile not found.")

            lesson_progress_records = get_student_lesson_progress(db,student_profile.id)

            # Get learning activities
            learning_activity_records = get_student_learning_activities(db,student_profile.id)
            today = date.today()
            learning_seconds_by_date = (
                self._get_learning_seconds_by_date(
                    lesson_progress_records,
                    learning_activity_records,
                )
            )

            todays_lessons_completed = 0

            for progress in lesson_progress_records:

                if not progress.completed_at:
                    continue

                if progress.completed_at.date() != today:
                    continue

                if progress.is_completed:
                    todays_lessons_completed += 1

            # Today's learning time
            todays_learning_time = self._format_learning_time(
                learning_seconds_by_date.get(today, 0)
            )

            monday = (today - timedelta(days=today.weekday()) )

            weekly_data = {}

            for index in range(7):

                activity_date = (monday+ timedelta(days=index))

                weekly_data[activity_date] = {
                    "learning_time_minutes": 0,
                    "lessons_completed": 0,
                }

            # Weekly learning time
            for activity_date, learning_seconds in learning_seconds_by_date.items():

                if activity_date not in weekly_data:
                    continue

                weekly_data[
                    activity_date
                ]["learning_time_minutes"] += (
                    learning_seconds
                    // 60
                )

            # Weekly completed lessons
            for progress in lesson_progress_records:

                if not progress.completed_at:
                    continue

                activity_date = (
                    progress.completed_at.date()
                )

                if activity_date not in weekly_data:
                    continue

                if progress.is_completed:

                    weekly_data[
                        activity_date
                    ]["lessons_completed"] += 1

            # Convert weekly data to response
            weekly_activity = []

            for activity_date in sorted(
                weekly_data.keys()
            ):

                weekly_activity.append(
                    WeeklyActivityItem(
                        date=activity_date.isoformat(),

                        learning_time_minutes=(
                            weekly_data[
                                activity_date
                            ]["learning_time_minutes"]
                        ),

                        lessons_completed=(
                            weekly_data[
                                activity_date
                            ]["lessons_completed"]
                        ),
                    )
                )
            todays_results = [
                (result, submission)
                for result, submission in get_student_assessment_results(
                    db,
                    student_profile.id,
                )
                if (submission.submitted_at or result.evaluated_at).date()
                == today
            ]
            practice_quizzes_completed = len(todays_results)
            average_quiz_score = self._average_result_field(
                todays_results,
                "percentage",
            )

            return StudentActivityResponse(
                lessons_completed=todays_lessons_completed,
                total_learning_time=todays_learning_time,
                practice_quizzes_completed=practice_quizzes_completed,
                average_quiz_score=average_quiz_score,
                weekly_activity=weekly_activity
            )

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def get_my_skill_growth(
    self,
    current_user: User,
    db: Session,
):
        try:

            student_profile = get_student_profile_by_user_id(
                db,
                current_user.id,
            )

            if not student_profile:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Student profile not found.",
                )

            return self._build_skill_growth(db, student_profile.id)

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def _build_skill_growth(
        self,
        db: Session,
        student_profile_id: str,
    ) -> StudentSkillGrowthResponse:
        (
            current_analysis,
            last_month_analysis,
        ) = get_student_skill_growth_data(
            db,
            student_profile_id,
        )

        if not current_analysis:
            return self._get_fallback_skill_growth(
                db,
                student_profile_id,
            )

        if last_month_analysis:
            overall_improvement = round(
                float(
                    current_analysis.overall_mastery_percentage
                )
                -
                float(
                    last_month_analysis.overall_mastery_percentage
                )
            )
        else:
            overall_improvement = 0

        current_items = current_analysis.items

        # Create a dictionary using topic_id
        current_topic_data = {
            item.topic_id: item
            for item in current_items
        }

        if last_month_analysis:
            last_month_items = last_month_analysis.items

            last_month_topic_data = {
                item.topic_id: item
                for item in last_month_items
            }
        else:
            last_month_topic_data = {}

        skills = []

        for topic_id, current_item in current_topic_data.items():

            current_level = round(
                float(
                    current_item.mastery_percentage
                )
            )

            last_month_item = last_month_topic_data.get(
                topic_id
            )

            if last_month_item:
                last_month_level = round(
                    float(
                        last_month_item.mastery_percentage
                    )
                )

                improvement_percentage = (
                    current_level
                    - last_month_level
                )

            else:
                last_month_level = 0
                improvement_percentage = 0

            skills.append(
                SkillGrowthItem(
                    skill_name=current_item.topic.name,
                    current_level=current_level,
                    last_month_level=last_month_level,
                    improvement_percentage=(
                        improvement_percentage
                    ),
                )
            )

        return StudentSkillGrowthResponse(
            overall_improvement=overall_improvement,
            skills=skills,
        )



    def get_my_ai_recommended_steps(self,current_user: User,db: Session):
        try:

            student_profile = get_student_profile_by_user_id(
                db,
                current_user.id,
            )

            if not student_profile:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Student profile not found.",
                )

            # Get all batches for this student.
            # Batches are returned from oldest to newest.
            batches = get_ai_recommendation_batches(
                db,
                student_profile.id,
            )

            # No recommendations at all
            if not batches:

                return AIRecommendedStepsResponse(
                    recommendations=[],
                    completed_count=0,
                    total_count=0,
                    total_estimated_learning_time="0 min",
                )

            current_recommendations = None
            for batch in batches:

                batch_id = batch.batch_id

                batch_recommendations = (
                    get_ai_recommendations_by_batch(
                        db,
                        student_profile.id,
                        batch_id,
                    )
                )

                if not batch_recommendations:
                    continue

                # Check whether this batch still has
                # PENDING or VIEWED recommendations.
                has_uncompleted_steps = any(
                    recommendation.status
                    in (
                        AIRecommendationStatus.PENDING,
                        AIRecommendationStatus.VIEWED,
                    )
                    for recommendation
                    in batch_recommendations
                )

                if has_uncompleted_steps:

                    current_recommendations = (
                        batch_recommendations
                    )

                    break

            # All batches are completed.
            #
            # In this case show the latest batch
            # as completed, instead of returning nothing.
            if current_recommendations is None:

                latest_batch_id = batches[-1].batch_id

                current_recommendations = (
                    get_ai_recommendations_by_batch(
                        db,
                        student_profile.id,
                        latest_batch_id,
                    )
                )

            completed_count = 0
            total_estimated_seconds = 0
            recommendations = []

            recommendation_durations = self._get_recommendation_durations(
                db,
                current_recommendations,
            )

            for recommendation in current_recommendations:

                completed = (
                    recommendation.status
                    == AIRecommendationStatus.COMPLETED
                )

                if completed:
                    completed_count += 1

                estimated_seconds = recommendation_durations.get(
                    recommendation.id,
                    0,
                )

                # Only unfinished steps contribute
                # to the remaining estimated time.
                if not completed:

                    total_estimated_seconds += (
                        estimated_seconds
                    )

                recommendations.append(
                    AIRecommendedStep(
                        recommendation_id=recommendation.id,
                        title=recommendation.title,
                        course_id=recommendation.course_id,
                        topic_id=recommendation.topic_id,
                        lesson_id=recommendation.lesson_id,

                        estimated_learning_time=(
                            self._format_learning_time(
                                estimated_seconds
                            )
                        ),
                        completed=completed,
                    )
                )

            return AIRecommendedStepsResponse(
                recommendations=recommendations,
                completed_count=completed_count,
                total_count=len(current_recommendations),
                total_estimated_learning_time=(
                    self._format_learning_time(
                        total_estimated_seconds
                    )
                ),
            )

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def _get_recommendation_durations(
        self,
        db: Session,
        recommendations: list[AIRecommendation],
    ) -> dict[str, int]:
        """Total lesson seconds per recommendation, in three queries.

        Same per-type rules as _get_recommendation_duration below, which is kept
        for single-recommendation callers. This exists because the caller loops
        over every recommendation in a batch, so the per-item version ran one
        query each.
        """
        course_ids = {
            r.course_id
            for r in recommendations
            if r.recommendation_type == AIRecommendationType.COURSE
            and r.course_id
        }
        topic_ids = {
            r.topic_id
            for r in recommendations
            if r.recommendation_type == AIRecommendationType.TOPIC
            and r.topic_id
        }
        lesson_ids = {
            r.lesson_id
            for r in recommendations
            if r.recommendation_type == AIRecommendationType.LESSON
            and r.lesson_id
        }

        seconds_by_course: dict[str, int] = {}
        if course_ids:
            rows = (
                db.query(
                    CourseModule.course_id,
                    func.coalesce(func.sum(Lesson.duration_seconds), 0),
                )
                .join(Lesson, Lesson.module_id == CourseModule.id)
                .filter(CourseModule.course_id.in_(course_ids))
                .group_by(CourseModule.course_id)
                .all()
            )
            seconds_by_course = {course_id: int(total) for course_id, total in rows}

        seconds_by_topic: dict[str, int] = {}
        if topic_ids:
            rows = (
                db.query(
                    ModuleTopic.topic_id,
                    func.coalesce(func.sum(Lesson.duration_seconds), 0),
                )
                .join(CourseModule, CourseModule.id == ModuleTopic.module_id)
                .join(Lesson, Lesson.module_id == CourseModule.id)
                .filter(ModuleTopic.topic_id.in_(topic_ids))
                .group_by(ModuleTopic.topic_id)
                .all()
            )
            seconds_by_topic = {topic_id: int(total) for topic_id, total in rows}

        seconds_by_lesson: dict[str, int] = {}
        if lesson_ids:
            rows = (
                db.query(Lesson.id, Lesson.duration_seconds)
                .filter(Lesson.id.in_(lesson_ids))
                .all()
            )
            seconds_by_lesson = {
                lesson_id: int(duration or 0) for lesson_id, duration in rows
            }

        durations: dict[str, int] = {}
        for recommendation in recommendations:
            if (
                recommendation.recommendation_type
                == AIRecommendationType.COURSE
                and recommendation.course_id
            ):
                durations[recommendation.id] = seconds_by_course.get(
                    recommendation.course_id, 0
                )
            elif (
                recommendation.recommendation_type
                == AIRecommendationType.TOPIC
                and recommendation.topic_id
            ):
                durations[recommendation.id] = seconds_by_topic.get(
                    recommendation.topic_id, 0
                )
            elif (
                recommendation.recommendation_type
                == AIRecommendationType.LESSON
                and recommendation.lesson_id
            ):
                durations[recommendation.id] = seconds_by_lesson.get(
                    recommendation.lesson_id, 0
                )
            else:
                durations[recommendation.id] = 0

        return durations

    def _get_recommendation_duration(self,db: Session,recommendation: AIRecommendation,):
        total_seconds = 0

        if (
            recommendation.recommendation_type
            == AIRecommendationType.COURSE
            and recommendation.course_id
        ):

            lessons = (
                db.query(Lesson)
                .join(
                    CourseModule,
                    CourseModule.id
                    == Lesson.module_id,
                )
                .filter(
                    CourseModule.course_id
                    == recommendation.course_id,
                )
                .all()
            )

            for lesson in lessons:

                total_seconds += (
                    lesson.duration_seconds or 0
                )

        elif (
            recommendation.recommendation_type
            == AIRecommendationType.TOPIC
            and recommendation.topic_id
        ):

            lessons = (
                db.query(Lesson)
                .join(
                    CourseModule,
                    CourseModule.id
                    == Lesson.module_id,
                )
                .join(
                    ModuleTopic,
                    ModuleTopic.module_id
                    == CourseModule.id,
                )
                .filter(
                    ModuleTopic.topic_id
                    == recommendation.topic_id,
                )
                .all()
            )

            for lesson in lessons:

                total_seconds += (
                    lesson.duration_seconds or 0
                )

        elif (
            recommendation.recommendation_type
            == AIRecommendationType.LESSON
            and recommendation.lesson_id
        ):

            lesson = (
                db.query(Lesson)
                .filter(
                    Lesson.id
                    == recommendation.lesson_id,
                )
                .first()
            )

            if lesson:

                total_seconds = (
                    lesson.duration_seconds or 0
                )

        return total_seconds
    
    @staticmethod
    def _format_learning_time(
        total_seconds: int,
    ):
        total_seconds = max(0, total_seconds or 0)
        total_hours = total_seconds // 3600
        remaining_minutes = (total_seconds % 3600) // 60
        remaining_seconds = total_seconds % 60

        parts = []

        if total_hours > 0:
            parts.append(f"{total_hours} Hrs")

        if remaining_minutes > 0:
            parts.append(f"{remaining_minutes} Min")

        if remaining_seconds > 0 or not parts:
            parts.append(f"{remaining_seconds} Sec")

        return " ".join(parts)
    def complete_ai_recommended_step(
    self,
    recommendation_id: str,
    current_user: User,
    db: Session,
):
        try:

            student_profile = get_student_profile_by_user_id(
                db,
                current_user.id,
            )

            if not student_profile:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Student profile not found.",
                )

            recommendation = (
                get_ai_recommendation_by_id(
                    db,
                    recommendation_id,
                    student_profile.id,
                )
            )

            if not recommendation:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Recommendation not found.",
                )

            recommendation.status = (
                AIRecommendationStatus.COMPLETED
            )

            db.commit()

            return {
                "message": "Recommendation completed successfully."
            }

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    
    @staticmethod
    def _build_completed_course_history(course_history_records):
        history = []

        for progress, course in course_history_records:
            completed_at = (
                progress.completed_at
                or progress.updated_at
                or progress.created_at
            )

            if not completed_at:
                continue

            duration = (
                f"{progress.completed_lessons}/"
                f"{progress.total_lessons} lessons"
            )

            history.append(
                LearningHistoryItem(
                    date=completed_at.date().isoformat(),
                    activity=course.title,
                    status="COMPLETED",
                    difficulty=course.difficulty_level.value,
                    duration=duration,
                )
            )

        return history


    def get_my_learning_history(self,current_user: User,db: Session,):
        try:
            student_profile = get_student_profile_by_user_id(db,current_user.id)
            
            if not student_profile:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Student profile not found.")

            course_history_records = get_student_completed_course_history(
                db,
                student_profile.id,
            )

            history = self._build_completed_course_history(
                course_history_records
            )

            return StudentLearningHistoryResponse(
                history=history
            )

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise

    def download_my_learning_history(self,current_user: User,db: Session):
        try:

            student_profile = get_student_profile_by_user_id(db,current_user.id)

            if not student_profile:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Student profile not found.")

            course_history_records = get_student_completed_course_history(
                db,
                student_profile.id,
            )

            history = self._build_completed_course_history(
                course_history_records
            )

            output = StringIO()

            writer = csv.writer(output)

            # CSV headers
            writer.writerow([
                "Date",
                "Course",
                "Duration",
                "Status",
                "Difficulty",
            ])

            for item in history:
                writer.writerow([
                    item.date,
                    item.activity,
                    item.duration,
                    item.status,
                    item.difficulty,
                ])

            output.seek(0)

            return iter([
                output.getvalue()
            ])

        except HTTPException:
            raise

        except Exception:
            db.rollback()
            raise
