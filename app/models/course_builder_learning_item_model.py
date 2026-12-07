from sqlalchemy import (
    Column,
    String,
    Text,
    ForeignKey,
    Integer,
    Enum,
)

from sqlalchemy.orm import relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.core.enums import LearningItemType


class CourseBuilderLearningItem(Base, BaseModel):
    __tablename__ = "course_builder_learning_items"

    # ==========================================================
    # Relationships
    # ==========================================================

    course_builder_id = Column(
        String(36),
        ForeignKey("course_builders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # ==========================================================
    # Learning Item
    # ==========================================================

    item_type = Column(
        Enum(LearningItemType),
        nullable=False,
    )

    content = Column(
        Text,
        nullable=False,
    )

    display_order = Column(
        Integer,
        default=1,
    )

    # ==========================================================
    # Relationship
    # ==========================================================

    course_builder = relationship(
        "CourseBuilder",
        back_populates="learning_items",
    )