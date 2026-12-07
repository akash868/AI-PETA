from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_student
from app.models.user_model import User

from app.schemas.course_purchase_schema import (
    CoursePurchaseSummaryResponse,
    ProceedToPaymentResponse,
    PurchaseValidationResponse,
    ReadyForPaymentResponse,
)
from app.services import course_purchase_service as service
from app.services.course_purchase_service import CoursePurchaseError

router = APIRouter(
    prefix="/student/courses",
    tags=["Student - Course Purchase"],
)


@router.get(
    "/{course_id}/purchase-summary",
    response_model=CoursePurchaseSummaryResponse,
  
)
def get_purchase_summary(
    course_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    try:
        return service.get_purchase_summary(db, current_user, course_id)
    except CoursePurchaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.post(
    "/{course_id}/validate-purchase",
    response_model=PurchaseValidationResponse,
   
)
def validate_purchase(
    course_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    try:
        return service.validate_purchase(db, current_user, course_id)
    except CoursePurchaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.get(
    "/orders/{order_id}/ready-for-payment",
    response_model=ReadyForPaymentResponse,
    
)
def get_ready_for_payment(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    try:
        return service.get_ready_for_payment(db, current_user, order_id)
    except CoursePurchaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.post(
    "/orders/{order_id}/proceed-to-payment",
    response_model=ProceedToPaymentResponse,
   
)
def proceed_to_payment(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    try:
        return service.proceed_to_payment(db, current_user, order_id)
    except CoursePurchaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.post(
    "/orders/{order_id}/change-course",
    status_code=204,
  
)
def change_course(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    try:
        service.change_course_cancel_order(db, current_user, order_id)
    except CoursePurchaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@router.post(
    "/{course_id}/enroll-free",
    status_code=204,
)
def enroll_free_course(
    course_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    try:
        service.enroll_free_course(db, current_user, course_id)
    except CoursePurchaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
