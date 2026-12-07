
from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base_model import BaseModel
from app.core.database import Base


class InvoiceSequence(Base, BaseModel):
    __tablename__ = "invoice_sequences"

    sequence_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True,
    )

    prefix: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    current_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )