from decimal import Decimal, ROUND_HALF_UP

import stripe

from app.core.config import settings
from app.models.payment_model import PaymentMethod
from app.services.payment.providers.payment_provider_result import (
    PaymentProviderResult,
)

class StripeProviderError(Exception):
    """Base exception for Stripe provider errors."""


class StripeProvider:

    def __init__(self):
        self.client = stripe.StripeClient(
            settings.STRIPE_SECRET_KEY
        )

    # =========================================================
    # AMOUNT CONVERSION
    # =========================================================

    @staticmethod
    def to_minor_units(
        amount: Decimal,
    ) -> int:
        """
        Convert a 2-decimal currency amount into the
        smallest currency unit used by Stripe.

        Example:
            999.00 INR -> 99900
        """

        return int(
            (
                Decimal(str(amount))
                * Decimal("100")
            ).quantize(
                Decimal("1"),
                rounding=ROUND_HALF_UP,
            )
        )

    # =========================================================
    # PAYMENT METHOD MAPPING
    # =========================================================

    @staticmethod
    def _get_payment_method_type(
        payment_method: PaymentMethod,
    ) -> str:
        """
        Map our application payment method to
        the corresponding Stripe payment method.
        """

        mapping = {
            PaymentMethod.CARD: "card",
            PaymentMethod.UPI: "upi",
        }

        try:
            return mapping[payment_method]
        except KeyError:
            raise ValueError(
                f"Unsupported Stripe payment method: "
                f"{payment_method}"
            )

    # =========================================================
    # CREATE PAYMENT INTENT
    # =========================================================

    def create_payment_intent(
        self,
        *,
        amount: Decimal,
        currency: str,
        payment_method: PaymentMethod,
        idempotency_key: str,
        metadata: dict[str, str],
    ) -> PaymentProviderResult:

        stripe_payment_method = (
            self._get_payment_method_type(
                payment_method
            )
        )
        try:
            payment_intent = (
                self.client.v1.payment_intents.create(
                    params={
                        "amount": self.to_minor_units(
                            amount
                        ),

                        "currency": currency.lower(),

                        "payment_method_types": [
                            stripe_payment_method
                        ],

                        "metadata": metadata,
                    },

                    options={
                        "idempotency_key": idempotency_key,
                    },
                )
            )
        except stripe.StripeError as exc:
            raise StripeProviderError(
                "Failed to create Stripe payment"
            ) from exc

        return PaymentProviderResult(
            provider_order_id=payment_intent.id,
            provider_payment_id=None,
            client_secret=payment_intent.client_secret,
        )

    # =========================================================
    # RETRIEVE PAYMENT INTENT
    # =========================================================

    def retrieve_payment_intent(
        self,
        payment_intent_id: str,
    ):
        return (
            self.client.v1.payment_intents.retrieve(
                payment_intent_id
            )
        )

    # =========================================================
    # VERIFY WEBHOOK
    # =========================================================

    @staticmethod
    def verify_webhook(
        *,
        payload: bytes,
        signature: str,
    ):
        return stripe.Webhook.construct_event(
            payload,
            signature,
            settings.STRIPE_WEBHOOK_SECRET,
        )

    def cancel_payment_intent(
    self,
    payment_intent_id: str,
    cancellation_reason: str = "abandoned",
    ):
        try:
            return self.client.v1.payment_intents.cancel(
                payment_intent_id,
                params={
                    "cancellation_reason": cancellation_reason,
                },
            )
        except stripe.StripeError as exc:
            raise StripeProviderError(
                "Failed to cancel Stripe payment"
            ) from exc