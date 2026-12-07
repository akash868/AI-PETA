from datetime import date, datetime

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from fastapi.params import Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.payment_model import PaymentStatus
from app.core.dependencies import get_current_active_student
from app.models.user_model import User
from app.schemas.payment_details_schema import PaymentDetailsResponse
from app.schemas.payment_history_schema import PaymentHistoryResponse
from app.schemas.payment_schema import (
    CreatePaymentRequest,
    PaymentInitiationResponse,
    PaymentResponse,
)
from app.services.payment.payment_service import PaymentService


router = APIRouter(
    prefix="/api/v1/payments",
    tags=["Payments"],
)


@router.post(
    "",
    response_model=PaymentInitiationResponse,
    status_code=status.HTTP_200_OK,
)
def create_payment(
    request: CreatePaymentRequest,
    current_user: User = Depends(
        get_current_active_student
    ),
    db: Session = Depends(get_db),
):
    """
    Initiate a payment for an existing order.
    """

    if current_user.student_profile is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student profile not found.",
        )

    service = PaymentService(db)

    payment = service.create_payment(
        order_id=request.order_id,
        student_id=current_user.student_profile.id,
        provider=request.provider,
        payment_method=request.payment_method,
    )

    return payment

@router.get(
    "/{payment_id}/details",
    response_model=PaymentDetailsResponse,
    status_code=status.HTTP_200_OK,
)
def get_payment_details(
    payment_id: str,
    current_user: User = Depends(
        get_current_active_student
    ),
    db: Session = Depends(get_db),
):

    if current_user.student_profile is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student profile not found.",
        )

    service = PaymentService(db)

    return service.get_payment_details(
        payment_id=payment_id,
        student_id=current_user.student_profile.id,
    )

@router.get(
    "/history",
    response_model=PaymentHistoryResponse,
    status_code=status.HTTP_200_OK,
)
def get_payment_history(
    search: str | None = Query(
        default=None,
        description="Search by course name or transaction ID",
    ),
    status_filter: PaymentStatus | None = Query(
        default=None,
        alias="status",
        description="Filter by payment status",
    ),
    start_date: date | None = Query(
        default=None,
        description="Filter payments from this date",
    ),
    end_date: date | None = Query(
        default=None,
        description="Filter payments until this date",
    ),
    page: int = Query(
        default=1,
        ge=1,
    ),
    page_size: int = Query(
        default=10,
        ge=1,
        le=100,
    ),
    current_user: User = Depends(get_current_active_student),
    db: Session = Depends(get_db),
):
    if current_user.student_profile is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student profile not found.",
        )

    service = PaymentService(db)

    return service.get_payment_history(
        student_id=current_user.student_profile.id,
        search=search,
        status_filter=status_filter,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
    )

@router.get(
    "/{payment_id}",
    response_model=PaymentResponse,
    status_code=status.HTTP_200_OK,
)
def get_payment(
    payment_id: str,
    current_user: User = Depends(
        get_current_active_student
    ),
    db: Session = Depends(get_db),
):
    """
    Get payment details and current payment status.
    """

    if current_user.student_profile is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student profile not found.",
        )

    service = PaymentService(db)

    return service.get_payment(
        payment_id=payment_id,
        student_id=current_user.student_profile.id,
    )

@router.post("/paypal/capture")
def capture_paypal_payment(
    paypal_order_id: str,
    current_user: User = Depends(get_current_active_student),
    db: Session = Depends(get_db),
):
    if current_user.student_profile is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student profile not found.",
        )

    service = PaymentService(db)

    return service.capture_paypal_payment(
        paypal_order_id=paypal_order_id,
        student_id=current_user.student_profile.id,
    )
