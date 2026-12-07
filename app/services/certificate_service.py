"""
Course completion certificates.

There is no certificate table: a certificate is a rendering of an already
completed CourseProgress row, so it is generated on demand. The completion
flag is recomputed from the student's completed lessons on every call
(get_course_progress_data), which means a certificate cannot be issued for a
course the student has not actually finished.

The certificate number is derived from the progress row's id, so the same
completion always yields the same number without storing one.
"""

from io import BytesIO

from fastapi import HTTPException, status
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.models.user_model import User
from app.repository.student_course_access_repository import (
    get_assigned_course_by_id,
)
from app.services.course_access_activation_service import (
    validate_course_access,
)
from app.services.student_course_access_service import (
    get_course_progress_data,
    get_instructor_name,
    get_student_profile_id,
)


def certificate_number(progress_id: str) -> str:
    """Stable, human-quotable id derived from the progress row."""
    return f"CERT-{progress_id.replace('-', '')[:12].upper()}"


def _certificate_filename(course_title: str, number: str) -> str:
    safe_title = "".join(
        char if char.isalnum() or char in "-_" else "-"
        for char in course_title
    ).strip("-") or "course"

    return f"certificate-{safe_title}-{number}.pdf"


def generate_course_certificate(
    db: Session,
    current_user: User,
    course_id: str,
) -> tuple[BytesIO, str]:

    student_profile_id = get_student_profile_id(
        db,
        current_user,
    )

    course = get_assigned_course_by_id(
        db,
        student_profile_id,
        course_id,
    )

    if course is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assigned course not found.",
        )

    validate_course_access(
        db,
        current_user,
        course_id=course.id,
    )

    (
        _ordered_lessons,
        _completed_lesson_ids,
        course_progress,
    ) = get_course_progress_data(
        db,
        student_profile_id,
        course.id,
    )

    # The whole point of the endpoint: an unfinished course has no certificate.
    if not course_progress.is_completed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This certificate is available once you complete "
                "the course."
            ),
        )

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    number = certificate_number(course_progress.id)

    return (
        _render_certificate_pdf(
            student_name=current_user.full_name,
            course_title=course.title,
            instructor_name=get_instructor_name(course),
            completed_at=course_progress.completed_at,
            number=number,
        ),
        _certificate_filename(course.title, number),
    )


def _render_certificate_pdf(
    *,
    student_name: str,
    course_title: str,
    instructor_name: str | None,
    completed_at,
    number: str,
) -> BytesIO:

    buffer = BytesIO()

    page_size = landscape(A4)
    page_width, page_height = page_size

    pdf = canvas.Canvas(buffer, pagesize=page_size)
    pdf.setTitle(f"Certificate of Completion - {course_title}")

    green = colors.HexColor("#218A4A")
    text_color = colors.HexColor("#252B35")
    secondary_text = colors.HexColor("#697386")
    border_color = colors.HexColor("#D8E6DD")

    center = page_width / 2

    # Border
    pdf.setFillColor(colors.white)
    pdf.rect(0, 0, page_width, page_height, fill=1, stroke=0)

    pdf.setStrokeColor(green)
    pdf.setLineWidth(3)
    pdf.rect(
        12 * mm,
        12 * mm,
        page_width - 24 * mm,
        page_height - 24 * mm,
        fill=0,
        stroke=1,
    )

    pdf.setStrokeColor(border_color)
    pdf.setLineWidth(1)
    pdf.rect(
        17 * mm,
        17 * mm,
        page_width - 34 * mm,
        page_height - 34 * mm,
        fill=0,
        stroke=1,
    )

    # Heading
    pdf.setFillColor(green)
    pdf.setFont("Helvetica-Bold", 30)
    pdf.drawCentredString(
        center,
        page_height - 52 * mm,
        "CERTIFICATE OF COMPLETION",
    )

    pdf.setFillColor(secondary_text)
    pdf.setFont("Helvetica", 13)
    pdf.drawCentredString(
        center,
        page_height - 66 * mm,
        "This is to certify that",
    )

    # Recipient
    pdf.setFillColor(text_color)
    pdf.setFont("Helvetica-Bold", 26)
    pdf.drawCentredString(center, page_height - 84 * mm, student_name)

    pdf.setStrokeColor(border_color)
    pdf.setLineWidth(1)
    pdf.line(
        center - 70 * mm,
        page_height - 89 * mm,
        center + 70 * mm,
        page_height - 89 * mm,
    )

    pdf.setFillColor(secondary_text)
    pdf.setFont("Helvetica", 13)
    pdf.drawCentredString(
        center,
        page_height - 101 * mm,
        "has successfully completed the course",
    )

    # Course title. Long titles are shrunk rather than wrapped so the
    # certificate always stays on one page.
    title_size = 22
    max_title_width = page_width - 70 * mm

    while (
        title_size > 12
        and pdf.stringWidth(course_title, "Helvetica-Bold", title_size)
        > max_title_width
    ):
        title_size -= 1

    pdf.setFillColor(green)
    pdf.setFont("Helvetica-Bold", title_size)
    pdf.drawCentredString(center, page_height - 117 * mm, course_title)

    # Seal. Fills the gap between the course title and the footer so the
    # lower half of the page does not read as empty.
    seal_y = 62 * mm

    pdf.setStrokeColor(green)
    pdf.setLineWidth(2)
    pdf.circle(center, seal_y, 13 * mm, fill=0, stroke=1)

    pdf.setStrokeColor(border_color)
    pdf.setLineWidth(1)
    pdf.circle(center, seal_y, 10.5 * mm, fill=0, stroke=1)

    pdf.setFillColor(green)
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawCentredString(center, seal_y + 1.5 * mm, "VERIFIED")
    pdf.setFont("Helvetica", 7)
    pdf.drawCentredString(center, seal_y - 4 * mm, "COMPLETION")

    # Footer details
    baseline = 30 * mm

    pdf.setFillColor(secondary_text)
    pdf.setFont("Helvetica", 10)

    if completed_at is not None:
        pdf.drawString(
            30 * mm,
            baseline,
            f"Date of completion: {completed_at.strftime('%d %b %Y')}",
        )

    pdf.drawCentredString(center, baseline, f"Certificate no: {number}")

    if instructor_name:
        pdf.setStrokeColor(border_color)
        pdf.setLineWidth(1)
        pdf.line(
            page_width - 85 * mm,
            baseline + 13 * mm,
            page_width - 30 * mm,
            baseline + 13 * mm,
        )

        pdf.setFillColor(text_color)
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawRightString(
            page_width - 30 * mm,
            baseline + 6 * mm,
            instructor_name,
        )

        pdf.setFillColor(secondary_text)
        pdf.setFont("Helvetica", 9)
        pdf.drawRightString(
            page_width - 30 * mm,
            baseline,
            "Instructor",
        )

    pdf.showPage()
    pdf.save()

    buffer.seek(0)

    return buffer
