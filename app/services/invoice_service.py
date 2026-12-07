from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from app.repository.invoice_repository import InvoiceRepository
from app.schemas.invoice_schema import (
    InvoiceResponse,
    InvoiceBillingDetailsResponse,
    InvoiceBillingAddressResponse,
    InvoiceCourseResponse,
    InvoicePaymentResponse,
)


class InvoiceService:

    def __init__(self, db: Session):
        self.repository = InvoiceRepository(db)

    def get_invoice(
        self,
        *,
        invoice_id: str,
        student_id: str,
    ) -> InvoiceResponse:

        invoice = self.repository.get_invoice_details(
            invoice_id
        )

        if not invoice:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invoice not found.",
            )

        # -----------------------------------------------------
        # Authorization
        # -----------------------------------------------------

        if invoice.student_id != student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to view this invoice.",
            )

        # -----------------------------------------------------
        # Billing details
        # -----------------------------------------------------

        billing_details = None

        if invoice.billing_details:

            billing = invoice.billing_details
            address = billing.get("address")

            billing_address = None

            if address:
                billing_address = (
                    InvoiceBillingAddressResponse(
                        address_line_1=address.get(
                            "address_line_1"
                        ),
                        address_line_2=address.get(
                            "address_line_2"
                        ),
                        city=address.get("city"),
                        state=address.get("state"),
                        postal_code=address.get(
                            "postal_code"
                        ),
                        country=address.get("country"),
                    )
                )

            billing_details = (
                InvoiceBillingDetailsResponse(
                    name=billing.get("full_name"),
                    email=billing.get("email"),
                    phone=billing.get("phone_number"),
                    address=billing_address,
                )
            )

        # -----------------------------------------------------
        # Payment
        # -----------------------------------------------------

        payment = invoice.payment

        if not payment:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Invoice payment information not found.",
            )

        # -----------------------------------------------------
        # Course
        # -----------------------------------------------------

        order = invoice.order

        if not order or not order.course:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Invoice course information not found.",
            )

        course = order.course
        instructor_name = None

        if course.instructor and course.instructor.user:
            instructor_name = course.instructor.user.full_name

        # -----------------------------------------------------
        # Response
        # -----------------------------------------------------

        return InvoiceResponse(
            invoice_id=invoice.id,
            invoice_number=invoice.invoice_number,
            issued_at=invoice.issued_at,
            currency=invoice.currency,

            billing_details=billing_details,

            course=InvoiceCourseResponse(
                course_id=course.id,
                course_name=course.title,
                course_price=order.price,
                taxes_charges=order.tax_amount,
                amount_paid=payment.amount,
                instructor=instructor_name,
            ),

            payment=InvoicePaymentResponse(
                transaction_id=payment.transaction_id,
                payment_status=payment.status.value,
                payment_method=(
                    payment.payment_method.value
                    if payment.payment_method
                    else None
                ),
                payment_date=payment.paid_at
            ),

            status=invoice.status.value,
            document_url=invoice.document_url,
        )

    def generate_invoice_pdf(
    self,
    *,
    invoice_id: str,
    student_id: str,
    ) -> tuple[BytesIO, str]:

        # =========================================================
        # Fetch invoice
        # =========================================================

        invoice = self.repository.get_invoice_details(
            invoice_id
        )

        if not invoice:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invoice not found.",
            )

        # =========================================================
        # Authorization
        # =========================================================

        if invoice.student_id != student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to download this invoice.",
            )

        payment = invoice.payment
        order = invoice.order

        if not payment:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Invoice payment information not found.",
            )

        if not order or not order.course:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Invoice course information not found.",
            )

        course = order.course

        # =========================================================
        # Instructor
        # =========================================================

        instructor_name = "-"

        if course.instructor and course.instructor.user:
            instructor_name = (
                course.instructor.user.full_name
                or "-"
            )

        # =========================================================
        # Billing details
        # =========================================================

        billing = invoice.billing_details or {}
        address = billing.get("address") or {}

        billing_name = billing.get("full_name") or "-"
        billing_email = billing.get("email") or "-"
        billing_phone = billing.get("phone_number") or "-"

        billing_address_parts = [
            address.get("address_line_1"),
            address.get("address_line_2"),
            address.get("city"),
            address.get("state"),
            address.get("postal_code"),
            address.get("country"),
        ]

        billing_address = ", ".join(
            str(value)
            for value in billing_address_parts
            if value
        ) or "-"

        # =========================================================
        # PDF setup
        # =========================================================

        buffer = BytesIO()

        page_width, page_height = A4

        pdf = canvas.Canvas(
            buffer,
            pagesize=A4,
        )

        # =========================================================
        # Colors - based on Figma
        # =========================================================

        green = colors.HexColor("#218A4A")
        dark_green = colors.HexColor("#1D7E43")
        text_color = colors.HexColor("#252B35")
        secondary_text = colors.HexColor("#697386")
        light_border = colors.HexColor("#E5E7EB")
        light_green = colors.HexColor("#F2FBF5")
        white = colors.white

        # =========================================================
        # Page background
        # =========================================================

        pdf.setFillColor(white)
        pdf.rect(
            0,
            0,
            page_width,
            page_height,
            fill=1,
            stroke=0,
        )

        # =========================================================
        # Layout constants
        # =========================================================

        left = 25 * mm
        right = page_width - 25 * mm

        # =========================================================
        # Header
        # =========================================================

        y = page_height - 25 * mm

        # "Invoice"
        pdf.setFillColor(text_color)
        pdf.setFont(
            "Helvetica-Bold",
            24,
        )
        pdf.drawString(
            left,
            y,
            "Invoice",
        )

        # ---------------------------------------------------------
        # E-Learning logo / brand
        # ---------------------------------------------------------

        brand_y = y - 18 * mm

        # Small green square
        pdf.setFillColor(green)
        pdf.roundRect(
            left,
            brand_y - 2,
            5 * mm,
            5 * mm,
            1.2 * mm,
            fill=1,
            stroke=0,
        )

        # Small document-like white mark
        pdf.setStrokeColor(white)
        pdf.setLineWidth(0.8)
        pdf.line(
            left + 1.5 * mm,
            brand_y + 1.3 * mm,
            left + 3.5 * mm,
            brand_y + 1.3 * mm,
        )

        pdf.setFillColor(green)
        pdf.setFont(
            "Helvetica-Bold",
            13,
        )
        pdf.drawString(
            left + 8 * mm,
            brand_y,
            "E-Learning",
        )

        # =========================================================
        # Invoice number and date
        # =========================================================

        meta_x = page_width - 75 * mm

        pdf.setFillColor(secondary_text)
        pdf.setFont(
            "Helvetica-Bold",
            9,
        )
        pdf.drawString(
            meta_x,
            y - 2 * mm,
            "Invoice No:",
        )

        pdf.setFillColor(text_color)
        pdf.setFont(
            "Helvetica",
            9,
        )
        pdf.drawString(
            meta_x,
            y - 7 * mm,
            invoice.invoice_number,
        )

        pdf.setFillColor(secondary_text)
        pdf.setFont(
            "Helvetica-Bold",
            9,
        )
        pdf.drawString(
            meta_x + 48 * mm,
            y - 2 * mm,
            "Date:",
        )

        pdf.setFillColor(text_color)
        pdf.setFont(
            "Helvetica",
            9,
        )

        invoice_date = (
            invoice.issued_at.strftime("%d-%b-%Y")
            if invoice.issued_at
            else "-"
        )

        pdf.drawString(
            meta_x + 48 * mm,
            y - 7 * mm,
            invoice_date,
        )

        # =========================================================
        # Divider
        # =========================================================

        divider_y = y - 27 * mm

        pdf.setStrokeColor(light_border)
        pdf.setLineWidth(0.7)

        pdf.line(
            left,
            divider_y,
            right,
            divider_y,
        )

        # =========================================================
        # BILL TO
        # =========================================================

        y = divider_y - 13 * mm

        pdf.setFillColor(text_color)
        pdf.setFont(
            "Helvetica-Bold",
            10,
        )
        pdf.drawString(
            left,
            y,
            "BILL TO:",
        )

        y -= 7 * mm

        label_x = left
        value_x = left + 32 * mm

        billing_rows = [
            ("Student Name", billing_name),
            ("Email", billing_email),
            ("Phone", billing_phone),
            ("Billing Address", billing_address),
        ]

        for label, value in billing_rows:

            pdf.setFillColor(secondary_text)
            pdf.setFont(
                "Helvetica",
                8.5,
            )

            pdf.drawString(
                label_x,
                y,
                label,
            )

            pdf.setFillColor(text_color)
            pdf.setFont(
                "Helvetica",
                8.5,
            )

            pdf.drawString(
                value_x,
                y,
                ":",
            )

            pdf.drawString(
                value_x + 4 * mm,
                y,
                value,
            )

            y -= 6 * mm

        # =========================================================
        # Course Purchase
        # =========================================================

        y -= 6 * mm

        pdf.setFillColor(text_color)
        pdf.setFont(
            "Helvetica-Bold",
            10,
        )
        pdf.drawString(
            left,
            y,
            "Course Purchase:",
        )

        y -= 7 * mm

        course_rows = [
            ("Course Name", course.title),
            ("Instructor", instructor_name),
            (
                "Course Price",
                f"{invoice.currency} {order.price:.2f}",
            ),
            (
                "Taxes / Charges",
                f"{invoice.currency} "
                f"{order.tax_amount:.2f}",
            ),
            (
                "Total Amount Paid",
                f"{invoice.currency} "
                f"{payment.amount:.2f}",
            ),
        ]

        for label, value in course_rows:

            pdf.setFillColor(secondary_text)
            pdf.setFont(
                "Helvetica",
                8.5,
            )

            pdf.drawString(
                label_x,
                y,
                label,
            )

            pdf.setFillColor(text_color)
            pdf.drawString(
                value_x,
                y,
                ":",
            )

            pdf.drawString(
                value_x + 4 * mm,
                y,
                value,
            )

            y -= 6 * mm

        # =========================================================
        # Payment Information
        # =========================================================

        y -= 6 * mm

        pdf.setFillColor(text_color)
        pdf.setFont(
            "Helvetica-Bold",
            10,
        )
        pdf.drawString(
            left,
            y,
            "Payment Information:",
        )

        y -= 7 * mm

        payment_date = (
            payment.paid_at
        )

        payment_date_text = (
            payment_date.strftime("%b %d, %Y")
            if payment_date
            else "-"
        )

        payment_status = payment.status.value

        payment_method = (
            payment.payment_method.value
            if payment.payment_method
            else "-"
        )

        payment_rows = [
            (
                "Transaction ID",
                payment.transaction_id or "-",
            ),
            (
                "Payment Date",
                payment_date_text,
            ),
            (
                "Payment Status",
                payment_status,
            ),
            (
                "Payment Method",
                payment_method,
            ),
            (
                "Invoice No",
                invoice.invoice_number,
            ),
        ]

        for label, value in payment_rows:

            pdf.setFillColor(secondary_text)
            pdf.setFont(
                "Helvetica",
                8.5,
            )

            pdf.drawString(
                label_x,
                y,
                label,
            )

            pdf.setFillColor(text_color)
            pdf.drawString(
                value_x,
                y,
                ":",
            )

            # Green payment status
            if label == "Payment Status":
                pdf.setFillColor(green)
                pdf.setFont(
                    "Helvetica-Bold",
                    8.5,
                )
            else:
                pdf.setFillColor(text_color)
                pdf.setFont(
                    "Helvetica",
                    8.5,
                )

            pdf.drawString(
                value_x + 4 * mm,
                y,
                value,
            )

            y -= 6 * mm

        # =========================================================
        # Amount summary box
        # =========================================================

        box_y = y - 4 * mm
        box_height = 16 * mm

        pdf.setFillColor(light_green)

        pdf.roundRect(
            left,
            box_y - box_height,
            right - left,
            box_height,
            3 * mm,
            fill=1,
            stroke=0,
        )

        pdf.setFillColor(secondary_text)
        pdf.setFont(
            "Helvetica-Bold",
            9,
        )

        pdf.drawString(
            left + 7 * mm,
            box_y - 7 * mm,
            "Total Amount Paid",
        )

        pdf.setFillColor(green)
        pdf.setFont(
            "Helvetica-Bold",
            13,
        )

        total_text = (
            f"{invoice.currency} "
            f"{payment.amount:.2f}"
        )

        pdf.drawRightString(
            right - 7 * mm,
            box_y - 7 * mm,
            total_text,
        )

        # =========================================================
        # Footer
        # =========================================================

        footer_y = 24 * mm

        pdf.setStrokeColor(light_border)
        pdf.setLineWidth(0.5)

        pdf.line(
            left,
            footer_y + 8 * mm,
            right,
            footer_y + 8 * mm,
        )

        pdf.setFillColor(secondary_text)
        pdf.setFont(
            "Helvetica",
            8,
        )

        pdf.drawString(
            left,
            footer_y,
            "Thank you for your purchase.",
        )

        pdf.drawRightString(
            right,
            footer_y,
            "E-Learning",
        )

        # =========================================================
        # Finish
        # =========================================================

        pdf.save()

        buffer.seek(0)

        filename = (
            f"{invoice.invoice_number}.pdf"
        )

        return buffer, filename