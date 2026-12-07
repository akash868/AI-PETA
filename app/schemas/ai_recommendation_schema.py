from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from app.core.enums import (
    AIGenerationSource,
    AINotificationType,
)


class RecommendationResponse(BaseModel):
    id: str
    title: str
    recommendation_type: str
    reason: str | None
    priority: int
    status: str
    generation_source: str
    generated_at: datetime


class RecommendationUpdateResponse(BaseModel):
    id: str
    change_description: str
    reason: str | None
    generation_source: AIGenerationSource
    created_at: datetime

    model_config = ConfigDict(
        from_attributes=True
    )


class RecommendationUpdateListResponse(BaseModel):
    updates: list[
        RecommendationUpdateResponse
    ]

    total: int


class NotificationResponse(BaseModel):
    id: str
    notification_type: AINotificationType
    title: str
    message: str
    is_read: bool
    created_at: datetime
    # Exact page to open on click; null for older rows (frontend falls back by type).
    target_route: str | None = None
    # Assignment notifications only: assignment_id, due_at, from (teacher).
    metadata: dict[str, Any] | None = Field(
        default=None,
        validation_alias="notification_metadata",
    )

    model_config = ConfigDict(
        from_attributes=True
    )

    @field_serializer("created_at")
    def _created_at_as_utc(self, value: datetime) -> str:
        # Stored as naive UTC; mark it so the browser converts to local time.
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()


class NotificationListResponse(BaseModel):
    notifications: list[
        NotificationResponse
    ]

    total: int
    unread_count: int
    action_required: int
    recommendations: int


class LearningPathItemResponse(BaseModel):
    topic_id: str
    course_id: str
    title: str
    status: str
    is_current: bool


class ContinueLearningResponse(BaseModel):
    topic_id: str
    course_id: str
    title: str


class LearningPathResponse(BaseModel):
    title: str
    subtitle: str
    estimated_remaining_time: str

    items: list[
        LearningPathItemResponse
    ]

    continue_learning: (
        ContinueLearningResponse | None
    )


class DifficultyLevelResponse(BaseModel):
    previous: str | None
    new: str | None

class TeacherNotificationListResponse(BaseModel):
    notifications: list[NotificationResponse]
    total: int
    unread_count: int    
