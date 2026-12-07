from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx

from app.core.config import settings
from app.services.payment.providers.payment_provider_result import (
    PaymentProviderResult,
)


class PayPalProviderError(Exception):
    """Base exception for PayPal provider errors."""


class PayPalAuthenticationError(PayPalProviderError):
    """Raised when PayPal OAuth authentication fails."""


class PayPalAPIError(PayPalProviderError):
    """Raised when a PayPal API request fails."""


class PayPalProvider:

    def __init__(self):
        self.base_url = settings.PAYPAL_BASE_URL.rstrip("/")
        self.client_id = settings.PAYPAL_CLIENT_ID
        self.client_secret = settings.PAYPAL_CLIENT_SECRET

        self._access_token: str | None = None
        self._token_expires_at: datetime | None = None

    # =========================================================
    # OAUTH
    # =========================================================

    def _get_access_token(self) -> str:

        now = datetime.now(timezone.utc)

        # Reuse cached token while it is still valid.
        if (
            self._access_token
            and self._token_expires_at
            and now < self._token_expires_at
        ):
            return self._access_token

        try:
            with httpx.Client(
                timeout=httpx.Timeout(10.0)
            ) as client:

                response = client.post(
                    f"{self.base_url}/v1/oauth2/token",
                    auth=(
                        self.client_id,
                        self.client_secret,
                    ),
                    headers={
                        "Accept": "application/json",
                        "Accept-Language": "en_US",
                    },
                    data={
                        "grant_type": "client_credentials",
                    },
                )

                print("PayPal URL:", self.base_url)
                print("PayPal status:", response.status_code)

        except httpx.RequestError as exc:
            raise PayPalAPIError(
                "Unable to connect to PayPal"
            ) from exc

        if response.status_code == 401:
            raise PayPalAuthenticationError(
                "Failed to authenticate with PayPal"
            )

        if response.status_code != 200:
            raise PayPalAuthenticationError(
                "Failed to authenticate with PayPal"
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise PayPalAuthenticationError(
                "Invalid response from PayPal authentication"
            ) from exc

        access_token = data.get("access_token")
        expires_in = data.get("expires_in")

        if not access_token:
            raise PayPalAuthenticationError(
                "PayPal access token was not returned"
            )

        if not expires_in:
            raise PayPalAuthenticationError(
                "PayPal token expiry was not returned"
            )

        try:
            expires_in_seconds = max(
                int(expires_in) - 60,
                1,
            )
        except (TypeError, ValueError) as exc:
            raise PayPalAuthenticationError(
                "Invalid PayPal token expiry"
            ) from exc

        self._access_token = access_token

        self._token_expires_at = (
            now
            + timedelta(
                seconds=expires_in_seconds
            )
        )

        return self._access_token

    # =========================================================
    # HELPERS
    # =========================================================

    @staticmethod
    def _format_amount(
        amount: Decimal,
    ) -> str:
        return f"{Decimal(str(amount)):.2f}"

    def _get_headers(
        self,
        *,
        idempotency_key: str | None = None,
    ) -> dict[str, str]:

        headers = {
            "Authorization": (
                f"Bearer {self._get_access_token()}"
            ),
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

        if idempotency_key:
            headers["PayPal-Request-Id"] = (
                idempotency_key
            )

        return headers

    # =========================================================
    # CREATE PAYPAL WALLET ORDER
    # =========================================================

    def create_wallet_order(
        self,
        *,
        amount: Decimal,
        currency: str,
        idempotency_key: str,
        order_id: str,
        transaction_id: str,
    ) -> PaymentProviderResult:

        payload = {
            "intent": "CAPTURE",
            "purchase_units": [
                {
                    "reference_id": order_id,
                    "custom_id": transaction_id,
                    "amount": {
                        "currency_code": currency.upper(),
                        "value": self._format_amount(
                            amount
                        ),
                    },
                }
            ],
            "payment_source": {
                "paypal": {
                    "experience_context": {
                        "user_action": "PAY_NOW",
                        "return_url": "http://localhost:3000/payment/paypal/success",
                        "cancel_url": "http://localhost:3000/payment/paypal/cancel",
                    }
                }
            },
        }

        headers = self._get_headers(
            idempotency_key=idempotency_key
        )

        headers["Prefer"] = "return=representation"

        try:
            with httpx.Client(
                timeout=httpx.Timeout(10.0)
            ) as client:

                response = client.post(
                    f"{self.base_url}/v2/checkout/orders",
                    headers=headers,
                    json=payload,
                )

                print("PayPal create order status:", response.status_code)

        except httpx.RequestError as exc:
            raise PayPalAPIError(
                "Unable to connect to PayPal"
            ) from exc

        if response.status_code == 401:
            self._clear_access_token()

            raise PayPalAuthenticationError(
                "PayPal authentication expired"
            )

        if response.status_code not in (200, 201):
            raise PayPalAPIError(
                "Failed to create PayPal wallet order"
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise PayPalAPIError(
                "Invalid response from PayPal"
            ) from exc

        provider_order_id = data.get("id")

        if not provider_order_id:
            raise PayPalAPIError(
                "PayPal did not return an order ID"
            )

        approval_url = next(
            (
                link["href"]
                for link in data.get("links", [])
                if link.get("rel") == "payer-action"
            ),
            None,
        )

        return PaymentProviderResult(
            provider_order_id=provider_order_id,
            provider_payment_id=None,
            approval_url=approval_url,
        )

    # =========================================================
    # GET PAYPAL ORDER
    # =========================================================

    def get_order(
        self,
        *,
        paypal_order_id: str,
    ) -> dict:

        headers = self._get_headers()

        try:
            with httpx.Client(
                timeout=httpx.Timeout(10.0)
            ) as client:

                response = client.get(
                    f"{self.base_url}/v2/checkout/orders/"
                    f"{paypal_order_id}",
                    headers=headers,
                )

        except httpx.RequestError as exc:
            raise PayPalAPIError(
                "Unable to connect to PayPal"
            ) from exc

        if response.status_code == 401:
            self._clear_access_token()

            raise PayPalAuthenticationError(
                "PayPal authentication expired"
            )

        if response.status_code != 200:
            raise PayPalAPIError(
                "Failed to retrieve PayPal order"
            )

        try:
            return response.json()
        except ValueError as exc:
            raise PayPalAPIError(
                "Invalid response from PayPal"
            ) from exc

    # =========================================================
    # CAPTURE PAYPAL ORDER
    # =========================================================

    def capture_order(
        self,
        *,
        paypal_order_id: str,
        idempotency_key: str,
    ) -> dict:

        headers = self._get_headers(
            idempotency_key=idempotency_key
        )

        headers["Prefer"] = "return=representation"

        try:
            with httpx.Client(
                timeout=httpx.Timeout(10.0)
            ) as client:

                response = client.post(
                    f"{self.base_url}/v2/checkout/orders/"
                    f"{paypal_order_id}/capture",
                    headers=headers,
                    json={},
                )

        except httpx.RequestError as exc:
            raise PayPalAPIError(
                "Unable to connect to PayPal"
            ) from exc

        if response.status_code == 401:
            self._clear_access_token()

            raise PayPalAuthenticationError(
                "PayPal authentication expired"
            )

        if response.status_code not in (200, 201):
            raise PayPalAPIError(
                "Failed to capture PayPal wallet order"
            )

        try:
            return response.json()
        except ValueError as exc:
            raise PayPalAPIError(
                "Invalid response from PayPal"
            ) from exc

    # =========================================================
    # CLEAR CACHED TOKEN
    # =========================================================

    def _clear_access_token(self) -> None:
        self._access_token = None
        self._token_expires_at = None

    def verify_webhook(
    self,
    *,
    transmission_id: str,
    transmission_time: str,
    transmission_sig: str,
    cert_url: str,
    auth_algo: str,
    webhook_event: dict,
    ) -> bool:
        """
        Verify that a PayPal webhook was actually sent by PayPal.
        """

        payload = {
            "auth_algo": auth_algo,
            "cert_url": cert_url,
            "transmission_id": transmission_id,
            "transmission_sig": transmission_sig,
            "transmission_time": transmission_time,
            "webhook_id": settings.PAYPAL_WEBHOOK_ID,
            "webhook_event": webhook_event,
        }

        try:
            with httpx.Client(
                timeout=httpx.Timeout(10.0)
            ) as client:

                response = client.post(
                    f"{self.base_url}/v1/notifications/verify-webhook-signature",
                    headers=self._get_headers(),
                    json=payload,
                )

        except httpx.RequestError as exc:
            raise PayPalAPIError(
                "PayPal webhook verification request failed"
            ) from exc

        if response.status_code == 401:
            self._clear_access_token()

            raise PayPalAuthenticationError(
                "PayPal authentication expired"
            )

        if response.status_code != 200:
            raise PayPalAPIError(
                "Failed to verify PayPal webhook"
            )

        try:
            result = response.json()
        except ValueError as exc:
            raise PayPalAPIError(
                "Invalid response from PayPal webhook verification"
            ) from exc

        return result.get("verification_status") == "SUCCESS"    