from typing import TYPE_CHECKING

from sqlalchemy import (
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base

if TYPE_CHECKING:
    from app.models.topic_model import Topic
    from app.models.coursemodule_model import CourseModule


class ModuleTopic(Base, BaseModel):
    __tablename__ = "module_topics"

    __table_args__ = (
        UniqueConstraint(
            "module_id",
            "topic_id",
            name="uq_module_topic",
        ),
        Index(
            "ix_module_topic_module",
            "module_id",
        ),
        Index(
            "ix_module_topic_topic",
            "topic_id",
        ),
    )

    module_id: Mapped[str] = mapped_column(
        ForeignKey("course_modules.id", ondelete="CASCADE"),
        nullable=False,
    )

    topic_id: Mapped[str] = mapped_column(
        ForeignKey("topics.id", ondelete="CASCADE"),
        nullable=False,
    )

    display_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    module: Mapped["CourseModule"] = relationship(
        "CourseModule",
        back_populates="module_topics",
    )

    topic: Mapped["Topic"] = relationship(
        "Topic",
        back_populates="module_topics",
    )