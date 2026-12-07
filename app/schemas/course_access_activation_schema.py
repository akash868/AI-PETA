from datetime import datetime
from pydantic import BaseModel

class ActivateCourseAccessRequest(BaseModel):
    payment_id: str

class ActivateCourseAccessResponse(BaseModel):
    entitlement_id: str
    student_id: str
    course_id: str
    order_id: str
    payment_id: str
    transaction_reference: str | None
    purchase_date: datetime
    status: str