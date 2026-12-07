
import tempfile
from pathlib import Path
from urllib.parse import quote

from fastapi import HTTPException, status
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from sqlalchemy import String, cast, func, or_
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.parent_profile_model import ParentProfile
from app.models.parent_child_model import ParentChild
from app.models.user_model import User
from app.models.student_profile_model import StudentProfile
from app.models.student_report_model import (
    StudentReport,
    StudentReportStatus,
)
from app.models.teacher_profile_model import TeacherProfile
from app.models.assignment_evaluation_model import (
    AssignmentEvaluation,
    AssignmentEvaluationStatus,
)
from app.models.assignment_model import Assignment
from app.models.assignment_submission_model import AssignmentSubmission
from app.models.assignment_teacher_review_model import AssignmentTeacherReview
from app.models.assessment_model import Assessment
from app.models.assessment_result_model import AssessmentResult, ResultStatus
from app.models.assessment_submission_model import AssessmentSubmission
from app.models.file_attachment_model import (
    FileAttachment,
    FileAttachmentScope,
)

# Adjust this import to the actual location of your uploaded S3 service.
from app.services.s3_service import (
    S3Service,
    S3StorageError,
    S3ObjectNotFoundError,
)


# --------------------------------------------------
# 1. Parent-child authorization helper
# --------------------------------------------------

def get_parent_student_context(
    db: Session,
    current_user: User,
    student_id: str,
):
    parent_profile = (
        db.query(ParentProfile)
        .filter(
            ParentProfile.user_id == current_user.id
        )
        .first()
    )

    if not parent_profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parent profile not found.",
        )

    child = (
        db.query(ParentChild)
        .filter(
            ParentChild.parent_profile_id == parent_profile.id,
            ParentChild.student_id == student_id,
        )
        .first()
    )

    if not child:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Child not associated with the parent.",
        )

    student = (
        db.query(User)
        .filter(User.id == student_id)
        .first()
    )

    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Child not found.",
        )

    student_profile = (
        db.query(StudentProfile)
        .filter(
            StudentProfile.user_id == student.id
        )
        .first()
    )

    if not student_profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found.",
        )

    return student, student_profile


# --------------------------------------------------
# 2. Report availability helper
# --------------------------------------------------

def is_report_available(report: StudentReport) -> bool:

    attachment = report.file_attachment

    return bool(
        report.status == StudentReportStatus.READY
        and attachment
        and attachment.scope == FileAttachmentScope.STUDENT_REPORT
        and not attachment.is_deleted
    )


def build_report_response(report: StudentReport):

    available = is_report_available(report)

    return {
        "id": report.id,
        "report_type": report.report_type.value,
        "period_label": report.period_label,
        "period_start": report.period_start,
        "period_end": report.period_end,
        "generated_at": report.generated_at,
        "status": report.status.value,
        "can_view": available,
        "can_download": available,
    }


# --------------------------------------------------
# 3. Reports summary
# --------------------------------------------------

def get_parent_report_summary_service(
    db: Session,
    current_user: User,
    student_id: str,
):

    student, student_profile = get_parent_student_context(
        db,
        current_user,
        student_id,
    )

    available_reports_query = (
        db.query(StudentReport)
        .join(
            FileAttachment,
            StudentReport.file_attachment_id == FileAttachment.id,
        )
        .filter(
            StudentReport.student_profile_id == student_profile.id,
            StudentReport.status == StudentReportStatus.READY,
            FileAttachment.scope == FileAttachmentScope.STUDENT_REPORT,
            FileAttachment.is_deleted.is_(False),
        )
    )

    available_reports = available_reports_query.count()

    latest_report_date = (
        available_reports_query
        .with_entities(
            func.max(StudentReport.generated_at)
        )
        .scalar()
    )

    feedback_count = len(
        _get_parent_feedback_items(
            db=db,
            student_profile_id=student_profile.id,
        )
    )

    return {
        "student_id": student.id,
        "student_name": student.full_name,
        "available_reports": available_reports,
        "latest_report_date": latest_report_date,
        "teacher_feedback_count": feedback_count,
    }


# --------------------------------------------------
# 4. Get reports with filters
# --------------------------------------------------

