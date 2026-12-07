from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import (
    AIRecommendationStatus,
    AINotificationType,
)

from app.models.course_model import Course

from app.models.ai_recommendation_model import (
    AIRecommendation,
)

from app.models.ai_recommendation_update_model import (
    AIRecommendationUpdate,
)

from app.models.ai_notification_model import (
    AINotification,
)

from app.models.topic_model import Topic

from app.models.module_topic_mapping_model import (
    ModuleTopic,
)

from app.models.lesson_model import (
    Lesson,
)

from app.models.lesson_progress_model import (
    LessonProgress,
)


class AIRecommendationService:

    @staticmethod
    async def get_recommendations(
        db: Session,
        student_profile_id: str,
    ):

        result = db.execute(
            select(AIRecommendation)
            .where(
                AIRecommendation.student_profile_id
                == student_profile_id,
            )
            .order_by(
                AIRecommendation.priority.asc(),
                AIRecommendation.generated_at.desc(),
            )
        )

        recommendations = result.scalars().all()


        for recommendation in recommendations:

            # Only pending recommendations should
            # generate notifications.
            if (
                recommendation.status
                != AIRecommendationStatus.PENDING
            ):
                continue


            notification_result = db.execute(
                select(AINotification.id)
                .where(
                    AINotification.student_profile_id
                    == student_profile_id,

                    AINotification.recommendation_id
                    == recommendation.id,
                )
            )

            notification_exists = (
                notification_result.scalar_one_or_none()
                is not None
            )

            if notification_exists:
                continue


            notification = AINotification(
                student_profile_id=str(student_profile_id),
                # UTC, matching create_notification.
                created_at=datetime.now(timezone.utc).replace(tzinfo=None),

                notification_type=(
                    AINotificationType.NEW_RECOMMENDATION
                ),

                recommendation_id=str(
                    recommendation.id
                ),

                target_route="/student/my-learning/recommendations",

                title="New AI Recommendation",
                message=(
                    f"New recommendation available: "
                    f"{recommendation.title}"
                ),

                is_read=False,
                read_at=None,
            )
            db.add(notification)
        db.commit()

        return [
            {
                "id": str(
                    recommendation.id
                ),

                "title": recommendation.title,
                "recommendation_type": (
                    recommendation
                    .recommendation_type
                    .value
                ),

                "reason": recommendation.reason,
                "priority": recommendation.priority,
                "status": (
                    recommendation.status.value
                ),
                "generation_source": (
                    recommendation
                    .generation_source
                    .value
                ),

                "generated_at": (
                    recommendation.generated_at
                ),
            }
            for recommendation in recommendations
        ]


    @staticmethod
    async def get_recommendation_updates(
        db: Session,
        student_profile_id: str,
    ):

        result = db.execute(
            select(AIRecommendationUpdate)
            .where(
                AIRecommendationUpdate.student_profile_id
                == student_profile_id,
            )
            .order_by(
                AIRecommendationUpdate.created_at.desc()
            )
        )

        updates = result.scalars().all()
        return {
            "updates": updates,
            "total": len(updates),
        }


    @staticmethod
    async def get_updated_learning_path(
        db: Session,
        student_profile_id: str,
    ):

        topic_result = db.execute(
            select(Topic)
            .where(
                Topic.is_active.is_(True),
            )
            .order_by(
                Topic.course_id.asc(),
                Topic.display_order.asc(),
            )
        )

        topics = topic_result.scalars().all()


        lesson_result = db.execute(
            select(
                Topic.id.label("topic_id"),
                Topic.course_id.label("course_id"),
                Lesson.id.label("lesson_id"),
                Lesson.duration_seconds,
            )
            .join(
                ModuleTopic,
                ModuleTopic.topic_id
                == Topic.id,
            )
            .join(
                Lesson,
                Lesson.module_id
                == ModuleTopic.module_id,
            )
            .where(
                Topic.is_active.is_(True),
            )
        )

        lesson_rows = lesson_result.all()

        progress_result = db.execute(
            select(LessonProgress)
            .where(
                LessonProgress.student_profile_id
                == student_profile_id,
            )
        )

        progress_records = (
            progress_result.scalars().all()
        )
        progress_by_lesson = {}
        for progress in progress_records:
            lesson_id = str(
                progress.lesson_id
            )
            existing = progress_by_lesson.get(
                lesson_id
            )
            is_completed = bool(
                progress.is_completed
            )
            watch_percentage = (
                progress.watch_percentage or 0
            )
            has_activity = (
                watch_percentage > 0
                or progress.last_accessed_at
                is not None
            )
            # First record
            if existing is None:

                progress_by_lesson[lesson_id] = {
                    "is_completed": is_completed,
                    "has_activity": has_activity,
                }

                continue

            existing["is_completed"] = (
                existing["is_completed"]
                or is_completed
            )

            existing["has_activity"] = (
                existing["has_activity"]
                or has_activity
            )

        lessons_by_topic = {}
        for row in lesson_rows:
            topic_id = str(
                row.topic_id
            )
            if topic_id not in lessons_by_topic:
                lessons_by_topic[topic_id] = []
            lessons_by_topic[topic_id].append(
                {
                    "lesson_id": str(
                        row.lesson_id
                    ),

                    "duration_seconds": (
                        row.duration_seconds
                        or 0
                    ),
                }
            )


        items = []
        for topic in topics:
            topic_id = str(
                topic.id
            )
            lessons = lessons_by_topic.get(
                topic_id,
                [],
            )

            if not lessons:
                topic_status = "PENDING"
            else:
                completed_count = 0
                has_progress = False
                for lesson in lessons:
                    progress = (
                        progress_by_lesson.get(
                            lesson["lesson_id"]
                        )
                    )

                    if progress is not None:

                        if progress["is_completed"]:
                            completed_count += 1


                        if progress["has_activity"]:
                            has_progress = True


                if (
                    completed_count
                    == len(lessons)
                ):

                    topic_status = "COMPLETED"

                elif has_progress:
                    topic_status = "IN_PROGRESS"

                else:
                    topic_status = "PENDING"



            items.append(
                {
                    "topic_id": topic_id,
                    "course_id": str(
                        topic.course_id
                    ),
                    "title": topic.name,
                    "status": topic_status,
                    "is_current": False,
                }
            )


        current_index = None

        for index, item in enumerate(items):
            if item["status"] == "IN_PROGRESS":
                current_index = index
                break


        if current_index is None:
            for index, item in enumerate(items):
                if item["status"] == "PENDING":
                    current_index = index
                    break

        continue_learning = None

        if current_index is not None:
            items[current_index][
                "is_current"
            ] = True

            current_item = items[
                current_index
            ]

            continue_learning = {
                "topic_id": current_item[
                    "topic_id"
                ],

                "course_id": current_item[
                    "course_id"
                ],

                "title": current_item[
                    "title"
                ],
            }


        remaining_seconds = 0

        for row in lesson_rows:
            lesson_id = str(
                row.lesson_id
            )

            progress = (
                progress_by_lesson.get(
                    lesson_id
                )
            )

            if (
                progress is None
                or not progress["is_completed"]
            ):

                remaining_seconds += (
                    row.duration_seconds
                    or 0
                )

        remaining_hours = (
            remaining_seconds / 3600
        )

        if remaining_hours >= 40:
            remaining_weeks = max(
                1,
                round(
                    remaining_hours / 10
                ),
            )
            estimated_remaining_time = (
                f"{remaining_weeks} Weeks"
            )

        elif remaining_hours >= 1:
            estimated_remaining_time = (
                f"{round(remaining_hours)} Hours"
            )

        else:
            remaining_minutes = round(
                remaining_seconds / 60
            )
            estimated_remaining_time = (
                f"{remaining_minutes} Minutes"
            )

        return {

            "title": "Updated Learning Path",
            "subtitle": (
                "Current Learning Journey"
            ),
            "estimated_remaining_time": (
                estimated_remaining_time
            ),
            "items": items,
            "continue_learning": (
                continue_learning
            ),
        }

    @staticmethod
    async def get_difficulty_level(
        db: Session,
        course_id: str,
    ):

        result = db.execute(
            select(
                Course.difficulty_level
            )
            .where(
                Course.id == course_id,

                Course.is_active.is_(True),
            )
        )

        difficulty = (
            result.scalar_one_or_none()
        )


        if difficulty is None:
            return {
                "previous": None,
                "new": None,
            }

        current_level = (
            difficulty.value
        )

        if current_level == "BEGINNER":

            return {
                "previous": "Beginner",
                "new": "Intermediate",
            }

        elif current_level == "INTERMEDIATE":
            return {
                "previous": "Intermediate",
                "new": "Advanced",
            }


        elif current_level == "ADVANCED":

            return {
                "previous": "Advanced",
                "new": None,
            }

        return {
            "previous": None,
            "new": None,
        }
