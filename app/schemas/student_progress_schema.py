
from pydantic import BaseModel,ConfigDict
from typing import List

from app.models.lesson_model import LessonType


class CourseProgressItem(BaseModel):
    course_id: str
    course_name: str
    progress_percentage: int


class RecommendedNextStep(BaseModel):
    title: str
    course_id: str | None = None
    topic_id: str | None = None
    lesson_id:str | None = None


class StudentLearningProgressResponse(BaseModel):
    overall_progress: int
    learning_streak: int
    total_learning_time: str
    assessment_accuracy: int
    skill_improvement: int

    course_progress: list[CourseProgressItem]

    recommended_next_step: RecommendedNextStep | None = None

    last_updated_at: str | None = None


class WeeklyActivityItem(BaseModel):
    date: str
    learning_time_minutes: int
    lessons_completed: int

class StudentActivityResponse(BaseModel):
    lessons_completed: int
    total_learning_time: str
    practice_quizzes_completed: int
    average_quiz_score: int
    weekly_activity: list[WeeklyActivityItem]

class SkillGrowthItem(BaseModel):
    skill_name: str
    current_level: int
    last_month_level: int
    improvement_percentage: int

class StudentSkillGrowthResponse(BaseModel):
    overall_improvement: int
    skills: list[SkillGrowthItem]

class AIRecommendedStep(BaseModel):
    recommendation_id: str
    title: str
    course_id: str | None = None
    topic_id: str | None = None
    lesson_id: str | None = None
    estimated_learning_time: str
    completed: bool


class AIRecommendedStepsResponse(BaseModel):
    recommendations: list[AIRecommendedStep]
    completed_count: int
    total_count: int
    total_estimated_learning_time: str

class LearningHistoryItem(BaseModel):
    date: str
    activity: str
    status: str
    difficulty: str
    duration: str

class StudentLearningHistoryResponse(BaseModel):
    history: list[LearningHistoryItem]

class CourseProgressDetail(BaseModel):
    course_id: str
    course_name: str
    progress_percentage: int
    status: str


class StudentCourseProgressResponse(BaseModel):
    courses: list[CourseProgressDetail]
    overall_completion: int

# new

class ContinueLearningResponse(BaseModel):
    course_id: str
    module_id: str
    lesson_id: str


class CurriculumLessonResponse(BaseModel):
    lesson_id: str
    lesson_title: str
    lesson_type: str
    duration_seconds: int | None = None
    display_order: int
    is_completed: bool


class CurriculumModuleResponse(BaseModel):
    module_id: str
    module_name: str
    display_order: int
    lessons: list[CurriculumLessonResponse]


class CurriculumTopicResponse(BaseModel):
    topic_id: str
    topic_name: str
    display_order: int
    modules: list[CurriculumModuleResponse]


class StudentCurriculumResponse(BaseModel):
    course_id: str
    course_name: str
    modules: list[CurriculumModuleResponse]




class RecommendedLessonResponse(BaseModel):
    lesson_id: str
    lesson_title: str
    lesson_description: str | None
    lesson_type: LessonType
    duration_seconds: int | None
    display_order: int
    is_preview: bool

    model_config = ConfigDict(from_attributes=True)


class RecommendedModuleResponse(BaseModel):
    module_id: str
    module_name: str
    description: str | None
    display_order: int
    lessons: List[RecommendedLessonResponse]

    model_config = ConfigDict(from_attributes=True)


class RecommendedCourseResponse(BaseModel):
    course_id: str
    course_name: str
    description: str | None
    thumbnail_url: str | None
    difficulty_level: str
    modules: List[RecommendedModuleResponse]

    model_config = ConfigDict(from_attributes=True)

class RecommendedTopicLessonResponse(BaseModel):
    lesson_id: str
    lesson_title: str
    lesson_description: str | None
    lesson_type: LessonType
    duration_seconds: int | None
    display_order: int
    is_preview: bool

    model_config = ConfigDict(from_attributes=True)


class RecommendedTopicModuleResponse(BaseModel):
    module_id: str
    module_name: str
    description: str | None
    display_order: int
    lessons: List[RecommendedTopicLessonResponse]

    model_config = ConfigDict(from_attributes=True)


class RecommendedTopicResponse(BaseModel):
    topic_id: str
    topic_name: str
    topic_description: str | None
    course_id: str
    modules: List[RecommendedTopicModuleResponse]

    model_config = ConfigDict(from_attributes=True)