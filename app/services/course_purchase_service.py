import logging
import uuid
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

import requests
import stripe
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.enums import PricingType
from app.models.course_model import Course, CourseStatus
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.order_model import Order, OrderStatus
from app.models.payment_model import Payment, PaymentProvider, PaymentStatus
from app.models.user_model import User

from app.schemas.course_purchase_schema import (
    CoursePurchaseSummaryResponse,
    ProceedToPaymentResponse,
    PurchaseValidationResponse,
    ReadyForPaymentResponse,
    ValidationCheckItem,
)
from app.services.address_service import get_default_billing_address
from app.services.course_access_activation_service import activate_course_access_service

stripe.api_key = settings.STRIPE_SECRET_KEY

logger = logging.getLogger(__name__)


PRICING_TIER_AMOUNTS: dict[PricingType, Decimal] = {
    PricingType.FREE: Decimal("0.00"),
    PricingType.PRICE_9_99: Decimal("9.99"),
    PricingType.PRICE_19_99: Decimal("19.99"),
    PricingType.PRICE_29_99: Decimal("29.99"),
    PricingType.PRICE_49_99: Decimal("49.99"),
}

# How long a PENDING order stays valid before it's considered expired.
ORDER_EXPIRY_MINUTES = 15

# --- FX conversion (USD -> student's billing currency) ---
FRANKFURTER_URL = "https://api.frankfurter.app/latest"
FX_CACHE_TTL_MINUTES = 60
_fx_rate_cache: dict[str, tuple[Decimal, datetime]] = {}


class CoursePurchaseError(Exception):
 
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def _get_student_profile_id(current_user: User) -> str:
 
    student_profile = getattr(current_user, "student_profile", None)
    if student_profile is None:
        raise CoursePurchaseError(
            "No student profile is associated with this account.", status_code=403
        )
    return student_profile.id


def _get_usd_to_currency_rate(target_currency: str) -> Decimal:
    
    target_currency = target_currency.upper()
    if target_currency == "USD":
        return Decimal("1")

    cached = _fx_rate_cache.get(target_currency)
    if cached is not None:
        rate, fetched_at = cached
        if datetime.utcnow() - fetched_at < timedelta(minutes=FX_CACHE_TTL_MINUTES):
            return rate

    try:
        response = requests.get(
            FRANKFURTER_URL,
            params={"from": "USD", "to": target_currency},
            timeout=5,
        )
        response.raise_for_status()
        data = response.json()
        rate = Decimal(str(data["rates"][target_currency]))
    except (requests.RequestException, KeyError, ValueError) as exc:
        raise CoursePurchaseError(
            f"Unable to fetch the current exchange rate for {target_currency}. "
            "Please try again.",
            status_code=502,
        ) from exc

    _fx_rate_cache[target_currency] = (rate, datetime.utcnow())
    return rate


