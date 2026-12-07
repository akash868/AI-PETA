from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.core.enums import (
    LearningActivityStatus,
    LearningActivityType,
)

if TYPE_CHECKING:
    from app.models.student_profile_model import StudentProfile
    from app.models.coursemodule_model import CourseModule
    from app.models.topic_model import Topic
    from app.models.revision_activity_topic_model import RevisionActivityTopic


class LearningActivity(Base, BaseModel):
    __tablename__ = "learning_activities"

    __table_args__ = (
        Index(
            "ix_learning_activity_student",
            "student_profile_id",
        ),
        Index(
            "ix_learning_activity_type",
            "activity_type",
        ),
        Index(
            "ix_learning_activity_status",
            "status",
        ),
        Index(
            "ix_learning_activity_module",
            "module_id",
        ),
        Index(
            "ix_learning_activity_topic",
            "topic_id",
        ),
        Index(
            "ix_learning_activity_started_at",
            "started_at",
        ),
    )

    student_profile_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
    )

    activity_type: Mapped[LearningActivityType] = mapped_column(
        Enum(LearningActivityType),
        nullable=False,
    )

    status: Mapped[LearningActivityStatus] = mapped_column(
        Enum(LearningActivityStatus),
        nullable=False,
        default=LearningActivityStatus.IN_PROGRESS,
    )

    # Used when activity_type = MODULE
    module_id: Mapped[str | None] = mapped_column(
        ForeignKey("course_modules.id"),
        nullable=True,
    )

    # Used when activity_type = TOPIC
    topic_id: Mapped[str | None] = mapped_column(
        ForeignKey("topics.id"),
        nullable=True,
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    time_spent_seconds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    # -------------------------
    # Relationships
    # -------------------------

    student_profile: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
        back_populates="learning_activities",
    )

    module: Mapped["CourseModule | None"] = relationship(
        "CourseModule",
        back_populates="learning_activities",
    )

    topic: Mapped["Topic | None"] = relationship(
        "Topic",
        back_populates="learning_activities",
    )

    # One revision activity can contain multiple topics
    revision_topics: Mapped[list["RevisionActivityTopic"]] = relationship(
        "RevisionActivityTopic",
        back_populates="learning_activity",
        cascade="all, delete-orphan",
    )