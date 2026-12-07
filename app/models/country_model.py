from sqlalchemy import Numeric, String, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.base_model import BaseModel


class Country(Base, BaseModel):
    __tablename__ = "countries"

    name: Mapped[str] = mapped_column(
        String(100), nullable=False, unique=True, index=True
    )

    iso_code: Mapped[str] = mapped_column(
        String(2), nullable=False, unique=True, index=True
    )

    phone_code: Mapped[str] = mapped_column(
        String(20), nullable=False  # Increased from 10
    )

    currency_code: Mapped[str] = mapped_column(
    String(3),
    nullable=False,
    )

    tax_rate: Mapped[float] = mapped_column(
        Numeric(5, 2),
        nullable=False,
    )

    default_language: Mapped[str] = mapped_column(
        String(10), nullable=False, default="en"
    )

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    users = relationship("User", back_populates="country")

    addresses = relationship("Address", back_populates="country", cascade="all, delete-orphan")
