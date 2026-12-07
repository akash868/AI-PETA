
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import BaseModel
from app.core.database import Base


if TYPE_CHECKING:
    from app.models.payment_model import Payment
    from app.models.course_model import Course
    from app.models.order_model import Order
    from app.models.student_profile_model import StudentProfile


class EntitlementStatus(StrEnum):
    ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"


class Entitlement(Base, BaseModel):
    __tablename__ = "entitlements"

    student_id: Mapped[str] = mapped_column(
        ForeignKey("student_profiles.id"),
        nullable=False,
    )

    course_id: Mapped[str] = mapped_column(
        ForeignKey("courses.id"),
        nullable=False,
    )

    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.id"),
        nullable=False,
    )

    payment_id: Mapped[str] = mapped_column(
        ForeignKey("payments.id"),
        nullable=False,
        unique=True,
    )

    access_start_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    access_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    status: Mapped[EntitlementStatus] = mapped_column(
        Enum(EntitlementStatus),
        nullable=False,
    )

    payment: Mapped["Payment"] = relationship(
        "Payment",
        back_populates="entitlement",
    )

    student_profile: Mapped["StudentProfile"] = relationship(
        "StudentProfile",
        back_populates="entitlements",
    )

    order: Mapped["Order"] = relationship(
        "Order",
        back_populates="entitlements",
    )

    course: Mapped["Course"] = relationship(
        "Course",   
        back_populates="entitlements",
    )       