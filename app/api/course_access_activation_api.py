from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_student
from app.models.user_model import User

from app.schemas.course_access_activation_schema import (
    ActivateCourseAccessRequest,
    ActivateCourseAccessResponse,
)

from app.services.course_access_activation_service import (
    activate_course_access_service,
)


router = APIRouter(
    prefix="/courses/Activate",
    tags=["Course Activation"],
)


@router.post(
    "/activate",
    response_model=ActivateCourseAccessResponse,
)
def activate_course_access(
    payload: ActivateCourseAccessRequest,
    db: Session = Depends(get_db),
    current_student: User = Depends(get_current_active_student),
):
    entitlement = activate_course_access_service(
        db=db,
        current_student=current_student,
        payment_id=payload.payment_id,
    )

    return ActivateCourseAccessResponse(
        entitlement_id=entitlement.id,
        student_id=entitlement.student_id,
        course_id=entitlement.course_id,
        order_id=entitlement.order_id,
        payment_id=entitlement.payment_id,
        transaction_reference=(
            entitlement.payment.provider_payment_id
            if entitlement.payment
            else None
        ),
        purchase_date=entitlement.access_start_at,
        status=entitlement.status.value,
    )