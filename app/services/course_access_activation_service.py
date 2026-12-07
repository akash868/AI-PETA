from datetime import datetime
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.entitlement_model import (
    Entitlement,
    EntitlementStatus,
)
from app.models.order_model import (
    Order,
    OrderStatus,
)
from app.models.payment_model import (
    Payment,
    PaymentStatus,
)
from app.models.course_model import Course
from app.models.student_profile_model import StudentProfile
from app.models.student_course_assessment_model import (
    StudentCourseAssessment,
    EnrollmentStatus,
)
from app.models.user_model import User


def get_student_profile(
    db: Session,
    current_student: User,
) -> StudentProfile:

    student_profile = db.scalar(
        select(StudentProfile).where(
            StudentProfile.user_id == current_student.id
        )
    )

    if student_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found.",
        )

    return student_profile

def activate_course_access_service(
    db: Session,
    current_student: User,
    payment_id: str,
):
  
    student_profile = get_student_profile(
        db,
        current_student,
    )

    payment = db.scalar(
        select(Payment).where(
            Payment.id == payment_id
        )
    )

    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment not found.",
        )

    if payment.status != PaymentStatus.SUCCESS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Course access can only be activated "
                "for a successful payment."
            ),
        )


    order = db.scalar(
        select(Order).where(
            Order.id == payment.order_id
        )
    )

    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )

    if order.student_id != student_profile.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "This payment does not belong "
                "to the current student."
            ),
        )

    if order.status != OrderStatus.PAID:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Course access can only be activated "
                "for a paid order."
            ),
        )


    course = db.scalar(
        select(Course).where(
            Course.id == order.course_id
        )
    )

    if course is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        )

    entitlement = db.scalar(
        select(Entitlement).where(
            Entitlement.payment_id == payment.id
        )
    )

    if entitlement is not None:

        existing_assessment = db.scalar(
            select(StudentCourseAssessment).where(
                StudentCourseAssessment.student_profile_id
                == student_profile.id,

                StudentCourseAssessment.course_id
                == order.course_id,
            )
        )

        if existing_assessment is None:

            assessment = StudentCourseAssessment(
                student_profile_id=student_profile.id,
                course_id=order.course_id,
                assigned_by=current_student.id,
                enrollment_status=EnrollmentStatus.ACTIVE,
            )

            db.add(assessment)

        else:

            existing_assessment.enrollment_status = (
                EnrollmentStatus.ACTIVE
            )

        try:
            db.commit()
            db.refresh(entitlement)

        except Exception:
            db.rollback()
            raise

        return entitlement

    purchase_date = (
        payment.paid_at
        or datetime.utcnow()
    )

    entitlement = Entitlement(
        student_id=student_profile.id,
        course_id=order.course_id,
        order_id=order.id,
        payment_id=payment.id,
        access_start_at=purchase_date,
        access_expires_at=None,
        status=EntitlementStatus.ACTIVE,
    )

    db.add(entitlement)

    existing_assessment = db.scalar(
        select(StudentCourseAssessment).where(
            StudentCourseAssessment.student_profile_id
            == student_profile.id,

            StudentCourseAssessment.course_id
            == order.course_id,
        )
    )

    if existing_assessment is not None:

        existing_assessment.enrollment_status = (
            EnrollmentStatus.ACTIVE
        )

    else:

        assessment = StudentCourseAssessment(
            student_profile_id=student_profile.id,
            course_id=order.course_id,
            assigned_by=current_student.id,
            enrollment_status=EnrollmentStatus.ACTIVE,
        )

        db.add(assessment)

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(entitlement)

    return entitlement

# CHECK ACTIVE COURSE ACCESS

def validate_course_access(
    db: Session,
    current_student: User,
    course_id: str,
):

    student_profile = get_student_profile(
        db,
        current_student,
    )

    entitlement = db.scalar(
        select(Entitlement).where(
            Entitlement.student_id == student_profile.id,
            Entitlement.course_id == course_id,
            Entitlement.status == EntitlementStatus.ACTIVE,
        )
    )

    if entitlement is not None:
        now = datetime.utcnow()
        if entitlement.access_start_at > now:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Course access has not started yet.",
            )

        if (
            entitlement.access_expires_at is not None
            and entitlement.access_expires_at <= now
        ):

            entitlement.status = EntitlementStatus.EXPIRED
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Course access has expired.",
            )

        return entitlement

    # Students can only access courses they have purchased.
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Please purchase this course to access it.",
    )

# CHECK ACTIVE COURSE ACCESS BY LESSON

def validate_lesson_access(
    db: Session,
    current_student: User,
    lesson,
):

    if lesson is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lesson not found.",
        )

    course_id = lesson.module.course_id

    return validate_course_access(
        db=db,
        current_student=current_student,
        course_id=course_id,
    )
