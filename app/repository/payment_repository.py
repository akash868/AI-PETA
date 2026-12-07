from datetime import date, datetime, time

from sqlalchemy import or_, select, func
from sqlalchemy.orm import Session, selectinload, joinedload

from app.models.course_model import Course
from app.models.order_model import Order
from app.models.payment_model import Payment, PaymentProvider, PaymentStatus
from app.models.payment_attempt_model import PaymentAttempt, PaymentAttemptStatus
from app.models.student_course_assessment_model import EnrollmentStatus, StudentCourseAssessment
from app.models.student_profile_model import StudentProfile
from app.models.teacher_profile_model import TeacherProfile


class PaymentRepository:

    def __init__(self, db: Session):
        self.db = db

    def get_order_by_id(
        self,
        order_id: str,
        *,
        for_update: bool = False,
    ) -> Order | None:

        query = select(Order).where(
            Order.id == order_id
        ).options(
            joinedload(Order.student_profile)
            .joinedload(StudentProfile.user)
        )

        if for_update:
            query = query.with_for_update()

        result = self.db.execute(query)

        return result.scalar_one_or_none()

    def get_payment_by_id(
    self,
    payment_id: str,
    *,
    for_update: bool = False,
    ) -> Payment | None:

        query = select(Payment).where(
            Payment.id == payment_id
        )

        if for_update:
            query = query.with_for_update()

        result = self.db.execute(query)

        return result.scalar_one_or_none()

    def get_payment_by_order_and_provider(
    self,
    *,
    order_id: str,
    provider: PaymentProvider,
    for_update: bool = False,
    ) -> Payment | None:

        query = select(Payment).where(
            Payment.order_id == order_id,
            Payment.provider == provider,
        )

        if for_update:
            query = query.with_for_update()

        result = self.db.execute(query)

        return result.scalar_one_or_none()

    def create_payment(
        self,
        *,
        order_id: str,
        provider: PaymentProvider,
        transaction_id: str,
        amount: float,
        currency: str,
        payment_method,
    ) -> Payment:

        payment = Payment(
            order_id=order_id,
            provider=provider,
            transaction_id=transaction_id,
            amount=amount,
            currency=currency,
            payment_method=payment_method,
        )

        self.db.add(payment)
        self.db.flush()

        return payment

    def get_next_attempt_number(
        self,
        order_id: str,
    ) -> int:

        result = self.db.execute(
            select(
                func.max(
                    PaymentAttempt.attempt_number
                )
            ).where(
                PaymentAttempt.order_id == order_id
            )
        )

        max_attempt = result.scalar_one()

        return (max_attempt or 0) + 1

    def create_payment_attempt(
        self,
        *,
        order_id: str,
        payment_id: str | None,
        provider: PaymentProvider,
        attempt_number: int,
        idempotency_key: str,
    ) -> PaymentAttempt:

        attempt = PaymentAttempt(
            order_id=order_id,
            payment_id=payment_id,
            provider=provider,
            attempt_number=attempt_number,
            status=PaymentAttemptStatus.CREATED,
            idempotency_key=idempotency_key,
        )

        self.db.add(attempt)
        self.db.flush()

        return attempt

    def update_payment(
        self,
        payment: Payment,
        **values,
    ) -> Payment:

        for field, value in values.items():
            setattr(payment, field, value)

        self.db.flush()

        return payment

    def update_payment_attempt(
        self,
        attempt: PaymentAttempt,
        **values,
    ) -> PaymentAttempt:

        for field, value in values.items():
            setattr(attempt, field, value)

        self.db.flush()

        return attempt

    def get_payment_attempt_by_id(
    self,
    attempt_id: str,
    *,
    for_update: bool = False,
    ) -> PaymentAttempt | None:

        query = select(PaymentAttempt).where(
            PaymentAttempt.id == attempt_id
        )

        if for_update:
            query = query.with_for_update()

        result = self.db.execute(query)

        return result.scalar_one_or_none()

    def get_latest_payment_attempt(
    self,
    payment_id: str,
    *,
    for_update: bool = False,
    ) -> PaymentAttempt | None:

        query = (
            select(PaymentAttempt)
            .where(
                PaymentAttempt.payment_id == payment_id
            )
            .order_by(
                PaymentAttempt.attempt_number.desc()
            )
            .limit(1)
        )

        if for_update:
            query = query.with_for_update()

        result = self.db.execute(query)

        return result.scalar_one_or_none()

    def get_payment_by_provider_order_id(
    self,
    *,
    provider: PaymentProvider,
    provider_order_id: str,
    for_update: bool = False,
    ) -> Payment | None:

        query = select(Payment).where(
            Payment.provider == provider,
            Payment.provider_order_id == provider_order_id,
        )

        if for_update:
            query = query.with_for_update()

        result = self.db.execute(query)

        return result.scalar_one_or_none()

    def get_payment_with_order(
    self,
    payment_id: str,
    ) -> Payment | None:

        result = self.db.execute(
            select(Payment)
            .where(Payment.id == payment_id)
            .options(
                selectinload(Payment.order)
            )
        )

        return result.scalar_one_or_none()

    def get_payment_history(
        self,
        *,
        student_id: str,
        search: str | None = None,
        status: PaymentStatus | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        page: int = 1,
        page_size: int = 10,
    ) -> tuple[list[Payment], int]:

        query = (
            select(Payment)
            .join(Order, Payment.order_id == Order.id)
            .join(Course, Order.course_id == Course.id)
            .where(Order.student_id == student_id)
        )

        # Search by course name or transaction ID
        if search:
            search_pattern = f"%{search}%"

            query = query.where(
                or_(
                    Course.title.ilike(search_pattern),
                    Payment.transaction_id.ilike(search_pattern),
                )
            )

        # Filter by payment status
        if status:
            query = query.where(Payment.status == status)

        # Filter from date
        if start_date:
            start_datetime = datetime.combine(start_date, time.min)
            query = query.where(Payment.created_at >= start_datetime)

        # Filter until date
        if end_date:
            end_datetime = datetime.combine(end_date, time.max)
            query = query.where(Payment.created_at <= end_datetime)

        # Count total records before pagination
        count_query = select(func.count()).select_from(
            query.order_by(None).subquery()
        )

        total = self.db.execute(count_query).scalar_one()

        # Pagination
        offset = (page - 1) * page_size

        query = (
            query
             .options(
              joinedload(Payment.entitlement),
              joinedload(Payment.order)
                .joinedload(Order.course)
                .joinedload(Course.instructor)
                .joinedload(TeacherProfile.user),
              )
            .order_by(Payment.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )

        result = self.db.execute(query)

        payments = result.unique().scalars().all()

        return payments, total    

    def get_payment_details(
    self,
    payment_id: str,
    ) -> Payment | None:

        result = self.db.execute(
            select(Payment)
            .where(Payment.id == payment_id)
            .options(
                # Payment -> Order
                selectinload(Payment.order)
                .selectinload(Order.course)
                .selectinload(Course.instructor)
                .selectinload(TeacherProfile.user),

                # Payment -> Order -> Student -> User
                selectinload(Payment.order)
                .selectinload(Order.student_profile)
                .selectinload(StudentProfile.user),

                # Payment -> Invoice
                selectinload(Payment.invoice),
            )
        )

        return result.scalar_one_or_none()

    def get_total_spent(
    self,
    *,
    student_id: str,
    ):
        total_spent = self.db.execute(
            select(
                func.coalesce(
                    func.sum(Payment.amount),
                    0,
                )
            )
            .join(
                Order,
                Payment.order_id == Order.id,
            )
            .where(
                Order.student_id == student_id,
                Payment.status == PaymentStatus.SUCCESS,
            )
        ).scalar_one()

        return total_spent

    def get_active_courses_count(
    self,
    *,
    student_id: str,
    ) -> int:

        count = self.db.execute(
            select(
                func.count(
                    func.distinct(
                        StudentCourseAssessment.course_id
                    )
                )
            )
            .where(
                StudentCourseAssessment.student_profile_id == student_id,
                StudentCourseAssessment.enrollment_status
                == EnrollmentStatus.ACTIVE,
            )
        ).scalar_one()

        return count