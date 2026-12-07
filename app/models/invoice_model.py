
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    JSON,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.payment_model import Payment
    from app.models.order_model import Order
    from app.models.course_model import Course
    from app.models.student_profile_model import StudentProfile


class InvoiceStatus(StrEnum):
    GENERATED = "GENERATED"
    CANCELLED = "CANCELLED"


class Invoice(Base, BaseModel):
    __tablename__ = "invoices"

    __table_args__ = (
        UniqueConstraint(
            "invoice_number",
            name="uq_invoice_number",
        ),
        UniqueConstraint(
            "payment_id",
            name="uq_invoice_payment",
        ),
    )

    invoice_number: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.id"),
        nullable=False,
    )

    payment_id: Mapped[str] = mapped_column(
        ForeignKey("payments.id"),
        nullable=False,
    )

    student_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
    )

    course_id: Mapped[str] = mapped_column(
        ForeignKey("courses.id"),
        nullable=False,
    )

    amount: Mapped[float] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="INR",
    )

    tax: Mapped[float | None] = mapped_column(
        Numeric(10, 2),
        nullable=True,
    )

    discount: Mapped[float | None] = mapped_column(
        Numeric(10, 2),
        nullable=True,
    )

    billing_details: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    status: Mapped[InvoiceStatus] = mapped_column(
        Enum(InvoiceStatus),
        nullable=False,
        default=InvoiceStatus.GENERATED,
    )

    issued_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    document_url: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    payment: Mapped["Payment"] = relationship(
        "Payment",
        back_populates="invoice",
    )

    order: Mapped["Order"] = relationship(
        "Order",
        back_populates="invoices",
    )

    student_profile: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
        back_populates="invoices",
    )

    course: Mapped["Course"] = relationship(
        "Course",
        back_populates="invoices",
    )
