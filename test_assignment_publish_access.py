from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.database import Base
from app.models.assignment_model import Assignment, AssignmentStatus
from app.models.assignment_recipient_model import AssignmentRecipient
from app.models.course_category_model import CourseCategory
from app.models.course_model import Course, CourseDifficulty, CourseStatus
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.order_model import Order, OrderStatus
from app.models.payment_model import Payment, PaymentProvider, PaymentStatus
from app.models.student_course_assessment_model import (
    EnrollmentStatus,
    StudentCourseAssessment,
)
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User
from app.schemas.assignment_schema import AssignmentStatusUpdateRequest
from app.services import assignment_service


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def _create_assignment_setup(db_session):
    now = datetime.utcnow()
    teacher = User(
        id="teacher-user-1",
        full_name="Teacher One",
        email="teacher@example.com",
        password_hash="hash",
    )
    student_user = User(
        id="student-user-1",
        full_name="Student One",
        email="student@example.com",
        password_hash="hash",
    )
    student = StudentProfile(
        id="student-profile-1",
        user_id=student_user.id,
        grade="10",
    )
    category = CourseCategory(
        id="category-1",
        name="Programming",
    )
    course = Course(
        id="course-1",
        created_by=teacher.id,
        category_id=category.id,
        title="Python",
        description="Python basics",
        difficulty_level=CourseDifficulty.BEGINNER,
        status=CourseStatus.PUBLISHED,
        published_at=now,
        is_active=True,
    )
    assignment = Assignment(
        id="assignment-1",
        created_by=teacher.id,
        course_id=course.id,
        title="Loops",
        description="Solve the loops worksheet.",
        due_at=now + timedelta(days=2),
        status=AssignmentStatus.DRAFT,
    )
    recipient = AssignmentRecipient(
        id="recipient-1",
        assignment_id=assignment.id,
        student_profile_id=student.id,
        assigned_at=now,
    )
    db_session.add_all(
        [teacher, student_user, student, category, course, assignment, recipient]
    )
    db_session.commit()

    return SimpleNamespace(
        teacher=teacher,
        student=student,
        course=course,
        assignment=assignment,
        now=now,
    )


def _grant_course_access(db_session, setup):
    now = setup.now
    db_session.add(
        StudentCourseAssessment(
            id="course-assignment-1",
            student_profile_id=setup.student.id,
            course_id=setup.course.id,
            assigned_by=setup.teacher.id,
            enrollment_status=EnrollmentStatus.ACTIVE,
        )
    )
    order = Order(
        id="order-1",
        student_id=setup.student.id,
        course_id=setup.course.id,
        amount=100,
        status=OrderStatus.PAID,
        expires_at=now + timedelta(days=1),
    )
    payment = Payment(
        id="payment-1",
        order_id=order.id,
        provider=PaymentProvider.STRIPE,
        transaction_id="txn-1",
        amount=100,
        status=PaymentStatus.SUCCESS,
        paid_at=now,
    )
    entitlement = Entitlement(
        id="entitlement-1",
        student_id=setup.student.id,
        course_id=setup.course.id,
        order_id=order.id,
        payment_id=payment.id,
        access_start_at=now - timedelta(minutes=1),
        access_expires_at=None,
        status=EntitlementStatus.ACTIVE,
    )
    db_session.add_all([order, payment, entitlement])
    db_session.commit()


def test_publish_rejects_recipients_without_course_access(db_session):
    setup = _create_assignment_setup(db_session)

    with pytest.raises(HTTPException) as exc:
        assignment_service.update_assignment_status_service(
            db=db_session,
            current_user=SimpleNamespace(id=setup.teacher.id),
            assignment_id=setup.assignment.id,
            payload=AssignmentStatusUpdateRequest(
                status=AssignmentStatus.PUBLISHED,
            ),
        )

    assert exc.value.status_code == 400
    assert "cannot see it on the student assignments page" in exc.value.detail
    assert "Student One" in exc.value.detail
    db_session.refresh(setup.assignment)
    assert setup.assignment.status == AssignmentStatus.DRAFT


def test_publish_succeeds_when_recipient_can_access_course(
    db_session,
    monkeypatch,
):
    setup = _create_assignment_setup(db_session)
    _grant_course_access(db_session, setup)
    monkeypatch.setattr(
        assignment_service,
        "create_notification",
        lambda **kwargs: None,
    )

    response = assignment_service.update_assignment_status_service(
        db=db_session,
        current_user=SimpleNamespace(id=setup.teacher.id),
        assignment_id=setup.assignment.id,
        payload=AssignmentStatusUpdateRequest(
            status=AssignmentStatus.PUBLISHED,
        ),
    )

    assert response.status == AssignmentStatus.PUBLISHED
    db_session.refresh(setup.assignment)
    assert setup.assignment.status == AssignmentStatus.PUBLISHED
