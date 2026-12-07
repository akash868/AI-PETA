import json
import logging
from datetime import datetime, timezone
from decimal import Decimal

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.services.course_access_activation_service import (
    activate_course_access_service,
)

from app.core.config import settings
from app.core.database import get_db

from app.models.address_model import Address, AddressType
from app.models.invoice_model import Invoice
from app.models.order_model import OrderStatus
from app.models.payment_attempt_model import PaymentAttemptStatus
from app.models.payment_event_model import PaymentEventStatus
from app.models.payment_model import (
    PaymentProvider,
    PaymentStatus,
)

from app.repository.invoice_repository import InvoiceRepository
from app.repository.payment_repository import PaymentRepository
from app.repository.payment_event_repository import PaymentEventRepository

from app.services.payment.providers.stripe_provider import (
    StripeProvider,
)

from app.services.payment.providers.paypal_provider import (
    PayPalProvider,
    PayPalProviderError,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/payments",
    tags=["Payments"],
)


# ============================================================
# COMMON HELPERS
# ============================================================


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def get_payment_repository(db: Session) -> PaymentRepository:
    return PaymentRepository(db)


def get_event_repository(db: Session) -> PaymentEventRepository:
    return PaymentEventRepository(db)

def build_invoice_billing_details(
    *,
    order,
    db: Session,
) -> dict:
    """
    Build a billing snapshot for the invoice.

    The values are copied at invoice-generation time so that
    later changes to the user's profile/address do not modify
    an already-issued invoice.
    """

    invoice_repository = InvoiceRepository(db)

    # ---------------------------------------------------------
    # Load order -> student profile -> user
    # ---------------------------------------------------------

    student_profile = order.student_profile

    if not student_profile or not student_profile.user:
        raise HTTPException(
            status_code=500,
            detail="Student billing information not available.",
        )

    user = student_profile.user

    # ---------------------------------------------------------
    # Find billing address
    # ---------------------------------------------------------

    billing_address = (
        invoice_repository.get_default_billing_address(
            user.id
        )
    )

    # Fallback: any billing address
    if not billing_address:
        billing_address = (
            invoice_repository.get_latest_billing_address(
                user.id
            )
        )

    # ---------------------------------------------------------
    # Build snapshot
    # ---------------------------------------------------------

    billing_details = {
        "full_name": user.full_name,
        "email": user.email,
        "phone_number": user.phone_number,
    }

    if billing_address:
        billing_details["address"] = {
            "address_line_1": billing_address.address_line_1,
            "address_line_2": billing_address.address_line_2,
            "city": billing_address.city,
            "state": billing_address.state,
            "postal_code": billing_address.postal_code,
            "country": billing_address.country.name,
        }

    return billing_details

