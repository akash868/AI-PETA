"""Read-only payment endpoints must not need a gateway key; write paths still get providers."""
from app.core.database import SessionLocal
from app.services.payment.payment_service import PaymentService
from app.services.payment.providers import stripe_provider as sp_mod


def test_construction_without_keys():
    # Constructing the service must not touch Stripe/PayPal at all.
    svc = PaymentService(SessionLocal())
    assert svc._stripe_provider is None
    assert svc._paypal_provider is None


def test_provider_built_on_first_use_and_cached():
    svc = PaymentService(SessionLocal())
    built = []

    class _Fake:
        def __init__(self):
            built.append(1)

    original = sp_mod.StripeProvider
    import app.services.payment.payment_service as ps
    ps.StripeProvider = _Fake
    try:
        first = svc.stripe_provider
        second = svc.stripe_provider
        assert first is second, "provider must be cached, not rebuilt per access"
        assert len(built) == 1
    finally:
        ps.StripeProvider = original
        sp_mod.StripeProvider = original


if __name__ == "__main__":
    test_construction_without_keys()
    test_provider_built_on_first_use_and_cached()
    print("OK")
