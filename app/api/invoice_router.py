from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_student
from app.models.user_model import User
from app.schemas.invoice_schema import InvoiceResponse
from app.services.invoice_service import InvoiceService
from fastapi.responses import StreamingResponse


router = APIRouter(
    prefix="/api/v1/invoices",
    tags=["Invoices"],
)

@router.get(
    "/{invoice_id}/download",
    status_code=status.HTTP_200_OK,
)
def download_invoice(
    invoice_id: str,
    current_user: User = Depends(get_current_active_student),
    db: Session = Depends(get_db),
):
    if current_user.student_profile is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student profile not found.",
        )

    service = InvoiceService(db)

    pdf_buffer, filename = service.generate_invoice_pdf(
        invoice_id=invoice_id,
        student_id=current_user.student_profile.id,
    )

    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        },
    )


@router.get(
    "/{invoice_id}",
    response_model=InvoiceResponse,
    status_code=status.HTTP_200_OK,
)
def get_invoice(
    invoice_id: str,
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

    service = InvoiceService(db)

    return service.get_invoice(
        invoice_id=invoice_id,
        student_id=current_user.student_profile.id,
    )

