from datetime import datetime
from enum import StrEnum
from typing import Optional

from pydantic import BaseModel, ConfigDict

from app.core.enums import AIGenerationSource, LearningPathItemStatus
from app.models.lesson_model import LessonType


class LearningPathCategory(StrEnum):
    # Topics scored below the focus threshold in assessments.
    FOCUS = "FOCUS"
    # Topics with some lessons done and no weak assessment score.
    CONTINUE = "CONTINUE"
    # Topics scored between the focus and mastery thresholds.
    REINFORCE = "REINFORCE"
    # Untouched topics from accessible courses.
    UP_NEXT = "UP_NEXT"
    # Topics scored at mastery or with every lesson completed.
    MASTERED = "MASTERED"
    # Courses matching the student's interests that they cannot access yet.
    EXPLORE = "EXPLORE"


class ModuleLessonSummarySchema(BaseModel):
    lesson_id: str
    lesson_title: str
    display_order: int
    is_completed: bool = False

    model_config = ConfigDict(from_attributes=True)


class TopicModuleSchema(BaseModel):

    module_id: str
    module_name: str
    display_order: int
    lessons: list[ModuleLessonSummarySchema] = []

    model_config = ConfigDict(from_attributes=True)


class LearningPathTopicSchema(BaseModel):

    id: str
    name: str
    status: LearningPathItemStatus
    order: int
    modules: list[TopicModuleSchema] = []
    performance_percentage: float | None = None
    assessment_count: int = 0
    recommended_reason: str | None = None
    category: LearningPathCategory = LearningPathCategory.UP_NEXT
    course_id: str | None = None
    course_title: str | None = None
    completed_lessons: int = 0
    total_lessons: int = 0
    matches_interest: bool = False

    model_config = ConfigDict(from_attributes=True)


class LearningPathSummarySchema(BaseModel):
    enrolled_course_count: int = 0
    assessed_topic_count: int = 0
    average_score: float | None = None
    interests: list[str] = []


class LearningPathResponse(BaseModel):
    goal: str
    source: AIGenerationSource
    topics: list[LearningPathTopicSchema]
    summary: LearningPathSummarySchema = LearningPathSummarySchema()


class TopicModulesResponse(BaseModel):
    topic_id: str
    topic_name: str
    modules: list[TopicModuleSchema] = []

    model_config = ConfigDict(from_attributes=True)


class LessonContentSchema(BaseModel):

    id: str
    lesson_id: str
    content_url: Optional[str] = None
    text_content: Optional[str] = None
    original_file_name: Optional[str] = None
    file_size: Optional[int] = None
    mime_type: Optional[str] = None
    page_count: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class LessonSchema(BaseModel):

    id: str
    module_id: str
    lesson_title: str
    lesson_description: Optional[str] = None
    lesson_type: LessonType
    duration_seconds: Optional[int] = None
    display_order: int
    is_preview: bool
    is_completed: bool = False

    model_config = ConfigDict(from_attributes=True)


class ModuleLessonsResponse(BaseModel):

    module_id: str
    module_name: str
    lessons: list[LessonSchema]


class MarkLessonCompleteRequest(BaseModel):
    watch_percentage: Optional[int] = None
    time_spent_seconds: Optional[int] = None


class MarkLessonCompleteResponse(BaseModel):
    lesson_id: str
    module_id: str
    is_completed: bool
    completed_at: Optional[datetime] = None
    watch_percentage: int
    time_spent_seconds: int

    model_config = ConfigDict(from_attributes=True)


class StudentLearningProgressResponse(BaseModel):
    overall_progress: int
    skill_gap: int
    total_learning_time: str
    learning_streak: int
    # The service already computes these; without them on the response model
    # Pydantic strips them and the lesson progress bar on My Learning renders
    # 0 / 0 and stays hidden.
    completed_lessons: int
    total_lessons: int
