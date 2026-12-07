from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.models.payment_model import PaymentMethod, PaymentProvider, PaymentStatus


class PaymentHistoryItem(BaseModel):
    payment_id: str
    transaction_id: str
    course_name: str
    instructor: str | None
    expiry_date: datetime | None
    payment_date: datetime | None
    amount: float
    currency: str
    payment_method: PaymentMethod | None
    provider: PaymentProvider
    status: PaymentStatus

    model_config = ConfigDict(from_attributes=True)


class PaymentHistoryResponse(BaseModel):
    total_spent: Decimal
    active_courses_count: int
    certifications_earned_count: int
    items: list[PaymentHistoryItem]

    page: int
    page_size: int
    total: int
    total_pages: int