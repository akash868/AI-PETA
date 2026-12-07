from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.core.enums import (
    AIGenerationSource,
    AIRecommendationStatus,
    AIRecommendationType,
)

if TYPE_CHECKING:
    from app.models.student_profile_model import StudentProfile
    from app.models.course_model import Course
    from app.models.lesson_model import Lesson
    from app.models.topic_model import Topic
    from app.models.ai_recommendation_update_model import AIRecommendationUpdate
    from app.models.ai_notification_model import AINotification


class AIRecommendation(Base, BaseModel):
    __tablename__ = "ai_recommendations"

    __table_args__ = (
        Index(
            "ix_ai_recommendation_student",
            "student_profile_id",
        ),
        Index(
            "ix_ai_recommendation_course",
            "course_id",
        ),
        Index(
            "ix_ai_recommendation_lesson",
            "lesson_id",
        ),
        Index(
            "ix_ai_recommendation_topic",
            "topic_id",
        ),
        Index(
            "ix_ai_recommendation_status",
            "status",
        ),
        Index(
            "ix_ai_recommendation_generated_at",
            "generated_at",
        ),
    )

    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
    )

    recommendation_type: Mapped[AIRecommendationType] = mapped_column(
        Enum(AIRecommendationType),
        nullable=False,
    )

    course_id: Mapped[str | None] = mapped_column(
        ForeignKey("courses.id"),
        nullable=True,
    )

    lesson_id: Mapped[str | None] = mapped_column(
        ForeignKey("lessons.id"),
        nullable=True,
    )

    topic_id: Mapped[str | None] = mapped_column(
        ForeignKey("topics.id"),
        nullable=True,
    )

    batch_id: Mapped[str] = mapped_column(
    String(36),
    nullable=True,
    index=True,
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    priority: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    status: Mapped[AIRecommendationStatus] = mapped_column(
        Enum(AIRecommendationStatus),
        nullable=False,
        default=AIRecommendationStatus.PENDING,
    )

    generation_source: Mapped[AIGenerationSource] = mapped_column(
        Enum(AIGenerationSource),
        nullable=False,
        default=AIGenerationSource.STATIC,
    )

    generated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    student_profile: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
        back_populates="ai_recommendations",
    )

    course: Mapped["Course | None"] = relationship(
        "Course",
        back_populates="ai_recommendations",
    )

    lesson: Mapped["Lesson | None"] = relationship(
        "Lesson",
        back_populates="ai_recommendations",
    )

    topic: Mapped["Topic | None"] = relationship(
        "Topic",
        back_populates="ai_recommendations",
    )

    updates: Mapped[list["AIRecommendationUpdate"]] = relationship(
    "AIRecommendationUpdate",
    back_populates="recommendation",
    cascade="all, delete-orphan",
    )

    notifications: Mapped[list["AINotification"]] = relationship(
    "AINotification",
    back_populates="recommendation",
    )