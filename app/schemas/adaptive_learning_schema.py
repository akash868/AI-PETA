from pydantic import BaseModel

from app.core.enums import AdaptiveDifficulty,AIRecommendationStatus
from app.models.student_adaptive_profile_model import LearningPace

class StudentAdaptiveProfileResponse(BaseModel):
    current_difficulty: AdaptiveDifficulty | None = None
    current_proficiency_level:AdaptiveDifficulty | None = None
    recommended_difficulty: AdaptiveDifficulty | None = None
    recent_quiz_score: float | None = None
    recommendation_message: str | None = None

    model_config = {
        "from_attributes": True
    }
class StudentPerformanceSummaryResponse(BaseModel):
    current_difficulty: AdaptiveDifficulty | None = None
    current_proficiency_level:AdaptiveDifficulty | None = None
    recommended_difficulty: AdaptiveDifficulty | None = None
    learning_pace:LearningPace | None = None
    lesson_completion: float | None = None
    quiz_score: float | None = None
    recommendation_message: str | None = None

    model_config = {
        "from_attributes": True
    }

class StudentRecommendedHistoryResponse(BaseModel):
    date: str | None = None
    reason: str | None = None
    status: AIRecommendationStatus | None = None
    difficulty: AdaptiveDifficulty | None = None
    recommendation_type: str | None = None
    title: str | None = None

    model_config = {
        "from_attributes": True
    }

class StudentRecommendedHistoryListResponse(BaseModel):
    history: list[StudentRecommendedHistoryResponse] | None = None
    current_level: AdaptiveDifficulty | None = None

    model_config = {
        "from_attributes": True
    }

class StudentRecommendedLessonResponse(BaseModel):
    lesson_id: str | None = None
    title: str | None = None
    difficulty: AdaptiveDifficulty | None = None
    recommendation_type: str | None = None
    status: AIRecommendationStatus | None = None
    duration:int | None =None

    model_config = {
        "from_attributes": True
    }

class StudentRecommendedLessonListResponse(BaseModel):
    lessons: list[StudentRecommendedLessonResponse] | None = None
    previous_level: AdaptiveDifficulty | None = None
    current_level: AdaptiveDifficulty | None = None
    recommended_difficulty: AdaptiveDifficulty | None = None
    
    model_config = {
        "from_attributes": True
    }