def generate_invoice_for_successful_payment(
    *,
    payment,
    order,
    db: Session,
    source: str,
) -> Invoice:

    repository = InvoiceRepository(db)

    # =========================================================
    # 1. IDEMPOTENCY CHECK
    # =========================================================

    existing_invoice = repository.get_by_payment_id(
        payment.id
    )

    if existing_invoice:
        return existing_invoice

    # =========================================================
    # 2. PAYMENT MUST BE SUCCESS
    # =========================================================

    if payment.status != PaymentStatus.SUCCESS:
        raise HTTPException(
            status_code=409,
            detail="Invoice can only be generated for a successful payment.",
        )

    # =========================================================
    # 3. LOCK SEQUENCE
    # =========================================================

    sequence = repository.get_sequence_for_update(
        "COURSE_PAYMENT"
    )

    if not sequence:
        raise HTTPException(
            status_code=500,
            detail="Invoice sequence is not configured.",
        )

    # =========================================================
    # 4. GENERATE UNIQUE NUMBER
    # =========================================================

    sequence.current_number += 1

    invoice_number = (
        f"{sequence.prefix}"
        f"{sequence.current_number:06d}"
    )

    db.flush()

    # =========================================================
    # 5. PREPARE VALUES
    # =========================================================

    amount = Decimal(str(payment.amount))

    tax = (
        Decimal(str(order.tax_amount))
        if order.tax_amount is not None
        else Decimal("0.00")
    )

    discount = Decimal("0.00")

    # Billing details 
    billing_details = build_invoice_billing_details(
    order=order,
    db=db,
    )

    # =========================================================
    # 6. CREATE INVOICE
    # =========================================================
    try:
        with db.begin_nested():
            invoice = repository.create_invoice(
                invoice_number=invoice_number,
                order_id=order.id,
                payment_id=payment.id,
                student_id=order.student_id,
                course_id=order.course_id,
                amount=amount,
                currency=payment.currency,
                tax=tax,
                discount=discount,
                billing_details=billing_details,
                issued_at=payment.paid_at or utc_now().replace(tzinfo=None),
            )
    except IntegrityError:
        db.rollback()

        existing_invoice = repository.get_by_payment_id(
            payment.id
        )

        if existing_invoice:
            return existing_invoice

        raise

    # =========================================================
    # 7. AUDIT
    # =========================================================

    repository.create_audit_log(
        entity_type="INVOICE",
        entity_id=invoice.id,
        action="INVOICE_GENERATED",
        old_status=None,
        new_status="GENERATED",
        actor="SYSTEM",
        source=source,
        details={
            "invoice_number": invoice.invoice_number,
            "payment_id": payment.id,
            "transaction_id": payment.transaction_id,
            "order_id": order.id,
            "course_id": order.course_id,
            "amount": str(amount),
            "currency": payment.currency,
        },
        timestamp=utc_now().replace(tzinfo=None),
    )

    db.flush()

    return invoice


# ============================================================
# STRIPE WEBHOOK
# ============================================================