def _convert_usd_to_currency(usd_amount: Decimal, target_currency: str) -> Decimal:
  
    rate = _get_usd_to_currency_rate(target_currency)
    return (usd_amount * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _calculate_tax_via_stripe(
    billing_address, usd_price: Decimal, course_id: str
) -> tuple[Decimal, Decimal, Decimal, str]:
    # No billing address: charge the USD list price with no tax.
    if billing_address is None:
        return usd_price, Decimal("0.00"), usd_price, "USD"

    country = billing_address.country
    currency = country.currency_code.upper()

    converted_price = _convert_usd_to_currency(usd_price, currency)

    try:
        calculation = stripe.tax.Calculation.create(
            currency=currency.lower(),
            line_items=[
                {
                    "amount": int((converted_price * 100).to_integral_value()),
                    "reference": course_id,
                }
            ],
            customer_details={
                "address": {
                    "line1": billing_address.address_line_1,
                    "line2": billing_address.address_line_2,
                    "city": billing_address.city,
                    "state": billing_address.state,
                    "postal_code": billing_address.postal_code,
                    "country": country.iso_code,
                },
                "address_source": "billing",
            },
        )
    except stripe.error.StripeError as exc:
        # Stripe Tax may not be active (e.g. test accounts). Don't block the
        # purchase over it; charge the converted price with no tax.
        logger.warning("Stripe tax calculation failed for course %s: %s", course_id, exc)
        return converted_price, Decimal("0.00"), converted_price, currency

    tax_amount = (Decimal(calculation.tax_amount_exclusive) / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    total_payable = (Decimal(calculation.amount_total) / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return converted_price, tax_amount, total_payable, currency


def _get_course_price(course: Course) -> Decimal:
   
    builder = course.course_builder
    if builder is None or builder.pricing_type is None:
        raise CoursePurchaseError("This course does not have pricing configured.", status_code=400)

    if builder.pricing_type == PricingType.CUSTOM:
        if builder.custom_price is None:
            raise CoursePurchaseError("This course's custom price is not set.", status_code=400)
        return Decimal(str(builder.custom_price))

    return PRICING_TIER_AMOUNTS[builder.pricing_type]


def _get_course_or_none(db: Session, course_id: str) -> Course | None:
    return db.query(Course).filter(Course.id == course_id).first()


def _already_owns_course(db: Session, student_id: str, course_id: str) -> bool:
   
    existing = (
        db.query(Entitlement)
        .filter(
            Entitlement.student_id == student_id,
            Entitlement.course_id == course_id,
            Entitlement.status == EntitlementStatus.ACTIVE,
        )
        .first()
    )
    return existing is not None


def _get_order_or_error(db: Session, student_id: str, order_id: str) -> Order:
    order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.student_id == student_id)
        .first()
    )
    if order is None:
        raise CoursePurchaseError("Order not found.", status_code=404)
    return order


def _is_order_expired(order: Order) -> bool:
    return order.expires_at is not None and order.expires_at < datetime.utcnow()


def get_purchase_summary(
    db: Session, current_user: User, course_id: str
) -> CoursePurchaseSummaryResponse:
    
    course = _get_course_or_none(db, course_id)
    if course is None:
        raise CoursePurchaseError("Course not found.", status_code=404)

    billing_address = get_default_billing_address(db, current_user.id)

    usd_price = _get_course_price(course)
    price, tax_amount, total_payable, currency = _calculate_tax_via_stripe(
        billing_address, usd_price, course_id
    )

    instructor_name = None

    if course.instructor is not None and course.instructor.user is not None:
        instructor_name = (
         getattr(course.instructor.user, "full_name", None)
        or getattr(course.instructor.user, "name", None)
    )
    duration = (
        course.course_builder.estimated_duration
        if course.course_builder is not None
        else None
    )

    subject = (
        course.course_subjects[0].subject.name
        if course.course_subjects
        else None
    )

    return CoursePurchaseSummaryResponse(
        course_id=course.id,
        course_title=course.title,
        instructor_name=instructor_name,
        difficulty_level=course.difficulty_level.value,
        duration=duration,
        subject=subject,
        course_price=price,
        tax_amount=tax_amount,
        total_payable=total_payable,
        currency=currency,
    )


def validate_purchase(
    db: Session, current_user: User, course_id: str
) -> PurchaseValidationResponse:
    
    student_id = _get_student_profile_id(current_user)

    course_checks: list[ValidationCheckItem] = []
    account_checks: list[ValidationCheckItem] = []
    purchase_checks: list[ValidationCheckItem] = []
    failure_reason: str | None = None

  
    course = _get_course_or_none(db, course_id)
    course_identified = course is not None
    course_checks.append(
        ValidationCheckItem(label="Selected course identified", passed=course_identified)
    )

    course_available = bool(
        course_identified
        and course.status == CourseStatus.PUBLISHED
        and course.is_active
    )
    course_checks.append(
        ValidationCheckItem(label="Course is currently available", passed=course_available)
    )

    if not course_identified:
        failure_reason = "Selected course could not be found."
    elif not course_available:
        failure_reason = "This course is not currently available for purchase."

    # --- Student Account Validation (FR8) ---
    student_verified = bool(current_user.is_active and not current_user.is_blocked)
    account_checks.append(
        ValidationCheckItem(label="Student account verified", passed=student_verified)
    )
    if not student_verified and failure_reason is None:
        failure_reason = "Student account could not be verified."

    billing_address = get_default_billing_address(db, current_user.id)

    # --- Purchase Validation (FR9) ---
    available_for_purchase = course_identified and course_available
    purchase_checks.append(
        ValidationCheckItem(label="Course is available for purchase", passed=available_for_purchase)
    )

    already_owned = False
    if course_identified:
        already_owned = _already_owns_course(db, student_id, course_id)
    not_already_purchased = not already_owned
    purchase_checks.append(
        ValidationCheckItem(label="Course is not already purchased", passed=not_already_purchased)
    )
    if already_owned and failure_reason is None:
        failure_reason = "You have already purchased this course."

    all_checks = course_checks + account_checks + purchase_checks
    is_valid = all(item.passed for item in all_checks)

    order = (
        db.query(Order)
        .filter(
            Order.student_id == student_id,
            Order.course_id == course_id,
            Order.status == OrderStatus.PENDING,
        )
        .first()
    )

    if order is not None and _is_order_expired(order):
        order.status = OrderStatus.EXPIRED
        db.commit()
        order = None

    now = datetime.utcnow()
    new_expiry = now + timedelta(minutes=ORDER_EXPIRY_MINUTES)

    if course_identified and course_available:
        usd_price = _get_course_price(course)
        price, tax_amount, total_payable, currency = _calculate_tax_via_stripe(
            billing_address, usd_price, course_id
        )
    else:
        price = Decimal("0.00")
        tax_amount = Decimal("0.00")
        total_payable = Decimal("0.00")
        currency = None

    if is_valid:
        if order is None:
            order = Order(
                student_id=student_id,
                course_id=course_id,
                price=price,
                tax_amount=tax_amount,
                amount=total_payable,
                currency=currency,
                status=OrderStatus.PENDING,
                expires_at=new_expiry,
            )
            db.add(order)
        else:
            order.price = price
            order.tax_amount = tax_amount
            order.amount = total_payable
            order.currency = currency
            order.expires_at = new_expiry
            order.status = OrderStatus.PENDING
        db.commit()
        db.refresh(order)
        order_id = order.id
        status_value = order.status.value
    else:
        # Validation failed — don't leave a stale PENDING order behind if one
        # already existed for this student+course.
        if order is not None:
            order.status = OrderStatus.FAILED
            db.commit()
            order_id = order.id
            status_value = order.status.value
        else:
            order_id = ""
            status_value = OrderStatus.FAILED.value

    return PurchaseValidationResponse(
        order_id=order_id,
        course_validation=course_checks,
        student_account_validation=account_checks,
        purchase_validation=purchase_checks,
        is_valid=is_valid,
        status=status_value,
        failure_reason=failure_reason,
    )



def get_ready_for_payment(
    db: Session, current_user: User, order_id: str
) -> ReadyForPaymentResponse:
    
    student_id = _get_student_profile_id(current_user)
    order = _get_order_or_error(db, student_id, order_id)

    if order.status != OrderStatus.PENDING:
        raise CoursePurchaseError("This order is not awaiting payment.", status_code=400)

    if _is_order_expired(order):
        order.status = OrderStatus.EXPIRED
        db.commit()
        raise CoursePurchaseError(
            "This purchase session has expired. Please start again.", status_code=400
        )

    return ReadyForPaymentResponse(
        order_id=order.id,
        course_id=order.course_id,
        course_title=order.course.title,
        course_price=Decimal(str(order.price)),
        tax_amount=Decimal(str(order.tax_amount)),
        total_payable=Decimal(str(order.amount)),
        currency=order.currency,
        status=order.status.value,
        expires_at=order.expires_at,
    )


def proceed_to_payment(
    db: Session, current_user: User, order_id: str
) -> ProceedToPaymentResponse:
   
    student_id = _get_student_profile_id(current_user)
    order = _get_order_or_error(db, student_id, order_id)

    if order.status != OrderStatus.PENDING:
        raise CoursePurchaseError(
            "Order must pass validation before proceeding to payment.", status_code=400
        )

    if _is_order_expired(order):
        order.status = OrderStatus.EXPIRED
        db.commit()
        raise CoursePurchaseError(
            "This purchase session has expired. Please start again.", status_code=400
        )

    return ProceedToPaymentResponse(
        order_id=order.id,
        total_payable=Decimal(str(order.amount)),
        currency=order.currency,
        status=order.status.value,
    )


def change_course_cancel_order(db: Session, current_user: User, order_id: str) -> None:
    
    student_id = _get_student_profile_id(current_user)
    order = _get_order_or_error(db, student_id, order_id)

    if order.status != OrderStatus.PENDING:
        raise CoursePurchaseError("Only a pending order can be cancelled.", status_code=400)

    order.status = OrderStatus.CANCELLED
    db.commit()


def enroll_free_course(db: Session, current_user: User, course_id: str) -> None:
    """Grant access to a zero-priced course without going through a payment provider."""
    student_id = _get_student_profile_id(current_user)
    if _already_owns_course(db, student_id, course_id):
        return

    # Same checks and Order as the paid flow; only the payment step is skipped.
    result = validate_purchase(db, current_user, course_id)
    if not result.is_valid:
        raise CoursePurchaseError(
            result.failure_reason or "This course cannot be enrolled in.", status_code=400
        )

    order = _get_order_or_error(db, student_id, result.order_id)
    if Decimal(str(order.amount)) != Decimal("0.00"):
        raise CoursePurchaseError("This course is not free.", status_code=400)

    now = datetime.utcnow()
    order.status = OrderStatus.PAID
    # ponytail: Entitlement requires a payment row, so a free enrollment records a
    # $0 SUCCESS payment under STRIPE. Add a FREE provider (enum migration) if
    # reports need to tell them apart.
    payment = Payment(
        order_id=order.id,
        provider=PaymentProvider.STRIPE,
        transaction_id=f"TXN-{uuid.uuid4().hex}",
        amount=Decimal("0.00"),
        currency=order.currency or "USD",
        status=PaymentStatus.SUCCESS,
        paid_at=now,
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)

    activate_course_access_service(db, current_user, payment.id)
