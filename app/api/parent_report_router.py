
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import required_role

from app.schemas.parent_report_schema import (
    ParentReportSummaryResponse,
    ParentStudentReportListResponse,
    ParentStudentReportDetailResponse,
    ParentTeacherFeedbackListResponse,
    ParentTeacherFeedbackDetailResponse,
)

from app.services.parent_report_service import (
    get_parent_report_summary_service,
    get_parent_reports_service,
    get_parent_report_detail_service,
    get_parent_feedback_service,
    get_parent_feedback_detail_service,
    get_parent_report_file_service,
)


router = APIRouter(
    prefix="/parent-reports",
    tags=["Parent Reports & Feedback"],
)


# --------------------------------------------------
# 1. Reports Summary
# --------------------------------------------------

@router.get(
    "/{student_id}/summary",
    response_model=ParentReportSummaryResponse,
)
def get_reports_summary(
    student_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["parent"])),
):
    return get_parent_report_summary_service(
        db=db,
        current_user=current_user,
        student_id=student_id,
    )


# --------------------------------------------------
# 2. Get Reports List
# --------------------------------------------------

@router.get(
    "/{student_id}/reports",
    response_model=ParentStudentReportListResponse,
)
def get_reports(
    student_id: str,
    search: str | None = Query(None),
    period: str | None = Query(None),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["parent"])),
):
    return get_parent_reports_service(
        db=db,
        current_user=current_user,
        student_id=student_id,
        search=search,
        period=period,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


# --------------------------------------------------
# 3. Get Report Details
# --------------------------------------------------

@router.get(
    "/{student_id}/reports/{report_id}",
    response_model=ParentStudentReportDetailResponse,
)
def get_report_details(
    student_id: str,
    report_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["parent"])),
):
    return get_parent_report_detail_service(
        db=db,
        current_user=current_user,
        student_id=student_id,
        report_id=report_id,
    )


# --------------------------------------------------
# 4. View / Download Report
# --------------------------------------------------

@router.get(
    "/{student_id}/reports/{report_id}/file",
    response_class=FileResponse,
)
def view_or_download_report(
    student_id: str,
    report_id: str,
    disposition: Literal["inline", "attachment"] = Query(
        "attachment"
    ),
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["parent"])),
):
    return get_parent_report_file_service(
        db=db,
        current_user=current_user,
        student_id=student_id,
        report_id=report_id,
        disposition=disposition,
    )


# --------------------------------------------------
# 5. Get Teacher Feedback List
# --------------------------------------------------

@router.get(
    "/{student_id}/feedback",
    response_model=ParentTeacherFeedbackListResponse,
)
def get_teacher_feedback(
    student_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["parent"])),
):
    return get_parent_feedback_service(
        db=db,
        current_user=current_user,
        student_id=student_id,
    )


# --------------------------------------------------
# 6. Get Teacher Feedback Details
# --------------------------------------------------

@router.get(
    "/{student_id}/feedback/{feedback_id}",
    response_model=ParentTeacherFeedbackDetailResponse,
)
def get_teacher_feedback_details(
    student_id: str,
    feedback_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(required_role(["parent"])),
):
    return get_parent_feedback_detail_service(
        db=db,
        current_user=current_user,
        student_id=student_id,
        feedback_id=feedback_id,
    )