@router.post("/webhooks/stripe")
async def stripe_webhook(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Stripe webhook endpoint.

    Flow:

        Stripe
          ↓
        Read raw body
          ↓
        Verify Stripe signature
          ↓
        Check duplicate event
          ↓
        Store PaymentEvent
          ↓
        Process event
          ↓
        Update Payment
          ↓
        Update PaymentAttempt
          ↓
        Update Order
          ↓
        Mark PaymentEvent PROCESSED
          ↓
        Commit
    """

    payload = await request.body()

    if not payload:
        raise HTTPException(
            status_code=400,
            detail="Empty webhook payload.",
        )

    signature = request.headers.get("stripe-signature")

    if not signature:
        raise HTTPException(
            status_code=400,
            detail="Missing Stripe signature.",
        )

    # --------------------------------------------------------
    # Verify Stripe signature
    # --------------------------------------------------------

    if not settings.STRIPE_WEBHOOK_SECRET:
        logger.error("STRIPE_WEBHOOK_SECRET is not configured.")
        raise HTTPException(
            status_code=503,
            detail="Stripe webhooks are not configured.",
        )

    try:
        event = StripeProvider.verify_webhook(
            payload=payload,
            signature=signature,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid webhook payload.",
        ) from exc

    except stripe.error.SignatureVerificationError as exc:
        # Usual cause locally: STRIPE_WEBHOOK_SECRET is not the one
        # printed by `stripe listen`.
        logger.warning("Stripe webhook signature verification failed.")
        raise HTTPException(
            status_code=400,
            detail="Invalid webhook signature.",
        ) from exc

    # --------------------------------------------------------
    # Event information
    # --------------------------------------------------------
    event = event.to_dict()
    event_id = event.get("id")
    event_type = event.get("type")

    if not event_id:
        raise HTTPException(
            status_code=400,
            detail="Missing Stripe event ID.",
        )

    if not event_type:
        raise HTTPException(
            status_code=400,
            detail="Missing Stripe event type.",
        )

    event_repository = get_event_repository(db)

    # --------------------------------------------------------
    # Duplicate check
    # --------------------------------------------------------

    existing_event = event_repository.get_by_provider_event_id(
        provider=PaymentProvider.STRIPE,
        provider_event_id=event_id,
    )

    if (
        existing_event
        and existing_event.processing_status != PaymentEventStatus.FAILED
    ):
        return {
            "status": "already_processed",
        }

    # --------------------------------------------------------
    # Store event (or retry one that FAILED — course activation
    # commits on its own, so a failure after it leaves the row
    # behind and Stripe's retries would otherwise be swallowed)
    # --------------------------------------------------------

    if existing_event:
        event_record = existing_event
        event_record.processing_status = PaymentEventStatus.RECEIVED
        event_record.processing_error = None

    else:
        try:
            event_record = event_repository.create(
                provider=PaymentProvider.STRIPE,
                provider_event_id=event_id,
                event_type=event_type,
                payload=event,
            )

        except IntegrityError:
            db.rollback()

            existing_event = event_repository.get_by_provider_event_id(
                provider=PaymentProvider.STRIPE,
                provider_event_id=event_id,
            )

            if existing_event:
                return {
                    "status": "already_processed",
                }

            raise HTTPException(
                status_code=500,
                detail="Unable to record Stripe event.",
            )

    # --------------------------------------------------------
    # Process event
    # --------------------------------------------------------

    try:

        if event_type == "payment_intent.succeeded":

            process_payment_intent_succeeded(
                event=event,
                db=db,
            )

        elif event_type == "payment_intent.payment_failed":

            process_payment_intent_failed(
                event=event,
                db=db,
            )

        elif event_type == "payment_intent.processing":

            process_payment_intent_processing(
                event=event,
                db=db,
            )

        else:
            # Event is valid but not relevant to our application.
            event_record.processing_status = PaymentEventStatus.IGNORED

            event_record.processed_at = utc_now()

            db.commit()

            return {
                "status": "ignored",
            }

        event_record.processing_status = PaymentEventStatus.PROCESSED
        event_record.processed_at = utc_now()

        db.commit()

    except HTTPException as exc:
        logger.error(
            "Stripe webhook rejected: event_id=%s event_type=%s detail=%s",
            event_id,
            event_type,
            exc.detail,
        )

        db.rollback()

        # Keep the event as FAILED so it can be investigated.
        _mark_event_failed(
            db=db,
            provider=PaymentProvider.STRIPE,
            provider_event_id=event_id,
            error=str(exc),
        )

        raise

    except Exception as exc:
        logger.exception(
            "Stripe webhook processing failed: event_id=%s event_type=%s",
            event_id,
            event_type,
        )

        db.rollback()

        _mark_event_failed(
            db=db,
            provider=PaymentProvider.STRIPE,
            provider_event_id=event_id,
            error=str(exc),
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to process Stripe webhook.",
        ) from exc

    return {
        "status": "received",
    }


# ============================================================
# PAYPAL WEBHOOK
# ============================================================


@router.post("/webhooks/paypal")
async def paypal_webhook(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    PayPal webhook endpoint.

    PayPal webhook signatures must be verified through
    PayPal's verify-webhook-signature API before the event
    is trusted.
    """

    payload = await request.body()

    if not payload:
        raise HTTPException(
            status_code=400,
            detail="Empty webhook payload.",
        )

    # --------------------------------------------------------
    # Parse JSON
    # --------------------------------------------------------

    try:
        event = json.loads(payload)

    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid webhook payload.",
        ) from exc

    # --------------------------------------------------------
    # Required PayPal transmission headers
    # --------------------------------------------------------

    transmission_id = request.headers.get(
        "paypal-transmission-id"
    )

    transmission_time = request.headers.get(
        "paypal-transmission-time"
    )

    transmission_sig = request.headers.get(
        "paypal-transmission-sig"
    )

    cert_url = request.headers.get(
        "paypal-cert-url"
    )

    auth_algo = request.headers.get(
        "paypal-auth-algo"
    )

    required_headers = {
        "paypal-transmission-id": transmission_id,
        "paypal-transmission-time": transmission_time,
        "paypal-transmission-sig": transmission_sig,
        "paypal-cert-url": cert_url,
        "paypal-auth-algo": auth_algo,
    }

    missing_headers = [
        name
        for name, value in required_headers.items()
        if not value
    ]

    if missing_headers:
        raise HTTPException(
            status_code=400,
            detail="Missing PayPal webhook verification headers.",
        )

    # --------------------------------------------------------
    # Event information
    # --------------------------------------------------------

    event_id = event.get("id")
    event_type = event.get("event_type")

    if not event_id:
        raise HTTPException(
            status_code=400,
            detail="Missing PayPal event ID.",
        )

    if not event_type:
        raise HTTPException(
            status_code=400,
            detail="Missing PayPal event type.",
        )

    # --------------------------------------------------------
    # Verify webhook with PayPal
    # --------------------------------------------------------

    paypal_provider = PayPalProvider()

    try:

        verified = paypal_provider.verify_webhook(
            transmission_id=transmission_id,
            transmission_time=transmission_time,
            transmission_sig=transmission_sig,
            cert_url=cert_url,
            auth_algo=auth_algo,
            webhook_event=event,
        )

    except PayPalProviderError as exc:

        raise HTTPException(
            status_code=400,
            detail="Unable to verify PayPal webhook.",
        ) from exc

    if not verified:
        raise HTTPException(
            status_code=400,
            detail="Invalid PayPal webhook signature.",
        )

    event_repository = get_event_repository(db)

    # --------------------------------------------------------
    # Duplicate check
    # --------------------------------------------------------

    existing_event = event_repository.get_by_provider_event_id(
        provider=PaymentProvider.PAYPAL,
        provider_event_id=event_id,
    )

    if existing_event:
        return {
            "status": "already_processed",
        }

    # --------------------------------------------------------
    # Store event
    # --------------------------------------------------------

    try:

        event_record = event_repository.create(
            provider=PaymentProvider.PAYPAL,
            provider_event_id=event_id,
            event_type=event_type,
            payload=event,
        )

    except IntegrityError:

        db.rollback()

        existing_event = event_repository.get_by_provider_event_id(
            provider=PaymentProvider.PAYPAL,
            provider_event_id=event_id,
        )

        if existing_event:
            return {
                "status": "already_processed",
            }

        raise HTTPException(
            status_code=500,
            detail="Unable to record PayPal event.",
        )

    # --------------------------------------------------------
    # Process event
    # --------------------------------------------------------

    try:
        logger.info(
            "Processing PayPal webhook: event_id=%s event_type=%s",
            event_id,
            event_type,
        )

        if event_type == "PAYMENT.CAPTURE.COMPLETED":

            process_paypal_capture_completed(
                event=event,
                db=db,
            )

        elif event_type == "PAYMENT.CAPTURE.DENIED":

            process_paypal_capture_denied(
                event=event,
                db=db,
            )

        elif event_type == "PAYMENT.CAPTURE.REFUNDED":

            process_paypal_capture_refunded(
                event=event,
                db=db,
            )

        else:

            event_record.processing_status = PaymentEventStatus.IGNORED
            event_record.processed_at = utc_now()

            db.commit()

            return {
                "status": "ignored",
            }

        event_record.processing_status = PaymentEventStatus.PROCESSED
        event_record.processed_at = utc_now()

        db.commit()

    except HTTPException as exc:

        logger.error(
        "PayPal webhook rejected: event_id=%s event_type=%s detail=%s",
        event_id,
        event_type,
        exc.detail,
        )

        db.rollback()

        _mark_event_failed(
            db=db,
            provider=PaymentProvider.PAYPAL,
            provider_event_id=event_id,
            error=str(exc),
        )

        raise

    except Exception as exc:

        logger.exception(
        "PayPal webhook processing failed: event_id=%s event_type=%s",
        event_id,
        event_type,
        )

        db.rollback()

        _mark_event_failed(
            db=db,
            provider=PaymentProvider.PAYPAL,
            provider_event_id=event_id,
            error=str(exc),
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to process PayPal webhook.",
        ) from exc

    return {
        "status": "received",
    }


