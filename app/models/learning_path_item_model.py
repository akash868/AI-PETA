from typing import TYPE_CHECKING

from sqlalchemy import (
    Enum,
    ForeignKey,
    Index,
    Integer,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.core.enums import LearningPathItemStatus

if TYPE_CHECKING:
    from app.models.learning_path_model import LearningPath
    from app.models.topic_model import Topic


class LearningPathItem(Base, BaseModel):
    __tablename__ = "learning_path_items"

    __table_args__ = (
        Index(
            "ix_learning_path_item_learning_path",
            "learning_path_id",
        ),
        Index(
            "ix_learning_path_item_topic",
            "topic_id",
        ),
    )

    learning_path_id: Mapped[str] = mapped_column(
        ForeignKey("learning_paths.id", ondelete="CASCADE"),
        nullable=False,
    )

    topic_id: Mapped[str] = mapped_column(
        ForeignKey("topics.id"),
        nullable=False,
    )

    display_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    status: Mapped[LearningPathItemStatus] = mapped_column(
        Enum(LearningPathItemStatus),
        nullable=False,
        default=LearningPathItemStatus.PENDING,
    )

    recommended_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    learning_path: Mapped["LearningPath"] = relationship(
        "LearningPath",
        back_populates="items",
    )

    topic: Mapped["Topic"] = relationship(
        "Topic",
        back_populates="learning_path_items",
    )