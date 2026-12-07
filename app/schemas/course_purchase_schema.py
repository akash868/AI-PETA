from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field



class CoursePurchaseSummaryResponse(BaseModel):
    course_id: str
    course_title: str                      
    instructor_name: str | None = None
    difficulty_level: str
    duration: str | None = None
    subject: str | None = None

    course_price: Decimal                  
    tax_amount: Decimal                    
    total_payable: Decimal                 
    currency: str = "INR"

    course_access_benefits: list[str] = Field(
        default_factory=lambda: [
            "Full course access after successful payment",
            "Access to all published lessons",
        ]
    )


class ValidationCheckItem(BaseModel):
    
    label: str
    passed: bool


class PurchaseValidationResponse(BaseModel):
    
    order_id: str
    course_validation: list[ValidationCheckItem]
    student_account_validation: list[ValidationCheckItem]
    purchase_validation: list[ValidationCheckItem]

    is_valid: bool                
    status: str                 
    failure_reason: str | None = None



class ReadyForPaymentResponse(BaseModel):
   
    order_id: str
    course_id: str
    course_title: str
    course_price: Decimal
    tax_amount: Decimal
    total_payable: Decimal
    currency: str
    status: str
    expires_at: datetime
    message: str = "Your course purchase is ready."


class ProceedToPaymentResponse(BaseModel):
   
    order_id: str
    total_payable: Decimal
    currency: str
    status: str
    next_step: str = "create_payment_intent"