# ============================================================
# STRIPE - SUCCESS
# ============================================================


def process_payment_intent_succeeded(
    *,
    event,
    db: Session,
):
    payment_intent = event.get("data", {}).get("object", {})

    provider_payment_id = payment_intent.get("id")

    if not provider_payment_id:
        raise HTTPException(
            status_code=400,
            detail="Invalid PaymentIntent",
        )

    if payment_intent.get("status") != "succeeded":
        raise HTTPException(
            status_code=400,
            detail="PaymentIntent has not succeeded.",
        )

    metadata = payment_intent.get("metadata") or {}

    payment_id = metadata.get("payment_id")
    order_id = metadata.get("order_id")

    if not payment_id or not order_id:
        raise HTTPException(
            status_code=400,
            detail="Invalid payment metadata.",
        )

    repository = PaymentRepository(db)

    payment = repository.get_payment_by_id(
        payment_id,
        for_update=True,
    )

    if not payment:
        raise HTTPException(
            status_code=404,
            detail="Payment not found.",
        )

    # --------------------------------------------------------
    # Validate relationship
    # --------------------------------------------------------

    if payment.order_id != order_id:
        raise HTTPException(
            status_code=400,
            detail="Payment/order mismatch",
        )

    if payment.provider != PaymentProvider.STRIPE:
        raise HTTPException(
            status_code=400,
            detail="Payment provider mismatch.",
        )

    if payment.provider_order_id != provider_payment_id:
        raise HTTPException(
            status_code=400,
            detail="Provider payment mismatch.",
        )

    # --------------------------------------------------------
    # Validate amount
    # --------------------------------------------------------

    stripe_amount = (
        Decimal(str(payment_intent.get("amount", 0)))
        / Decimal("100")
    )

    if stripe_amount != Decimal(str(payment.amount)):
        raise HTTPException(
            status_code=400,
            detail="Payment amount mismatch.",
        )

    # --------------------------------------------------------
    # Validate currency
    # --------------------------------------------------------

    stripe_currency = (
        payment_intent.get("currency") or ""
    ).upper()

    if stripe_currency != payment.currency.upper():
        raise HTTPException(
            status_code=400,
            detail="Payment currency mismatch.",
        )

    # --------------------------------------------------------
    # Lock order
    # --------------------------------------------------------

    order = repository.get_order_by_id(
        payment.order_id,
        for_update=True,
    )

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found.",
        )

    # --------------------------------------------------------
    # Already successful
    # --------------------------------------------------------

    if payment.status == PaymentStatus.SUCCESS:
        # Course activation commits on its own, so an earlier run can have
        # stopped after it but before the invoice. Invoice generation is
        # idempotent — make sure it exists, then stop.
        generate_invoice_for_successful_payment(
            payment=payment,
            order=order,
            db=db,
            source="STRIPE_WEBHOOK",
        )
        return

    # --------------------------------------------------------
    # Update Payment
    # --------------------------------------------------------

    repository.update_payment(
        payment,
        status=PaymentStatus.SUCCESS,
        provider_payment_id=provider_payment_id,
        paid_at=utc_now(),
        failure_reason=None,
    )

    # --------------------------------------------------------
    # Update latest attempt
    # --------------------------------------------------------

    attempt = repository.get_latest_payment_attempt(
        payment.id,
        for_update=True,
    )

    if attempt:

        repository.update_payment_attempt(
            attempt,
            status=PaymentAttemptStatus.SUCCESS,
            failure_reason=None,
        )

    # --------------------------------------------------------
    # Update Order
    # --------------------------------------------------------

    if order.status != OrderStatus.PAID:

        order.status = OrderStatus.PAID

        db.flush()

    # --------------------------------------------------------
    # Load Student User
    # --------------------------------------------------------

    student_profile = order.student_profile

    if not student_profile or not student_profile.user:
        raise HTTPException(
            status_code=500,
            detail="Student user not found for order.",
        )

    student_user = student_profile.user

    # ACTIVATE COURSE AFTER SUCCESSFUL PAYMENT
    activate_course_access_service(
        db=db,
        current_student=student_user,
        payment_id=payment.id,
    )

    # --------------------------------------------------------
    # Generate Invoice
    # --------------------------------------------------------

    generate_invoice_for_successful_payment(
        payment=payment,
        order=order,
        db=db,
        source="STRIPE_WEBHOOK",
    )    

