from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.course_model import Course
    from app.models.learning_activity_model import LearningActivity
    from app.models.learning_path_item_model import LearningPathItem
    from app.models.skill_gap_item_model import SkillGapItem
    from app.models.ai_recommendation_model import AIRecommendation
    from app.models.revision_activity_topic_model import RevisionActivityTopic
    from app.models.module_topic_mapping_model import ModuleTopic
    from app.models.lesson_topic_mapping_model import LessonTopic
    from app.models.assessment_topic_performance_model import AssessmentTopicPerformance
    from app.models.assessment_question_model import AssessmentQuestion


class Topic(Base, BaseModel):
    __tablename__ = "topics"

    __table_args__ = (
        Index(
            "ix_topic_course",
            "course_id",
        ),
        Index(
            "ix_topic_display_order",
            "display_order",
        ),
    )

    course_id: Mapped[str] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    display_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    course: Mapped["Course"] = relationship(
        "Course",
        back_populates="topics",
    )

    module_topics: Mapped[list["ModuleTopic"]] = relationship(
        "ModuleTopic",
        back_populates="topic",
        cascade="all, delete-orphan",
    )

    learning_activities: Mapped[list["LearningActivity"]] = relationship(
    "LearningActivity",
    back_populates="topic",
    )

    learning_path_items: Mapped[list["LearningPathItem"]] = relationship(
    "LearningPathItem",
    back_populates="topic",
    )

    skill_gap_items: Mapped[list["SkillGapItem"]] = relationship(
    "SkillGapItem",
    back_populates="topic",
    )

    ai_recommendations: Mapped[list["AIRecommendation"]] = relationship(
    "AIRecommendation",
    back_populates="topic",
    )

    revision_activity_topics: Mapped[
        list["RevisionActivityTopic"]
    ] = relationship(
        "RevisionActivityTopic",
        back_populates="topic",
    )

    lesson_topics: Mapped[list["LessonTopic"]] = relationship(
    "LessonTopic",
    back_populates="topic",
    cascade="all, delete-orphan",
    )

    assessment_topic_performances = relationship(
        "AssessmentTopicPerformance",
        back_populates="topic"
    )

    assessment_questions: Mapped[list["AssessmentQuestion"]] = relationship(
    "AssessmentQuestion",
    back_populates="topic",
    )