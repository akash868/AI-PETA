import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.payment_event_model import (
    PaymentEvent,
    PaymentEventStatus,
)
from app.models.payment_model import PaymentProvider


class PaymentEventRepository:

    def __init__(self, db: Session):
        self.db = db

    def get_by_provider_event_id(
        self,
        *,
        provider: PaymentProvider,
        provider_event_id: str,
    ) -> PaymentEvent | None:

        result = self.db.execute(
            select(PaymentEvent).where(
                PaymentEvent.provider == provider,
                PaymentEvent.provider_event_id == provider_event_id,
            )
        )

        return result.scalar_one_or_none()

    def create(
        self,
        *,
        provider: PaymentProvider,
        provider_event_id: str,
        event_type: str,
        payload: dict,
    ) -> PaymentEvent:

        event = PaymentEvent(
            provider=provider,
            provider_event_id=provider_event_id,
            event_type=event_type,
            payload=json.dumps(payload),
            processing_status=PaymentEventStatus.RECEIVED,
        )

        self.db.add(event)
        self.db.flush()

        return event