# ============================================================
# STRIPE - FAILED
# ============================================================


def process_payment_intent_failed(
    *,
    event,
    db: Session,
):
    payment_intent = event.get("data", {}).get("object", {})

    provider_payment_id = payment_intent.get("id")

    if not provider_payment_id:
        raise HTTPException(
            status_code=400,
            detail="Invalid PaymentIntent",
        )

    metadata = payment_intent.get("metadata") or {}

    payment_id = metadata.get("payment_id")
    order_id = metadata.get("order_id")

    if not payment_id or not order_id:
        raise HTTPException(
            status_code=400,
            detail="Invalid payment metadata.",
        )

    repository = PaymentRepository(db)

    payment = repository.get_payment_by_id(
        payment_id,
        for_update=True,
    )

    if not payment:
        raise HTTPException(
            status_code=404,
            detail="Payment not found.",
        )

    if payment.order_id != order_id:
        raise HTTPException(
            status_code=400,
            detail="Payment/order mismatch",
        )

    if payment.provider != PaymentProvider.STRIPE:
        raise HTTPException(
            status_code=400,
            detail="Payment provider mismatch.",
        )

    if payment.provider_order_id != provider_payment_id:
        raise HTTPException(
            status_code=400,
            detail="Provider payment mismatch.",
        )

    # Never downgrade SUCCESS.
    if payment.status == PaymentStatus.SUCCESS:
        return

    last_payment_error = (
        payment_intent.get("last_payment_error") or {}
    )

    failure_reason = (
        last_payment_error.get("message")
        or "Payment failed"
    )

    repository.update_payment(
        payment,
        status=PaymentStatus.FAILED,
        failure_reason=failure_reason,
    )

    attempt = repository.get_latest_payment_attempt(
        payment.id,
        for_update=True,
    )

    if attempt:

        repository.update_payment_attempt(
            attempt,
            status=PaymentAttemptStatus.FAILED,
            failure_reason=failure_reason,
        )


