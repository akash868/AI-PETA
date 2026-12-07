from datetime import date, datetime
import math
import uuid
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.invoice_model import Invoice
from app.models.order_model import OrderStatus
from app.models.payment_model import (
    Payment,
    PaymentMethod,
    PaymentProvider,
    PaymentStatus,
)
from app.models.payment_attempt_model import (
    PaymentAttemptStatus,
)

from app.repository.invoice_repository import InvoiceRepository
from app.repository.payment_repository import (
    PaymentRepository,
)

from app.schemas.payment_details_schema import BillingAddressResponse, BillingDetailsResponse, CoursePaymentDetailsResponse, PaymentDetailsResponse
from app.schemas.payment_history_schema import PaymentHistoryItem, PaymentHistoryResponse
from app.schemas.payment_schema import PaymentInitiationResponse, PaymentResponse
from app.services.payment.providers.paypal_provider import (
    PayPalProvider,
    PayPalProviderError,
)

from app.services.payment.providers.stripe_provider import (
    StripeProvider,
    StripeProviderError,
)


class PaymentService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = PaymentRepository(db)
        self.invoice_repository = InvoiceRepository(db)

        self._stripe_provider: StripeProvider | None = None
        self._paypal_provider: PayPalProvider | None = None

    # Built on first use: the read-only endpoints (history, details) never call a
    # provider, so a missing gateway key must not 500 them.
    @property
    def stripe_provider(self) -> StripeProvider:
        if self._stripe_provider is None:
            self._stripe_provider = StripeProvider()
        return self._stripe_provider

    @property
    def paypal_provider(self) -> PayPalProvider:
        if self._paypal_provider is None:
            self._paypal_provider = PayPalProvider()
        return self._paypal_provider

    # =========================================================
    # ID GENERATORS
    # =========================================================

    @staticmethod
    def generate_transaction_id() -> str:
        """
        Generate application-level transaction ID.

        Example:
            TXN-8c4f3f...
        """

        return f"TXN-{uuid.uuid4().hex}"

    @staticmethod
    def generate_idempotency_key() -> str:
        """
        Generate a unique idempotency key for one
        payment attempt.

        The same key belongs to the same attempt.
        """

        return f"payment-attempt-{uuid.uuid4().hex}"

    # =========================================================
    # PROVIDER + PAYMENT METHOD VALIDATION
    # =========================================================

    @staticmethod
    def validate_provider_and_method(
        provider: PaymentProvider,
        payment_method: PaymentMethod,
    ) -> None:

        valid_mapping = {
            PaymentProvider.STRIPE: {
                PaymentMethod.CARD,
                PaymentMethod.UPI,
            },
            PaymentProvider.PAYPAL: {
                PaymentMethod.WALLET,
            },
        }

        allowed_methods = valid_mapping.get(
            provider,
            set(),
        )

        if payment_method not in allowed_methods:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"{payment_method.value} is not "
                    f"supported with {provider.value}"
                ),
            )

    # =========================================================
    # CREATE PAYMENT
    # =========================================================

    def create_payment(
        self,
        *,
        order_id: str,
        student_id: str,
        provider: PaymentProvider,
        payment_method: PaymentMethod,
    ) -> PaymentInitiationResponse:

        # =====================================================
        # 1. VALIDATE PROVIDER / PAYMENT METHOD
        # =====================================================

        self.validate_provider_and_method(
            provider,
            payment_method,
        )

        # =====================================================
        # 2. LOAD AND LOCK ORDER
        # =====================================================

        order = self.repository.get_order_by_id(
            order_id,
            for_update=True,
        )

        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Order not found.",
            )

        if order.expires_at and order.expires_at <= datetime.utcnow():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Order has expired.",
            )

        # =====================================================
        # 3. VERIFY STUDENT OWNS ORDER
        # =====================================================

        if order.student_id != student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "You are not authorized "
                    "to pay this order."
                ),
            )

        # =====================================================
        # 4. VALIDATE ORDER STATUS
        # =====================================================

        if order.status == OrderStatus.PAID:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Order has already been paid.",
            )

        if order.status in {
            OrderStatus.EXPIRED,
            OrderStatus.CANCELLED,
        }:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Order is no longer payable.",
            )

        # =====================================================
        # 5. VALIDATE ORDER AMOUNT
        # =====================================================

        if (
            order.amount is None
            or order.amount <= Decimal("0.00")
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Order has an invalid payable amount.",
            )

        # =====================================================
        # 6. CHECK EXISTING PAYMENT
        # =====================================================

        payment = (
            self.repository
            .get_payment_by_order_and_provider(
                order_id=order.id,
                provider=provider,
                for_update=True,
            )
        )

        # =====================================================
        # 7. HANDLE EXISTING PAYMENT
        # =====================================================

        create_new_attempt = False

        if payment:

            # -------------------------------------------------
            # Provider cannot change for an existing Payment
            # -------------------------------------------------

            if payment.provider != provider:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "Payment provider cannot be "
                        "changed for an existing payment."
                    ),
                )

            # -------------------------------------------------
            # Already successful
            # -------------------------------------------------

            if payment.status == PaymentStatus.SUCCESS:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Payment has already succeeded.",
                )

            # -------------------------------------------------
            # Initialization already in progress
            # -------------------------------------------------

            if payment.status == PaymentStatus.CREATED:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "Payment initialization is "
                        "already in progress."
                    ),
                )

            # -------------------------------------------------
            # Existing pending payment
            # -------------------------------------------------

            if payment.status == PaymentStatus.PENDING:

                # =================================================
                # SAME METHOD → REUSE EXISTING PAYMENT INTENT
                # =================================================

                if payment.payment_method == payment_method:

                    if provider == PaymentProvider.STRIPE:

                        if not payment.provider_order_id:
                            raise HTTPException(
                                status_code=status.HTTP_409_CONFLICT,
                                detail=(
                                    "Existing Stripe payment is "
                                    "missing its PaymentIntent ID."
                                ),
                            )

                        try:
                            payment_intent = (
                                self.stripe_provider.retrieve_payment_intent(
                                    payment.provider_order_id
                                )
                            )
                        except StripeProviderError:
                            raise HTTPException(
                                status_code=status.HTTP_502_BAD_GATEWAY,
                                detail=(
                                    "Unable to retrieve the existing "
                                    "Stripe payment."
                                ),
                            )

                        if not payment_intent.client_secret:
                            raise HTTPException(
                                status_code=status.HTTP_502_BAD_GATEWAY,
                                detail=(
                                    "Existing Stripe payment has "
                                    "no client secret."
                                ),
                            )

                        return self._build_payment_initiation_response(
                            payment,
                            client_secret=payment_intent.client_secret,
                        )

                    return self._build_payment_initiation_response(payment)

                # =================================================
                # DIFFERENT METHOD → CANCEL OLD ATTEMPT
                # =================================================

                latest_attempt = (
                    self.repository.get_latest_payment_attempt(
                        payment.id,
                        for_update=True,
                    )
                )

                if provider == PaymentProvider.STRIPE:

                    if payment.provider_order_id:

                        try:
                            self.stripe_provider.cancel_payment_intent(
                                payment.provider_order_id,
                                cancellation_reason="abandoned",
                            )
                        except StripeProviderError:
                            raise HTTPException(
                                status_code=status.HTTP_502_BAD_GATEWAY,
                                detail=(
                                    "Unable to cancel the existing "
                                    "Stripe payment."
                                ),
                            )

                # Mark the previous attempt as cancelled
                if latest_attempt:
                    self.repository.update_payment_attempt(
                        latest_attempt,
                        status=PaymentAttemptStatus.CANCELLED,
                    )

                # Update the Payment to the newly selected method
                payment.payment_method = payment_method

                self.db.flush()

                create_new_attempt = True

            # =================================================
            # FAILED / UNKNOWN → CREATE RETRY ATTEMPT
            # =================================================

            elif payment.status == PaymentStatus.FAILED:

                payment.payment_method = payment_method
                self.db.flush()

                create_new_attempt = True


            elif payment.status == PaymentStatus.UNKNOWN:

                # -------------------------------------------------
                # Reconcile UNKNOWN payment with provider
                # -------------------------------------------------

                if provider == PaymentProvider.STRIPE:

                    if not payment.provider_order_id:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail=(
                                "Unable to reconcile the unknown "
                                "Stripe payment because its PaymentIntent ID is missing."
                            ),
                        )

                    try:
                        payment_intent = (
                            self.stripe_provider.retrieve_payment_intent(
                                payment.provider_order_id
                            )
                        )
                    except StripeProviderError:
                        raise HTTPException(
                            status_code=status.HTTP_502_BAD_GATEWAY,
                            detail=(
                                "Unable to verify the payment status "
                                "with Stripe."
                            ),
                        )

                    # Stripe payment already succeeded.
                    if payment_intent.status == "succeeded":

                        payment.status = PaymentStatus.SUCCESS
                        self.db.flush()

                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail=(
                                "Payment has already succeeded. "
                                "Please wait for course access to be updated."
                            ),
                        )

                    # Stripe is still processing.
                    if payment_intent.status == "processing":

                        payment.status = PaymentStatus.PENDING
                        self.db.flush()

                        return self._build_payment_initiation_response(
                            payment,
                            client_secret=payment_intent.client_secret,
                        )

                    # Stripe still expects/requires payment details.
                    if payment_intent.status in {
                        "requires_payment_method",
                        "requires_confirmation",
                        "requires_action",
                    }:

                        payment.status = PaymentStatus.PENDING
                        payment.payment_method = payment_method
                        self.db.flush()

                        return self._build_payment_initiation_response(
                            payment,
                            client_secret=payment_intent.client_secret,
                        )

                    # Stripe PaymentIntent is cancelled.
                    if payment_intent.status == "canceled":

                        payment.status = PaymentStatus.FAILED
                        self.db.flush()

                        create_new_attempt = True

                    else:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail=(
                                f"Payment is currently in Stripe status "
                                f"'{payment_intent.status}' and cannot be retried yet."
                            ),
                        )

                else:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            "Payment status is unknown and cannot be "
                            "reconciled for this provider."
                        ),
                    )

            else:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Payment is not available for retry.",
                )


        # =====================================================
        # 8. CREATE PAYMENT
        # =====================================================

        if not payment:

            payment = self.repository.create_payment(
                order_id=order.id,
                provider=provider,
                transaction_id=self.generate_transaction_id(),
                amount=order.amount,
                currency=order.currency,
                payment_method=payment_method,
            )

            create_new_attempt = True


        # =====================================================
        # 9. CREATE PAYMENT ATTEMPT
        # =====================================================

        if create_new_attempt:

            attempt_number = (
                self.repository.get_next_attempt_number(
                    order.id
                )
            )

            attempt = self.repository.create_payment_attempt(
                order_id=order.id,
                payment_id=payment.id,
                provider=provider,
                attempt_number=attempt_number,
                idempotency_key=self.generate_idempotency_key(),
            )

        # =====================================================
        # 10. COMMIT LOCAL PAYMENT STATE
        # =====================================================

        try:
            self.db.commit()

        except Exception:
            self.db.rollback()

            raise HTTPException(
                status_code=(
                    status.HTTP_500_INTERNAL_SERVER_ERROR
                ),
                detail="Unable to initialize payment.",
            )

        # =====================================================
        # 11. CALL PAYMENT PROVIDER
        # =====================================================

        try:

            # =================================================
            # STRIPE
            # =================================================

            if provider == PaymentProvider.STRIPE:

                provider_result = (
                    self.stripe_provider
                    .create_payment_intent(
                        amount=order.amount,
                        currency=order.currency,
                        payment_method=payment_method,
                        idempotency_key=(
                            attempt.idempotency_key
                        ),
                        metadata={
                            "order_id": order.id,
                            "payment_id": payment.id,
                            "transaction_id": (
                                payment.transaction_id
                            ),
                            "attempt_id": attempt.id,
                        },
                    )
                )

            # =================================================
            # PAYPAL
            # =================================================

            elif provider == PaymentProvider.PAYPAL:

                provider_result = (
                    self.paypal_provider
                    .create_wallet_order(
                        amount=order.amount,
                        currency=order.currency,
                        idempotency_key=(
                            attempt.idempotency_key
                        ),
                        order_id=order.id,
                        transaction_id=(
                            payment.transaction_id
                        ),
                    )
                )

            else:

                raise RuntimeError(
                    "Unsupported payment provider"
                )

        # =====================================================
        # PROVIDER ERRORS
        # =====================================================

        except (
            StripeProviderError,
            PayPalProviderError,
        ):

            self._mark_provider_failure(
                payment_id=payment.id,
                attempt_id=attempt.id,
            )

            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=(
                    "Payment provider is currently "
                    "unavailable."
                ),
            )

        # =====================================================
        # UNEXPECTED ERRORS
        # =====================================================

        except Exception:

            self._mark_provider_failure(
                payment_id=payment.id,
                attempt_id=attempt.id,
            )

            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=(
                    "Payment provider is currently "
                    "unavailable."
                ),
            )

        # =====================================================
        # 12. SAVE PROVIDER INFORMATION
        # =====================================================

        try:
            payment = self.repository.get_payment_by_id(payment.id)
            attempt = self.repository.get_payment_attempt_by_id(attempt.id)

            if not payment:
                self.db.rollback()

                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Payment not found.",
                )

            if not attempt:
                self.db.rollback()

                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Payment attempt not found.",
                )

            self.repository.update_payment(
                payment,
                provider_order_id=provider_result.provider_order_id,
                provider_payment_id=provider_result.provider_payment_id,
                status=PaymentStatus.PENDING,
            )

            self.repository.update_payment_attempt(
                attempt,
                status=PaymentAttemptStatus.PENDING,
            )

            self.db.commit()

        except HTTPException:
            self.db.rollback()
            raise

        except Exception:
            self.db.rollback()

            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to save payment information.",
            )


        # =====================================================
        # 13. RETURN PAYMENT INITIATION
        # =====================================================

        return self._build_payment_initiation_response(
            payment,
            client_secret=provider_result.client_secret,
            approval_url=provider_result.approval_url,
        )

    def capture_paypal_payment(
    self,
    *,
    paypal_order_id: str,
    student_id: str,
    ) -> dict:
        """
        Capture an approved PayPal order.

        The PayPal order must already belong to the student's
        local Payment record.
        """

        # =====================================================
        # 1. FIND LOCAL PAYMENT
        # =====================================================

        payment = self.repository.get_payment_by_provider_order_id(
            provider=PaymentProvider.PAYPAL,
            provider_order_id=paypal_order_id,
            for_update=True,
        )

        if not payment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="PayPal payment not found.",
            )

        # =====================================================
        # 2. VERIFY STUDENT OWNS THE PAYMENT
        # =====================================================

        if payment.order.student_id != student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to capture this payment.",
            )

        # =====================================================
        # 3. CHECK LOCAL PAYMENT STATUS
        # =====================================================

        if payment.status == PaymentStatus.SUCCESS:
            return {
                "message": "Payment has already succeeded.",
                "payment_id": payment.id,
                "transaction_id": payment.transaction_id,
                "status": payment.status,
            }

        # =====================================================
        # 4. GET CURRENT PAYPAL ORDER STATUS
        # =====================================================

        try:
            paypal_order = self.paypal_provider.get_order(
                paypal_order_id=paypal_order_id
            )

        except PayPalProviderError:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to retrieve PayPal order.",
            )

        paypal_status = paypal_order.get("status")

        # =====================================================
        # 5. ALREADY CAPTURED
        # =====================================================

        if paypal_status == "COMPLETED":
            return {
                "message": "PayPal order is already completed.",
                "paypal_order_id": paypal_order_id,
                "status": "COMPLETED",
            }

        # =====================================================
        # 6. BUYER MUST HAVE APPROVED THE ORDER
        # =====================================================

        if paypal_status != "APPROVED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"PayPal order cannot be captured "
                    f"in status {paypal_status}"
                ),
            )

        # =====================================================
        # 7. CAPTURE PAYPAL ORDER
        # =====================================================

        try:
            capture_result = self.paypal_provider.capture_order(
                paypal_order_id=paypal_order_id,
                idempotency_key=self.generate_idempotency_key(),
            )

        except PayPalProviderError:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to capture PayPal payment.",
            )

        # =====================================================
        # 8. RETURN CAPTURE RESULT
        # =====================================================

        return {
            "message": "PayPal payment capture requested.",
            "paypal_order_id": paypal_order_id,
            "status": capture_result.get("status"),
            "capture_result": capture_result,
        }    

    # =========================================================
    # MARK PROVIDER FAILURE / UNKNOWN
    # =========================================================

    def _mark_provider_failure(
        self,
        *,
        payment_id: str,
        attempt_id: str,
    ) -> None:
        """
        Mark payment and attempt as UNKNOWN when the
        provider result cannot be determined.

        We intentionally do NOT mark the payment FAILED.

        Example:

            Request sent to Stripe
                    ↓
            Stripe creates PaymentIntent
                    ↓
            Network timeout
                    ↓
            Our application doesn't know the result

        Therefore:

            UNKNOWN

        The webhook/reconciliation process can later
        determine the actual provider status.
        """

        try:

            self.db.rollback()

            payment = (
                self.repository
                .get_payment_by_id(
                    payment_id,
                    for_update=True,
                )
            )

            attempt = (
                self.repository
                .get_payment_attempt_by_id(
                    attempt_id,
                )
            )

            if payment:

                self.repository.update_payment(
                    payment,
                    status=PaymentStatus.UNKNOWN,
                    failure_reason=(
                        "Unable to determine payment "
                        "provider status"
                    ),
                )

            if attempt:

                self.repository.update_payment_attempt(
                    attempt,
                    status=PaymentAttemptStatus.UNKNOWN,
                    failure_reason=(
                        "Unable to determine payment "
                        "provider status"
                    ),
                )

            self.db.commit()

        except Exception:

            self.db.rollback()

            # Never hide the original provider exception.
            pass

    def get_payment(
    self,
    *,
    payment_id: str,
    student_id: str,
    ) -> PaymentResponse:

        payment = self.repository.get_payment_with_order(
            payment_id
        )

        if not payment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Payment not found.",
            )

        if payment.order.student_id != student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to view this payment.",
            )

        if (
            payment.provider == PaymentProvider.STRIPE
            and payment.status in (PaymentStatus.CREATED, PaymentStatus.PENDING)
            and payment.provider_order_id
        ):
            self._reconcile_stripe_success(payment)
            self.db.refresh(payment)

        if payment.status == PaymentStatus.SUCCESS and payment.invoice is None:
            self._ensure_invoice(payment)
            self.db.refresh(payment)

        return self._build_payment_response(payment)

    def _ensure_invoice(self, payment: Payment) -> None:
        """
        Backfill the invoice for a successful payment that has none — e.g. the
        settling run stopped after course activation (which commits on its own)
        but before the invoice. Generation is idempotent per payment.
        """
        from app.api.payment_webhook_router import (
            generate_invoice_for_successful_payment,
        )

        try:
            generate_invoice_for_successful_payment(
                payment=payment,
                order=payment.order,
                db=self.db,
                source="PAYMENT_STATUS_CHECK",
            )
            self.db.commit()
        except Exception:
            # The payment itself is settled; a missing invoice must not turn
            # the success response into an error.
            self.db.rollback()

    def _reconcile_stripe_success(self, payment: Payment) -> None:
        """
        Fallback for a missed or delayed Stripe webhook: if Stripe already
        reports the PaymentIntent as succeeded, settle it here through the
        webhook's own success handler (payment, order, course access, invoice).
        That handler locks the payment row and is a no-op once SUCCESS, so a
        webhook arriving later is harmless.
        """
        # Imported here: the webhook router imports this service's module tree.
        from app.api.payment_webhook_router import (
            process_payment_intent_succeeded,
        )

        try:
            payment_intent = self.stripe_provider.retrieve_payment_intent(
                payment.provider_order_id
            )
        except Exception:
            # Stripe unreachable — keep reporting the stored status.
            return

        if payment_intent.status != "succeeded":
            return

        try:
            process_payment_intent_succeeded(
                event={"data": {"object": payment_intent.to_dict()}},
                db=self.db,
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def _build_payment_response(
    self,
    payment: Payment,
    ):
        return PaymentResponse(
            payment_id=payment.id,
            transaction_id=payment.transaction_id,
            order_id=payment.order_id,
            course_name=payment.order.course.title,
            provider=payment.provider,
            provider_order_id=payment.provider_order_id,
            provider_payment_id=payment.provider_payment_id,
            amount=payment.amount,
            currency=payment.currency,
            payment_method=payment.payment_method,
            status=payment.status,
            paid_at=payment.paid_at,
            failure_reason=payment.failure_reason,
            invoice_id=payment.invoice.id if payment.invoice else None,
            invoice_number=(
                payment.invoice.invoice_number if payment.invoice else None
            ),
        )

    def _build_payment_initiation_response(
    self,
    payment: Payment,
    client_secret: str | None = None,
    approval_url: str | None = None,
    ):
        return PaymentInitiationResponse(
            payment_id=payment.id,
            transaction_id=payment.transaction_id,
            order_id=payment.order_id,
            provider=payment.provider,
            payment_method=payment.payment_method,
            amount=payment.amount,
            currency=payment.currency,
            status=payment.status,
            client_secret=client_secret,
            approval_url=approval_url,
            provider_order_id=payment.provider_order_id,
        )

    def get_payment_history(
    self,
    *,
    student_id: str,
    search: str | None = None,
    status_filter: PaymentStatus | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    page: int = 1,
    page_size: int = 10,
    ) -> PaymentHistoryResponse:

        if page < 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Page must be greater than or equal to 1.",
            )

        if page_size < 1 or page_size > 100:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Page size must be between 1 and 100.",
            )

        if start_date and end_date and start_date > end_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Start date cannot be after end date.",
            )

        payments, total = self.repository.get_payment_history(
            student_id=student_id,
            search=search,
            status=status_filter,
            start_date=start_date,
            end_date=end_date,
            page=page,
            page_size=page_size,
        )

        items = []

        for payment in payments:
            order = payment.order
            course = order.course

            payment_date = payment.paid_at or payment.created_at

            expiry_date = (
                payment.entitlement.access_expires_at
                if payment.entitlement
                else None
            )

            instructor_name = None

            if course.instructor and course.instructor.user:
                instructor_name = course.instructor.user.full_name
                        
            items.append(
                PaymentHistoryItem(
                    payment_id=payment.id,
                    transaction_id=payment.transaction_id,
                    course_name=course.title,
                    instructor= instructor_name,
                    expiry_date= expiry_date,
                    payment_date=payment_date,
                    amount=payment.amount,
                    currency=payment.currency,
                    payment_method=payment.payment_method,
                    provider=payment.provider,
                    status=payment.status,
                )
            )

        # Totals are per student, not per payment: compute once, after the loop,
        # so a student with no payments gets zeros instead of an UnboundLocalError.
        total_spent = self.repository.get_total_spent(
            student_id=student_id,
        )

        active_courses_count = self.repository.get_active_courses_count(
            student_id=student_id,
        )

        total_pages = math.ceil(total / page_size) if total else 0

        return PaymentHistoryResponse(
            total_spent=total_spent,
            active_courses_count=active_courses_count,
            certifications_earned_count=0,
            items=items,
            page=page,
            page_size=page_size,
            total=total,
            total_pages=total_pages,
        )

    def get_payment_details(
    self,
    *,
    payment_id: str,
    student_id: str,
    ) -> PaymentDetailsResponse:

        payment = self.repository.get_payment_details(
            payment_id
        )

        if not payment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Payment not found.",
            )

        # ---------------------------------------------------------
        # Authorization
        # ---------------------------------------------------------

        order = payment.order

        if order.student_id != student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to view this payment.",
            )

        course = order.course

        # ---------------------------------------------------------
        # Instructor
        # ---------------------------------------------------------

        instructor_name = None

        if course.instructor and course.instructor.user:
            instructor_name = course.instructor.user.full_name

        # ---------------------------------------------------------
        # Billing details
        # ---------------------------------------------------------

        billing_details = None

        invoice = payment.invoice

        if invoice and invoice.billing_details:

            billing = invoice.billing_details

            address_data = billing.get("address")

            billing_address = None

            if address_data:
                billing_address = BillingAddressResponse(
                    address_line_1=address_data.get(
                        "address_line_1"
                    ),
                    address_line_2=address_data.get(
                        "address_line_2"
                    ),
                    city=address_data.get("city"),
                    state=address_data.get("state"),
                    postal_code=address_data.get(
                        "postal_code"
                    ),
                    country=address_data.get("country"),
                )

            billing_details = BillingDetailsResponse(
                student_name=billing.get("full_name"),
                email=billing.get("email"),
                phone=billing.get("phone_number"),
                billing_address=billing_address,
            )

        # ---------------------------------------------------------
        # Invoice
        # ---------------------------------------------------------

        invoice_id = None
        invoice_number = None
        invoice_download_url = None

        if invoice:
            invoice_id = invoice.id
            invoice_number = invoice.invoice_number
            invoice_download_url = invoice.document_url

        # ---------------------------------------------------------
        # Response
        # ---------------------------------------------------------

        return PaymentDetailsResponse(
            payment_id=payment.id,

            transaction_id=payment.transaction_id,
            payment_date=payment.paid_at or payment.created_at,
            payment_status=payment.status.value,
            payment_method=(
                payment.payment_method.value
                if payment.payment_method
                else None
            ),

            course=CoursePaymentDetailsResponse(
                course_name=course.title,
                instructor=instructor_name,
                course_price=order.price,
                taxes_charges=order.tax_amount,
                total_amount_paid=payment.amount,
            ),

            billing_details=billing_details,

            invoice_id=invoice_id,
            invoice_number=invoice_number,
            invoice_download_url=invoice_download_url,
        )