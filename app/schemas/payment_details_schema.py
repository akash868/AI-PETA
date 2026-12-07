from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel


class BillingAddressResponse(BaseModel):
    address_line_1: str | None = None
    address_line_2: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str | None = None


class BillingDetailsResponse(BaseModel):
    student_name: str | None = None
    email: str | None = None
    phone: str | None = None
    billing_address: BillingAddressResponse | None = None


class CoursePaymentDetailsResponse(BaseModel):
    course_name: str
    instructor: str | None = None
    course_price: Decimal
    taxes_charges: Decimal
    total_amount_paid: Decimal


class PaymentDetailsResponse(BaseModel):
    payment_id: str

    transaction_id: str
    payment_date: datetime | None
    payment_status: str
    payment_method: str | None = None

    course: CoursePaymentDetailsResponse

    billing_details: BillingDetailsResponse | None = None

    invoice_id: str | None = None
    invoice_number: str | None = None
    invoice_download_url: str | None = None