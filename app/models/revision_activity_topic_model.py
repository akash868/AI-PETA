from typing import TYPE_CHECKING

from sqlalchemy import (
    ForeignKey,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.learning_activity_model import LearningActivity
    from app.models.topic_model import Topic


class RevisionActivityTopic(Base, BaseModel):
    __tablename__ = "revision_activity_topics"

    __table_args__ = (
        UniqueConstraint(
            "learning_activity_id",
            "topic_id",
            name="uq_revision_activity_topic",
        ),
        Index(
            "ix_revision_activity_topic_activity",
            "learning_activity_id",
        ),
        Index(
            "ix_revision_activity_topic_topic",
            "topic_id",
        ),
    )

    learning_activity_id: Mapped[str] = mapped_column(
        ForeignKey(
            "learning_activities.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    topic_id: Mapped[str] = mapped_column(
        ForeignKey(
            "topics.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    learning_activity: Mapped["LearningActivity"] = relationship(
        "LearningActivity",
        back_populates="revision_topics",
    )

    topic: Mapped["Topic"] = relationship(
        "Topic",
        back_populates="revision_activity_topics",
    )