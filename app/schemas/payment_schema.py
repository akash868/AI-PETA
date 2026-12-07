from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.models.payment_model import (
    PaymentMethod,
    PaymentProvider,
    PaymentStatus,
)


class CreatePaymentRequest(BaseModel):
    order_id: str
    provider: PaymentProvider
    payment_method: PaymentMethod


class PaymentResponse(BaseModel):
    payment_id: str
    transaction_id: str
    order_id: str

    course_name: str

    provider: PaymentProvider
    provider_order_id: str | None = None
    provider_payment_id: str | None = None

    amount: Decimal
    currency: str
    payment_method: PaymentMethod | None = None

    status: PaymentStatus
    paid_at: datetime | None = None
    failure_reason: str | None = None

    # Set once the payment has succeeded and its invoice is issued.
    invoice_id: str | None = None
    invoice_number: str | None = None

    model_config = ConfigDict(from_attributes=True)


class PaymentInitiationResponse(BaseModel):
    payment_id: str
    transaction_id: str
    order_id: str

    provider: PaymentProvider
    payment_method: PaymentMethod

    amount: Decimal
    currency: str

    status: PaymentStatus

    client_secret: str | None = None
    provider_order_id: str | None = None
    approval_url: str | None = None