# ============================================================
# STRIPE - PROCESSING
# ============================================================


def process_payment_intent_processing(
    *,
    event,
    db: Session,
):
    payment_intent = event.get("data", {}).get("object", {})

    provider_payment_id = payment_intent.get("id")

    if not provider_payment_id:
        raise HTTPException(
            status_code=400,
            detail="Invalid PaymentIntent",
        )

    metadata = payment_intent.get("metadata") or {}

    payment_id = metadata.get("payment_id")
    order_id = metadata.get("order_id")

    if not payment_id or not order_id:
        raise HTTPException(
            status_code=400,
            detail="Invalid payment metadata.",
        )

    repository = PaymentRepository(db)

    payment = repository.get_payment_by_id(
        payment_id,
        for_update=True,
    )

    if not payment:
        raise HTTPException(
            status_code=404,
            detail="Payment not found.",
        )

    if payment.order_id != order_id:
        raise HTTPException(
            status_code=400,
            detail="Payment/order mismatch",
        )

    if payment.provider != PaymentProvider.STRIPE:
        raise HTTPException(
            status_code=400,
            detail="Payment provider mismatch.",
        )

    if payment.provider_order_id != provider_payment_id:
        raise HTTPException(
            status_code=400,
            detail="Provider payment mismatch.",
        )

    # Never move SUCCESS backwards.
    if payment.status == PaymentStatus.SUCCESS:
        return

    repository.update_payment(
        payment,
        status=PaymentStatus.PENDING,
    )

    attempt = repository.get_latest_payment_attempt(
        payment.id,
        for_update=True,
    )

    if attempt:

        repository.update_payment_attempt(
            attempt,
            status=PaymentAttemptStatus.PENDING,
        )


