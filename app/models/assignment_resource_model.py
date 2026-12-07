from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.assignment_model import Assignment


class AssignmentResourceType(StrEnum):
    PDF = "PDF"
    IMAGE = "IMAGE"
    DOCUMENT = "DOCUMENT"
    LINK = "LINK"


class AssignmentResource(Base, BaseModel):
    __tablename__ = "assignment_resources"

    assignment_id: Mapped[str] = mapped_column(
        ForeignKey("assignments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    resource_type: Mapped[AssignmentResourceType] = mapped_column(
        Enum(AssignmentResourceType),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    file_key: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    resource_url: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    mime_type: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    file_size: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    assignment: Mapped["Assignment"] = relationship(
        "Assignment",
        back_populates="resources",
    )