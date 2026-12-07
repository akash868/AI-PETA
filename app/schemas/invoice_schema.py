from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel


class InvoiceBillingAddressResponse(BaseModel):
    address_line_1: str | None = None
    address_line_2: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str | None = None


class InvoiceBillingDetailsResponse(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    address: InvoiceBillingAddressResponse | None = None


class InvoiceCourseResponse(BaseModel):
    course_id: str
    course_name: str
    course_price: Decimal
    taxes_charges: Decimal
    amount_paid: Decimal
    instructor: str


class InvoicePaymentResponse(BaseModel):
    transaction_id: str
    payment_status: str
    payment_method: str | None = None
    payment_date: datetime


class InvoiceResponse(BaseModel):
    invoice_id: str
    invoice_number: str
    issued_at: datetime

    currency: str

    billing_details: InvoiceBillingDetailsResponse | None = None

    course: InvoiceCourseResponse

    payment: InvoicePaymentResponse

    status: str
    document_url: str | None = None