def get_parent_reports_service(
    db: Session,
    current_user: User,
    student_id: str,
    search: str | None = None,
    period: str | None = None,
    date_from=None,
    date_to=None,
    page: int = 1,
    page_size: int = 10,
):

    student, student_profile = get_parent_student_context(
        db,
        current_user,
        student_id,
    )

    query = (
        db.query(StudentReport)
        .options(
            joinedload(StudentReport.file_attachment)
        )
        .filter(
            StudentReport.student_profile_id == student_profile.id
        )
    )

    if search:
        search_pattern = f"%{search.strip()}%"

        query = query.filter(
            or_(
                StudentReport.period_label.ilike(search_pattern),
                cast(StudentReport.report_type, String).ilike(
                    search_pattern
                ),
            )
        )

    if period:
        query = query.filter(
            StudentReport.period_label.ilike(
                f"%{period.strip()}%"
            )
        )

    if date_from:
        query = query.filter(
            StudentReport.generated_at >= date_from
        )

    if date_to:
        query = query.filter(
            StudentReport.generated_at < date_to
        )

    total = query.count()

    reports = (
        query
        .order_by(
            StudentReport.generated_at.desc(),
            StudentReport.created_at.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return {
        "student_id": student.id,
        "student_name": student.full_name,
        "total": total,
        "reports": [
            build_report_response(report)
            for report in reports
        ],
    }


# --------------------------------------------------
# 5. Get report details
# --------------------------------------------------

def get_parent_report_detail_service(
    db: Session,
    current_user: User,
    student_id: str,
    report_id: str,
):

    student, student_profile = get_parent_student_context(
        db,
        current_user,
        student_id,
    )

    report = (
        db.query(StudentReport)
        .options(
            joinedload(StudentReport.file_attachment)
        )
        .filter(
            StudentReport.id == report_id,
            StudentReport.student_profile_id == student_profile.id,
        )
        .first()
    )

    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )

    response = build_report_response(report)

    attachment = report.file_attachment

    response["file_name"] = (
        attachment.original_file_name
        if attachment and is_report_available(report)
        else None
    )

    return response


# --------------------------------------------------
# 6. Parent-visible feedback helpers
# --------------------------------------------------

def _get_feedback_sentiment(percentage) -> str | None:
    """Derive a display sentiment from the published result percentage.

    This is a presentation rule; the source models do not persist sentiment.
    Adjust the thresholds if the product/business rules specify different bands.
    """
    if percentage is None:
        return None

    percentage = float(percentage)

    if percentage >= 80:
        return "POSITIVE"
    if percentage >= 50:
        return "NEUTRAL"
    return "NEEDS_ATTENTION"


def _get_parent_feedback_items(
    db: Session,
    student_profile_id: str,
) -> list[dict]:
    """Combine published assignment and assessment feedback for one student.

    Assignment feedback is exposed only after AssignmentEvaluation.feedback_sent_at
    is set, because that field marks publication to the student.
    Assessment feedback is exposed only when AssessmentResult.status is PUBLISHED.
    """
    feedback_items: list[dict] = []

    # Assignment feedback: evaluation -> submission -> assignment -> subject.
    assignment_evaluations = (
        db.query(AssignmentEvaluation)
        .join(
            AssignmentSubmission,
            AssignmentEvaluation.submission_id == AssignmentSubmission.id,
        )
        .filter(
            AssignmentSubmission.student_profile_id == student_profile_id,
            AssignmentEvaluation.status == AssignmentEvaluationStatus.COMPLETED,
            AssignmentEvaluation.feedback_sent_at.isnot(None),
        )
        .options(
            joinedload(AssignmentEvaluation.submission)
            .joinedload(AssignmentSubmission.assignment)
            .joinedload(Assignment.subject),
            selectinload(AssignmentEvaluation.teacher_reviews)
            .joinedload(AssignmentTeacherReview.teacher)
            .joinedload(TeacherProfile.user),
        )
        .all()
    )

    for evaluation in assignment_evaluations:

        if not evaluation.teacher_reviews:
            continue

        latest_review = max(
            evaluation.teacher_reviews,
            key=lambda review: review.reviewed_at,
        )

        teacher_comment = (latest_review.teacher_comments or "").strip()

        # Skip if no teacher comment exists
        if not teacher_comment:
            continue

        submission = evaluation.submission
        assignment = submission.assignment if submission else None
        subject = assignment.subject if assignment else None

        teacher = latest_review.teacher
        teacher_user = teacher.user if teacher and teacher.user else None

        feedback_items.append({
            "id": f"ASSIGNMENT:{evaluation.id}",
            "source_type": "ASSIGNMENT",
            "teacher_name": (
                teacher_user.full_name if teacher_user else None
            ),
            "subject_name": subject.name if subject else None,
            "feedback_text": teacher_comment,
            "sentiment": _get_feedback_sentiment(
                evaluation.percentage
            ),
            "created_at": latest_review.reviewed_at,
        })

    # Assessment feedback: only published results are visible to parents.
    assessment_results = (
        db.query(AssessmentResult, User)
        .join(
            AssessmentSubmission,
            AssessmentResult.submission_id == AssessmentSubmission.id,
        )
        .join(
            Assessment,
            Assessment.id == AssessmentSubmission.assessment_id,
        )
        .join(
            User,
            User.id == Assessment.created_by,
        )
        .filter(
            AssessmentSubmission.student_profile_id == student_profile_id,
            AssessmentResult.status == ResultStatus.PUBLISHED,
            or_(
                func.trim(func.coalesce(AssessmentResult.feedback, "")) != "",
                func.trim(func.coalesce(AssessmentSubmission.feedback, "")) != "",
            ),
        )
        .options(
            joinedload(AssessmentResult.submission)
            .joinedload(AssessmentSubmission.assessment)
            .joinedload(Assessment.subject),
        )
        .all()
    )

    for result, assessment_creator in assessment_results:
        submission = result.submission
        assessment = submission.assessment if submission else None
        feedback_text = (
            (result.feedback or "").strip()
            or (submission.feedback or "").strip()
            if submission
            else (result.feedback or "").strip()
        )

        if not feedback_text:
            continue

        subject = assessment.subject if assessment else None

        feedback_items.append({
            "id": f"ASSESSMENT:{result.id}",
            "source_type": "ASSESSMENT",
            # Assessment.created_by references users.id. This reports the
            # assessment creator; it assumes the creator is the responsible teacher.
            "teacher_name": assessment_creator.full_name,
            "subject_name": subject.name if subject else None,
            "feedback_text": feedback_text,
            "sentiment": _get_feedback_sentiment(result.percentage),
            "created_at": result.evaluated_at,
        })

    feedback_items.sort(
        key=lambda item: item["created_at"],
        reverse=True,
    )
    return feedback_items


# --------------------------------------------------
# 7. Get teacher feedback list
# --------------------------------------------------

def get_parent_feedback_service(
    db: Session,
    current_user: User,
    student_id: str,
):
    student, student_profile = get_parent_student_context(
        db,
        current_user,
        student_id,
    )

    feedbacks = _get_parent_feedback_items(
        db=db,
        student_profile_id=student_profile.id,
    )

    return {
        "student_id": student.id,
        "student_name": student.full_name,
        "total": len(feedbacks),
        "feedbacks": feedbacks,
    }


# --------------------------------------------------
# 8. Get individual feedback details
# --------------------------------------------------

def get_parent_feedback_detail_service(
    db: Session,
    current_user: User,
    student_id: str,
    feedback_id: str,
):
    student, student_profile = get_parent_student_context(
        db,
        current_user,
        student_id,
    )

    feedback = next(
        (
            item
            for item in _get_parent_feedback_items(
                db=db,
                student_profile_id=student_profile.id,
            )
            if item["id"] == feedback_id
        ),
        None,
    )

    if not feedback:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Feedback not found.",
        )

    return feedback