# ============================================================
# PAYPAL - CAPTURE COMPLETED
# ============================================================


def process_paypal_capture_completed(
    *,
    event,
    db: Session,
):
    """
    Handle:

        PAYMENT.CAPTURE.COMPLETED

    PayPal structure:

        resource.id
            = Capture ID

        resource.supplementary_data.related_ids.order_id
            = PayPal Order ID

        resource.amount.value
            = Captured amount

        resource.amount.currency_code
            = Currency
    """

    resource = event.get("resource") or {}

    capture_id = resource.get("id")

    if not capture_id:
        raise HTTPException(
            status_code=400,
            detail="Missing PayPal capture ID.",
        )

    status = resource.get("status")

    if status != "COMPLETED":
        raise HTTPException(
            status_code=400,
            detail="PayPal capture is not completed.",
        )

    related_ids = (
        resource
        .get("supplementary_data", {})
        .get("related_ids", {})
    )

    paypal_order_id = related_ids.get("order_id")

    if not paypal_order_id:
        raise HTTPException(
            status_code=400,
            detail="Missing PayPal order ID.",
        )

    repository = PaymentRepository(db)

    # --------------------------------------------------------
    # Find payment by PayPal order ID
    # --------------------------------------------------------

    payment = repository.get_payment_by_provider_order_id(
    provider=PaymentProvider.PAYPAL,
    provider_order_id=paypal_order_id,
    for_update=True,
    )

    if not payment:
        raise HTTPException(
            status_code=404,
            detail="PayPal payment not found.",
        )

    if payment.provider != PaymentProvider.PAYPAL:
        raise HTTPException(
            status_code=400,
            detail="Payment provider mismatch.",
        )

    if payment.provider_order_id != paypal_order_id:
        raise HTTPException(
            status_code=400,
            detail="PayPal order mismatch.",
        )

    # --------------------------------------------------------
    # Validate amount
    # --------------------------------------------------------

    amount_data = resource.get("amount") or {}

    paypal_amount = Decimal(
        str(amount_data.get("value", "0"))
    )

    if paypal_amount != Decimal(str(payment.amount)):
        raise HTTPException(
            status_code=400,
            detail="Payment amount mismatch.",
        )

    # --------------------------------------------------------
    # Validate currency
    # --------------------------------------------------------

    paypal_currency = (
        amount_data.get("currency_code") or ""
    ).upper()

    if paypal_currency != payment.currency.upper():
        raise HTTPException(
            status_code=400,
            detail="Payment currency mismatch.",
        )

    # --------------------------------------------------------
    # Lock order
    # --------------------------------------------------------

    order = repository.get_order_by_id(
        payment.order_id,
        for_update=True,
    )

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found.",
        )

    # --------------------------------------------------------
    # Never downgrade SUCCESS
    # --------------------------------------------------------

    if payment.status == PaymentStatus.SUCCESS:
        return

    # --------------------------------------------------------
    # Payment SUCCESS
    # --------------------------------------------------------

    repository.update_payment(
        payment,
        status=PaymentStatus.SUCCESS,
        provider_payment_id=capture_id,
        paid_at=utc_now(),
        failure_reason=None,
    )

    # --------------------------------------------------------
    # Attempt SUCCESS
    # --------------------------------------------------------

    attempt = repository.get_latest_payment_attempt(
        payment.id,
        for_update=True,
    )

    if attempt:

        repository.update_payment_attempt(
            attempt,
            status=PaymentAttemptStatus.SUCCESS,
            failure_reason=None,
        )

    # --------------------------------------------------------
    # Order PAID
    # --------------------------------------------------------

    if order.status != OrderStatus.PAID:

        order.status = OrderStatus.PAID

        db.flush()

    # --------------------------------------------------------
    # Load Student User
    # --------------------------------------------------------

    student_profile = order.student_profile

    if not student_profile or not student_profile.user:
        raise HTTPException(
            status_code=500,
            detail="Student user not found for order.",
        )

    student_user = student_profile.user

    # ACTIVATE COURSE AFTER SUCCESSFUL PAYMENT
    activate_course_access_service(
        db=db,
        current_student=student_user,
        payment_id=payment.id,
    )    

    logger.info(
    "PayPal payment marked SUCCESS: payment_id=%s order_id=%s",
    payment.id,
    order.id,
    )

    logger.info(
    "Generating invoice: payment_id=%s order_id=%s",
    payment.id,
    order.id,
    )    

    invoice=generate_invoice_for_successful_payment(
    payment=payment,
    order=order,
    db=db,
    source="PAYPAL_WEBHOOK",
    )    

    logger.info(
    "Invoice generated: invoice_id=%s invoice_number=%s payment_id=%s",
    invoice.id,
    invoice.invoice_number,
    payment.id,
    )

