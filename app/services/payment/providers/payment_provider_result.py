from dataclasses import dataclass


@dataclass
class PaymentProviderResult:
    provider_order_id: str
    provider_payment_id: str | None = None
    client_secret: str | None = None
    approval_url: str | None = None