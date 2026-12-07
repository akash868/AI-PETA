from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.live_class_poll_model import LiveClassPoll
    from app.models.live_class_poll_response_model import LiveClassPollResponse


class LiveClassPollOption(Base, BaseModel):
    __tablename__ = "live_class_poll_options"

    __table_args__ = (
        Index(
            "ix_live_class_poll_option_poll_id",
            "poll_id",
        ),

        Index(
            "ix_live_class_poll_option_display_order",
            "poll_id",
            "display_order",
        ),
    )

    # --------------------------------
    # Poll
    # --------------------------------
    poll_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey(
            "live_class_polls.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    # --------------------------------
    # Option Text
    # --------------------------------
    option_text: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    # --------------------------------
    # Display Order
    # --------------------------------
    display_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )

    # --------------------------------
    # Active State
    # --------------------------------
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    # --------------------------------
    # Relationships
    # --------------------------------
    poll: Mapped["LiveClassPoll"] = relationship(
        "LiveClassPoll",
        back_populates="options",
    )

    responses: Mapped[list["LiveClassPollResponse"]] = relationship(
        "LiveClassPollResponse",
        back_populates="option",
        cascade="all, delete-orphan",
    )