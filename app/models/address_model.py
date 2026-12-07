from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    String,
    Boolean,
    Enum,
    ForeignKey,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.base_model import BaseModel


if TYPE_CHECKING:
    from app.models.user_model import User
    from app.models.country_model import Country


class AddressType(StrEnum):
    BILLING = "BILLING"
    SHIPPING = "SHIPPING"    


class Address(Base, BaseModel):
    __tablename__ = "addresses"

    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    address_type: Mapped[AddressType] = mapped_column(
        Enum(AddressType),
        nullable=False,
    )

    address_line_1: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    address_line_2: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    city: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    state: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    postal_code: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    country_id: Mapped[str] = mapped_column(
    String(36),
    ForeignKey("countries.id"),
    nullable=False,
    )

    is_default: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    user: Mapped["User"] = relationship(
        "User",
        back_populates="addresses",
    )

    country: Mapped["Country"] = relationship(
    "Country",
    back_populates="addresses",
    active_history=True,
   )