# ============================================================
# PAYPAL - CAPTURE DENIED
# ============================================================


def process_paypal_capture_denied(
    *,
    event,
    db: Session,
):
    resource = event.get("resource") or {}

    capture_id = resource.get("id")

    if not capture_id:
        raise HTTPException(
            status_code=400,
            detail="Missing PayPal capture ID.",
        )

    related_ids = (
        resource
        .get("supplementary_data", {})
        .get("related_ids", {})
    )

    paypal_order_id = related_ids.get("order_id")

    if not paypal_order_id:
        raise HTTPException(
            status_code=400,
            detail="Missing PayPal order ID.",
        )

    repository = PaymentRepository(db)

    payment = repository.get_payment_by_provider_order_id(
    provider=PaymentProvider.PAYPAL,
    provider_order_id=paypal_order_id,
    for_update=True,
    )

    if not payment:
        raise HTTPException(
            status_code=404,
            detail="PayPal payment not found.",
        )

    if payment.provider_order_id != paypal_order_id:
        raise HTTPException(
            status_code=400,
            detail="PayPal order mismatch.",
        )

    # Never downgrade SUCCESS.
    if payment.status == PaymentStatus.SUCCESS:
        return

    failure_reason = (
        resource.get("status_details", {}).get("reason")
        or "PayPal payment was denied"
    )

    repository.update_payment(
        payment,
        status=PaymentStatus.FAILED,
        failure_reason=failure_reason,
    )

    attempt = repository.get_latest_payment_attempt(
        payment.id,
        for_update=True,
    )

    if attempt:

        repository.update_payment_attempt(
            attempt,
            status=PaymentAttemptStatus.FAILED,
            failure_reason=failure_reason,
        )


# ============================================================
# PAYPAL - CAPTURE REFUNDED
# ============================================================


def process_paypal_capture_refunded(
    *,
    event,
    db: Session,
):
    """
    Story 10 does not perform refunds.

    This handler is included so a refund webhook does not
    remain unprocessed.

    Actual refund business logic should belong to the
    refund/payment-management flow.
    """

    resource = event.get("resource") or {}

    capture_id = resource.get("id")

    if not capture_id:
        raise HTTPException(
            status_code=400,
            detail="Missing PayPal capture ID.",
        )

    repository = PaymentRepository(db)

    # We deliberately do not change Payment to REFUNDED here
    # until the dedicated refund flow is implemented.
    #
    # The webhook is stored and marked PROCESSED.


# ============================================================
# EVENT FAILURE
# ============================================================


def _mark_event_failed(
    *,
    db: Session,
    provider: PaymentProvider,
    provider_event_id: str,
    error: str | None = None,
):
    """
    Mark PaymentEvent as FAILED in its own transaction.
    """

    try:
        event_repository = PaymentEventRepository(db)

        event_record = (
            event_repository.get_by_provider_event_id(
                provider=provider,
                provider_event_id=provider_event_id,
            )
        )

        if not event_record:
            db.rollback()
            return

        event_record.processing_status = (
            PaymentEventStatus.FAILED
        )

        event_record.processing_error = error
        event_record.processed_at = utc_now()

        db.commit()

    except Exception:
        db.rollback()
