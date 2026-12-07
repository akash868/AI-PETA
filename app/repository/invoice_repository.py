from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.address_model import Address, AddressType
from app.models.course_model import Course
from app.models.invoice_model import Invoice
from app.models.invoice_sequence_model import InvoiceSequence
from app.models.order_model import Order
from app.models.payment_audit_log_model import PaymentAuditLog
from app.models.teacher_profile_model import TeacherProfile


# Invoice numbers come out as INV-000001, INV-000002, ...
DEFAULT_INVOICE_PREFIX = "INV-"


class InvoiceRepository:

    def __init__(self, db: Session):
        self.db = db

    # =========================================================
    # INVOICE
    # =========================================================

    def get_by_payment_id(
        self,
        payment_id: str,
    ) -> Invoice | None:

        result = self.db.execute(
            select(Invoice)
            .where(Invoice.payment_id == payment_id)
        )

        return result.scalar_one_or_none()

    def create_invoice(
        self,
        *,
        invoice_number: str,
        order_id: str,
        payment_id: str,
        student_id: str,
        course_id: str,
        amount: Decimal,
        currency: str,
        tax: Decimal | None,
        discount: Decimal | None,
        billing_details: dict | None,
        issued_at: datetime,
    ) -> Invoice:

        invoice = Invoice(
            invoice_number=invoice_number,
            order_id=order_id,
            payment_id=payment_id,
            student_id=student_id,
            course_id=course_id,
            amount=amount,
            currency=currency,
            tax=tax,
            discount=discount,
            billing_details=billing_details,
            issued_at=issued_at,
        )

        self.db.add(invoice)
        self.db.flush()

        return invoice

    # =========================================================
    # INVOICE SEQUENCE
    # =========================================================

    def get_sequence_for_update(
        self,
        sequence_name: str,
    ) -> InvoiceSequence | None:

        query = (
            select(InvoiceSequence)
            .where(
                InvoiceSequence.sequence_name == sequence_name
            )
            .with_for_update()
        )

        sequence = self.db.execute(query).scalar_one_or_none()
        if sequence is not None:
            return sequence

        # No row seeded yet — create it on first use. The savepoint keeps a
        # concurrent creator's unique-constraint win from aborting the
        # caller's transaction; either way the row exists afterwards.
        try:
            with self.db.begin_nested():
                self.db.add(
                    InvoiceSequence(
                        sequence_name=sequence_name,
                        prefix=DEFAULT_INVOICE_PREFIX,
                        current_number=0,
                    )
                )
        except IntegrityError:
            pass

        return self.db.execute(query).scalar_one_or_none()

    # =========================================================
    # PAYMENT AUDIT LOG
    # =========================================================

    def create_audit_log(
        self,
        *,
        entity_type: str,
        entity_id: str,
        action: str,
        old_status: str | None,
        new_status: str | None,
        actor: str,
        source: str,
        details: dict | None,
        timestamp: datetime,
    ) -> PaymentAuditLog:

        audit_log = PaymentAuditLog(
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            old_status=old_status,
            new_status=new_status,
            actor=actor,
            source=source,
            details=details,
            timestamp=timestamp,
        )

        self.db.add(audit_log)
        self.db.flush()

        return audit_log

    def get_default_billing_address(
    self,
    user_id: str,
    ) -> Address | None:

        result = self.db.execute(
            select(Address)
            .where(
                Address.user_id == user_id,
                Address.address_type == AddressType.BILLING,
                Address.is_default.is_(True),
            )
            .options(
                joinedload(Address.country)
            )
            .limit(1)
        )

        return result.scalar_one_or_none()

    def get_latest_billing_address(
    self,
    user_id: str,
    ) -> Address | None:

        result = self.db.execute(
            select(Address)
            .where(
                Address.user_id == user_id,
                Address.address_type == AddressType.BILLING,
            )
            .options(
                joinedload(Address.country)
            )
            .order_by(Address.created_at.desc())
            .limit(1)
        )

        return result.scalar_one_or_none()

    def get_invoice_details(
        self,
        invoice_id: str,
    ) -> Invoice | None:

        result = self.db.execute(
            select(Invoice)
            .where(Invoice.id == invoice_id)
            .options(
                # Invoice -> Payment
                selectinload(Invoice.payment),

                # Invoice -> Order -> Course
                selectinload(Invoice.order)
                .selectinload(Order.course)
                .selectinload(Course.instructor)
                .selectinload(TeacherProfile.user),
            )
        )

        return result.scalar_one_or_none()