# --------------------------------------------------
# 8. View / Download report file
# --------------------------------------------------

def _remove_temp_file(file_path: str):

    try:
        Path(file_path).unlink(missing_ok=True)
    except OSError:
        pass


def get_parent_report_file_service(
    db: Session,
    current_user: User,
    student_id: str,
    report_id: str,
    disposition: str = "attachment",
):

    if disposition not in ("inline", "attachment"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file disposition.",
        )

    _, student_profile = get_parent_student_context(
        db,
        current_user,
        student_id,
    )

    report = (
        db.query(StudentReport)
        .options(
            joinedload(StudentReport.file_attachment)
        )
        .filter(
            StudentReport.id == report_id,
            StudentReport.student_profile_id == student_profile.id,
        )
        .first()
    )

    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found.",
        )

    if not is_report_available(report):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Report is not ready for viewing or downloading.",
        )

    attachment = report.file_attachment

    file_name = attachment.original_file_name or attachment.file_name

    temp_file = tempfile.NamedTemporaryFile(
        prefix="parent_report_",
        suffix=Path(file_name).suffix,
        delete=False,
    )

    temp_path = Path(temp_file.name)
    temp_file.close()

    try:
        storage = S3Service(
            bucket_name=attachment.s3_bucket
        )

        storage.download_file(
            attachment.s3_key,
            temp_path,
        )

    except S3ObjectNotFoundError as exc:
        _remove_temp_file(str(temp_path))

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report file was not found in storage.",
        ) from exc

    except S3StorageError as exc:
        _remove_temp_file(str(temp_path))

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to retrieve report file.",
        ) from exc

    content_disposition = (
        f"{disposition}; filename*=UTF-8''{quote(file_name)}"
    )

    return FileResponse(
        path=str(temp_path),
        media_type=attachment.mime_type,
        headers={
            "Content-Disposition": content_disposition
        },
        background=BackgroundTask(
            _remove_temp_file,
            str(temp_path),
        ),
    )
