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
    from app.models.lesson_model import Lesson
    from app.models.topic_model import Topic


class LessonTopic(Base, BaseModel):
    __tablename__ = "lesson_topics"

    __table_args__ = (
        UniqueConstraint(
            "lesson_id",
            "topic_id",
            name="uq_lesson_topic",
        ),
        Index(
            "ix_lesson_topic_lesson",
            "lesson_id",
        ),
        Index(
            "ix_lesson_topic_topic",
            "topic_id",
        ),
    )

    lesson_id: Mapped[str] = mapped_column(
        ForeignKey("lessons.id", ondelete="CASCADE"),
        nullable=False,
    )

    topic_id: Mapped[str] = mapped_column(
        ForeignKey("topics.id", ondelete="CASCADE"),
        nullable=False,
    )

    lesson: Mapped["Lesson"] = relationship(
        "Lesson",
        back_populates="lesson_topics",
    )

    topic: Mapped["Topic"] = relationship(
        "Topic",
        back_populates="lesson_topics",
    )