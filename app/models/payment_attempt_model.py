
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base
from app.models.payment_model import PaymentProvider

if TYPE_CHECKING:
    from app.models.order_model import Order
    from app.models.payment_model import Payment


class PaymentAttemptStatus(StrEnum):
    CREATED = "CREATED"
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"
    CANCELLED = "CANCELLED"


class PaymentAttempt(Base, BaseModel):
    __tablename__ = "payment_attempts"

    __table_args__ = (
        UniqueConstraint(
            "order_id",
            "attempt_number",
            name="uq_payment_attempt_order_number",
        ),
    )

    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )

    payment_id: Mapped[str | None] = mapped_column(
        ForeignKey("payments.id", ondelete="SET NULL"),
        nullable=True,
    )

    provider: Mapped[PaymentProvider] = mapped_column(
        Enum(PaymentProvider),
        nullable=False,
    )

    attempt_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    status: Mapped[PaymentAttemptStatus] = mapped_column(
        Enum(PaymentAttemptStatus),
        nullable=False,
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        unique=True,
    )

    failure_reason: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    order: Mapped["Order"] = relationship(
        "Order",
        back_populates="attempts",
    )

    payment: Mapped["Payment | None"] = relationship(
        "Payment",
        back_populates="attempts",
    )