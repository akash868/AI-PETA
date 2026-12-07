from datetime import datetime
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

from fastapi import HTTPException, status
from fastapi import status as http_status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.assignment_model import Assignment
from app.models.assignment_submission_model import (
    AssignmentSubmission,
    AssignmentSubmissionStatus,
)

from app.models.group_member_model import GroupMember
from app.models.group_model import Group
from app.models.teacher_profile_model import TeacherProfile
from app.models.assignment_recipient_model import (
    AssignmentRecipient,
)
from app.models.user_model import User

from app.repository.teacher_profile_repository import (
    get_teacher_profile_by_user_id,
)

from app.models.assignment_submission_file_model import (
    AssignmentSubmissionFile,
)
from app.models.assignment_evaluation_model import (
    AssignmentEvaluation,
    AssignmentEvaluationStatus,
)
from app.models.student_profile_model import StudentProfile

from app.models.assignment_evaluation_model import AssignmentEvaluation
from app.models.assignment_feedback_model import AssignmentFeedback
from app.models.assignment_teacher_review_model import (
    AssignmentTeacherReview,
)
from app.models.assignment_similarity_result_model import (
    AssignmentSimilarityResult,
)
from app.ml.assignment_evaluation import (
    AssignmentEvaluationEngine,
    AssignmentEvaluationInput,
    AttachmentContent,
)
from app.ml.assignment_evaluation.evaluator import (
    NOT_ANSWERED_FEEDBACK,
    AIEvaluationUnavailable,
)
from app.services.s3_service import S3Service, S3StorageError


from app.schemas.ai_evaluate_assignment_schema import AssignmentSubmissionSummary, AssignmentSubmissionsPagination, AssignmentSubmissionsResponse, AssignmentsDetails
from app.services.ai_notification_service import create_notification
from app.core.enums import AINotificationType
from app.models.ai_notification_model import AINotification
from app.utils.send_mail import send_email

from math import ceil

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

VALID_STATUSES = {
    "NOT_SUBMITTED",
    "GRADED",
    "GRADING_PENDING",
    "GRADING_FAILED",
}

DEFAULT_ASSIGNMENT_TOTAL_MARKS = 100.0
SIMILARITY_THRESHOLD_PERCENTAGE = 75.0


def _get_reminded_student_timestamps(
    db: Session,
    assignment_id: str,
) -> dict[str, datetime]:
    try:
        rows = (
            db.query(
                AINotification.student_profile_id,
                AINotification.created_at,
            )
            .filter(
                AINotification.assignment_id == assignment_id,
                AINotification.notification_type
                == AINotificationType.ASSIGNMENT_REMINDER,
            )
            .order_by(AINotification.created_at.desc())
        )

        reminded_at_by_student_id: dict[str, datetime] = {}

        for student_id, created_at in rows:
            if student_id is None or created_at is None:
                continue

            reminded_at_by_student_id.setdefault(
                str(student_id),
                created_at,
            )

        return reminded_at_by_student_id
    except SQLAlchemyError:
        return {}


def _get_reminded_student_ids(
    db: Session,
    assignment_id: str,
) -> set[str]:
    return set(
        _get_reminded_student_timestamps(
            db=db,
            assignment_id=assignment_id,
        )
    )


def _resolve_student_profile_id(
    db: Session,
    student_identifier: str,
) -> str | None:
    """Accept profile id, user id, or registration number from older UIs."""
    student_identifier = str(student_identifier)

    direct_profile = (
        db.query(StudentProfile)
        .filter(StudentProfile.id == student_identifier)
        .first()
    )

    if direct_profile is not None:
        return str(direct_profile.id)

    profile = (
        db.query(StudentProfile)
        .join(User, User.id == StudentProfile.user_id)
        .filter(
            (StudentProfile.user_id == student_identifier)
            | (User.registration_number == student_identifier)
        )
        .first()
    )

    if profile is None:
        return None

    return str(profile.id)


def get_assignment_student_context(
    db: Session,
    assignment_id: str,
) -> dict[str, set[str]]:
    recipients = (
        db.query(AssignmentRecipient)
        .filter(
            AssignmentRecipient.assignment_id == assignment_id
        )
        .all()
    )

    student_context: dict[str, set[str]] = {}

    # Load every active group and its active members up front instead of
    # two queries per group recipient.
    group_ids = [r.group_id for r in recipients if r.group_id]
    groups_by_id = {
        group.id: group
        for group in db.query(Group).filter(
            Group.id.in_(group_ids),
            Group.is_active.is_(True),
        )
    } if group_ids else {}
    members_by_group: dict[str, list[GroupMember]] = {}
    if groups_by_id:
        for member in db.query(GroupMember).filter(
            GroupMember.group_id.in_(list(groups_by_id)),
            GroupMember.is_active.is_(True),
        # Same per-group order the old one-query-per-group lookup returned
        # (it read the (group_id, student_profile_id) unique index).
        ).order_by(GroupMember.group_id, GroupMember.student_profile_id):
            members_by_group.setdefault(member.group_id, []).append(member)

    for recipient in recipients:

        # -----------------------------------------
        # Direct student recipient
        # -----------------------------------------
        if recipient.student_profile_id:

            student_id = str(
                recipient.student_profile_id
            )

            student_context.setdefault(
                student_id,
                set(),
            )

        # -----------------------------------------
        # Group recipient
        # -----------------------------------------
        elif recipient.group_id:

            group = groups_by_id.get(recipient.group_id)

            if not group:
                continue

            members = members_by_group.get(group.id, [])

            for member in members:

                student_id = str(
                    member.student_profile_id
                )

                student_context.setdefault(
                    student_id,
                    set(),
                ).add(group.name)

    return student_context

def get_student_name(student_profile: StudentProfile) -> str:
    if student_profile.user:
        return student_profile.user.full_name or ""

    return ""

def get_assignment_submissions_overview(
    db: Session,
    assignment_id: str,
    current_user,
    search: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
):
    assignment = (
        db.query(Assignment)
        .filter(Assignment.id == assignment_id)
        .first()
    )

    if not assignment:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail="Assignment not found.",
        )

    if str(assignment.created_by) != str(current_user.id):
        raise HTTPException(
            status_code=http_status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to access this assignment.",
        )

    if status and status not in VALID_STATUSES:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status. Allowed values: {sorted(VALID_STATUSES)}",
        )

    # -----------------------------------------
    # 1. Resolve direct + group recipients
    # -----------------------------------------
    student_context = get_assignment_student_context(
    db=db,
    assignment_id=assignment_id,
    )

    student_profile_ids = list(
        student_context.keys()
    )

    # -----------------------------------------
    # 2. Get submissions for this assignment
    # -----------------------------------------
    submissions = (
        db.query(AssignmentSubmission)
        .options(selectinload(AssignmentSubmission.files))
        .filter(
            AssignmentSubmission.assignment_id == assignment_id,
            AssignmentSubmission.student_profile_id.in_(
                student_profile_ids
            ),
        )
        .all()
    )

    submission_map = {
        submission.student_profile_id: submission
        for submission in submissions
    }

    # Profiles (with their user, for the name) and each submission's latest
    # evaluation, loaded once instead of per student row.
    profiles_by_id = {
        str(profile.id): profile
        for profile in db.query(StudentProfile)
        .options(joinedload(StudentProfile.user))
        .filter(StudentProfile.id.in_(student_profile_ids))
    } if student_profile_ids else {}

    latest_evaluation_by_submission: dict[str, AssignmentEvaluation] = {}
    if submissions:
        for evaluation in (
            db.query(AssignmentEvaluation)
            .filter(
                AssignmentEvaluation.submission_id.in_(
                    [submission.id for submission in submissions]
                )
            )
            .order_by(AssignmentEvaluation.created_at.desc())
        ):
            latest_evaluation_by_submission.setdefault(
                evaluation.submission_id,
                evaluation,
            )

    reminded_at_by_student_id = _get_reminded_student_timestamps(
        db=db,
        assignment_id=assignment_id,
    )

    # -----------------------------------------
    # 3. Build one row per student
    # -----------------------------------------
    rows = []

    for student_profile_id in student_profile_ids:

        student_profile = profiles_by_id.get(str(student_profile_id))

        if student_profile is None:
            continue

        submission = submission_map.get(student_profile_id)

        evaluation = (
            latest_evaluation_by_submission.get(submission.id)
            if submission
            else None
        )

        # -----------------------------------------
        # Determine display status
        # -----------------------------------------
        if not submission:
            display_status = "NOT_SUBMITTED"

        elif evaluation:
            evaluation_status = getattr(
                evaluation.status,
                "value",
                evaluation.status,
            )

            if evaluation_status == "COMPLETED":
                display_status = "GRADED"

            elif evaluation_status in {
                "PENDING",
                "PROCESSING",
            }:
                display_status = "GRADING_PENDING"

            elif evaluation_status == "FAILED":
                display_status = "GRADING_FAILED"

            else:
                display_status = "GRADING_PENDING"

        else:
            display_status = "GRADING_PENDING"

        # -----------------------------------------
        # Keep your existing student-name /
        # class-name logic here
        # -----------------------------------------

        student_name = get_student_name(student_profile)

        group_names = student_context.get(
            str(student_profile_id),
            set(),
        )

        class_name = ", ".join(
            sorted(group_names)
        )
        row = AssignmentsDetails(
            submission_id=str(submission.id) if submission else None,
            student_id=str(student_profile.id),
            student_name=student_name,
            class_name=class_name,
            submitted_at=(
                submission.submitted_at
                if submission
                else None
            ),
            files=(
                [
                    file.file_name
                    for file in submission.files
                ]
                if submission
                else []
            ),
            status=display_status,
            reminded=(
                str(student_profile.id)
                in reminded_at_by_student_id
            ),
            reminded_at=reminded_at_by_student_id.get(
                str(student_profile.id)
            ),
        )

        rows.append(row)

    # -----------------------------------------
    # 4. Summary BEFORE filtering/pagination
    # -----------------------------------------
    total_students = len(rows)

    submitted_students = sum(
        1 for row in rows
        if row.submission_id is not None
    )

    not_submitted_students = sum(
        1 for row in rows
        if row.status == "NOT_SUBMITTED"
    )

    graded_students = sum(
        1 for row in rows
        if row.status == "GRADED"
    )

    summary = AssignmentSubmissionSummary(
        total_students=total_students,
        submitted_students=submitted_students,
        not_submitted_students=not_submitted_students,
        graded_students=graded_students,
    )

    # -----------------------------------------
    # 5. Search
    # -----------------------------------------
    if search:
        search_text = search.strip().lower()

        rows = [
            row
            for row in rows
            if search_text in row.student_name.lower()
            or search_text in row.class_name.lower()
        ]

    # -----------------------------------------
    # 6. Status filter
    # -----------------------------------------
    if status:
        rows = [
            row
            for row in rows
            if row.status == status
        ]

    # -----------------------------------------
    # 7. Pagination
    # -----------------------------------------
    total_items = len(rows)

    total_pages = (
        (total_items + page_size - 1) // page_size
        if total_items > 0
        else 0
    )

    start = (page - 1) * page_size
    end = start + page_size

    paginated_rows = rows[start:end]

    class_names = sorted(
    {
        group_name
        for group_names in student_context.values()
        for group_name in group_names
    }
    )

    return AssignmentSubmissionsResponse(
        assignment_id=str(assignment.id),
        assignment_title=assignment.title,
        due_at=assignment.due_at,
        class_names=class_names,
        summary=summary,
        submissions=paginated_rows,
        pagination=AssignmentSubmissionsPagination(
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=total_pages,
        ),
    )


# ==========================================================
# 4. Get one submission details
# ==========================================================

def get_submission_details(db: Session,submission_id: str,current_user: User,):

    submission = (db.query(AssignmentSubmission).filter(AssignmentSubmission.id == submission_id).first())

    if submission is None:
        raise HTTPException(status_code=404,detail="Submission not found.",)

    assignment = (db.query(Assignment).filter(Assignment.id == submission.assignment_id).first())

    if assignment is None:
        raise HTTPException(status_code=404,detail="Assignment not found.",)

    if str(assignment.created_by) != str(current_user.id):
        raise HTTPException(status_code=403,
            detail=(
                "You are not allowed to access "
                "this submission."
            ),
        )
    
    student_profile = (db.query(StudentProfile).filter(StudentProfile.id == submission.student_profile_id).first())

    student_name = ""

    if student_profile:

        # If StudentProfile has user relationship
        student_user = getattr(student_profile,"user",None,)

        if student_user:

            student_name = (getattr(student_user,"full_name",None,) or getattr(student_user,"name",None,) or "")

        # Fallback
        if not student_name:
            student_name = (getattr(student_profile,"full_name",None,) or "")

    submission_files = (db.query(AssignmentSubmissionFile).filter(AssignmentSubmissionFile.submission_id == submission.id).all())

    files = []
    submitted_files = []
    s3_service = S3Service()

    for file in submission_files:
        files.append(file.file_name)
        try:
            file_url = s3_service.generate_presigned_url(file.file_url)
        except S3StorageError:
            file_url = None
        submitted_files.append({
            "file_name": file.file_name,
            "file_url": file_url,
            "mime_type": file.mime_type,
        })

    submission_status = submission.status

    if hasattr(submission_status,"value",):
        submission_status = (submission_status.value)
    else:
        submission_status = str(submission_status)

    evaluation = (
        db.query(AssignmentEvaluation)
        .filter(AssignmentEvaluation.submission_id == submission.id)
        .order_by(AssignmentEvaluation.created_at.desc()).first())

    if evaluation is None:
        evaluation_status = "PENDING"
    else:
        evaluation_status = evaluation.status
        if hasattr(evaluation_status,"value",):
            evaluation_status = (evaluation_status.value)
        else:
            evaluation_status = str(evaluation_status)

    return {
        "submission_id": str(submission.id),
        "assignment_id": str(assignment.id),
        "assignment_title": (assignment.title),
        "student_id": str(submission.student_profile_id),
        "student_name": student_name,
        "submitted_at": (submission.submitted_at),
        "files": files,
        "submitted_files": submitted_files,
        "submission_status": (submission_status),
        "evaluation_id": (
            str(evaluation.id)
            if evaluation
            else None
        ),
        "evaluation_status": (evaluation_status),
    }


def _get_evaluation(db: Session,evaluation_id: str,) -> AssignmentEvaluation:

    evaluation = (db.query(AssignmentEvaluation).filter(AssignmentEvaluation.id == evaluation_id).first())

    if not evaluation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Assignment evaluation not found.",)
    return evaluation

def _get_teacher_profile(db: Session,current_user: User,) -> TeacherProfile:

    teacher_profile = (db.query(TeacherProfile).filter(TeacherProfile.user_id == current_user.id).first())

    if not teacher_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Teacher profile not found.",)
    return teacher_profile

def _ensure_not_published(evaluation: AssignmentEvaluation) -> None:
    if evaluation.feedback_sent_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Feedback has already been sent to the student and can no longer be edited.",
        )


def _ensure_assignment_owner(evaluation: AssignmentEvaluation, current_user: User) -> None:
    submission = evaluation.submission
    if not submission or not submission.assignment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment submission not found.",
        )
    if str(submission.assignment.created_by) != str(current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to edit this evaluation.",
        )


def _get_feedback(db: Session,evaluation_id: str,):

    return (db.query(AssignmentFeedback).filter(AssignmentFeedback.evaluation_id == evaluation_id).first())

def _to_string_list(value) -> list[str]:
    """
    Normalize feedback fields stored as JSON/list or legacy text.
    """
    if value is None:
        return []

    if isinstance(value, list):
        return [str(item) for item in value]

    if isinstance(value, str):
        return [value]

    return [str(value)]

def send_feedback_to_student_service(
    db: Session,
    evaluation_id: str,
    current_user: User,
):
    # --------------------------------------------------
    # 1. Get evaluation
    # --------------------------------------------------

    evaluation = _get_evaluation(
        db=db,
        evaluation_id=evaluation_id,
    )

    # --------------------------------------------------
    # 2. Get submission
    # --------------------------------------------------

    submission = evaluation.submission

    if not submission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment submission not found.",
        )

    # --------------------------------------------------
    # 3. Get assignment
    # --------------------------------------------------

    assignment = submission.assignment

    if not assignment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment not found.",
        )

    # --------------------------------------------------
    # 4. Check teacher ownership
    # --------------------------------------------------

    if str(assignment.created_by) != str(current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "You are not allowed to send feedback "
                "for this assignment."
            ),
        )

    _ensure_not_published(evaluation)

    # --------------------------------------------------
    # 5. Get student profile
    # --------------------------------------------------

    student_profile = submission.student_profile

    if not student_profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found.",
        )

    # --------------------------------------------------
    # 6. Get student user
    # --------------------------------------------------

    student_user = student_profile.user

    if not student_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student user not found.",
        )

    # --------------------------------------------------
    # 7. Get student name
    # --------------------------------------------------

    student_name = (
        getattr(student_user, "full_name", None)
        or getattr(student_user, "name", None)
        or ""
    )

    # --------------------------------------------------
    # 8. Get student email
    # --------------------------------------------------

    student_email = getattr(
        student_user,
        "email",
        None,
    )

    # --------------------------------------------------
    # 9. Get feedback
    # --------------------------------------------------

    feedback = _get_feedback(
        db=db,
        evaluation_id=evaluation.id,
    )

    # --------------------------------------------------
    # 10. Get score from evaluation
    # --------------------------------------------------

    score_obtained = (
        float(evaluation.marks_obtained)
        if evaluation.marks_obtained is not None
        else 0.0
    )

    maximum_score = (
        float(evaluation.total_marks)
        if evaluation.total_marks is not None
        else 0.0
    )

    percentage = (
        float(evaluation.percentage)
        if evaluation.percentage is not None
        else (
            (score_obtained / maximum_score) * 100
            if maximum_score > 0
            else 0.0
        )
    )

    # A teacher's modified marks replace the AI score, as on the result screen.
    latest_review = (
        db.query(AssignmentTeacherReview)
        .filter(AssignmentTeacherReview.evaluation_id == evaluation.id)
        .order_by(AssignmentTeacherReview.reviewed_at.desc())
        .first()
    )
    review_action = (
        getattr(latest_review.action, "value", latest_review.action)
        if latest_review
        else None
    )
    if review_action == "MODIFY" and latest_review.teacher_marks is not None:
        score_obtained = float(latest_review.teacher_marks)
        percentage = (
            round(score_obtained / maximum_score * 100, 2)
            if maximum_score > 0
            else 0.0
        )

    # --------------------------------------------------
    # 11. Get feedback content from database
    # --------------------------------------------------

    summary = (
        feedback.feedback_text
        if feedback and feedback.feedback_text
        else evaluation.evaluation_summary
        if evaluation.evaluation_summary
        else ""
    )

    strengths = _to_string_list(
        feedback.strengths if feedback else None
    )

    areas_to_improve = _to_string_list(
        feedback.areas_to_improve if feedback else None
    )

    improvement_suggestions = _to_string_list(
        feedback.improvement_suggestions
        if feedback
        else None
    )

    # --------------------------------------------------
    # 12. Create notification message
    # --------------------------------------------------

    notification_message = (
    f'Your assignment "{assignment.title}" '
    f'has been evaluated.\n\n'
    f'You scored '
    f'{score_obtained:g}/{maximum_score:g} '
    f'({percentage:g}%).\n\n'
    f'Feedback:\n'
    f'{summary}\n\n'
    f'Strengths:\n'
    f'{", ".join(strengths)}\n\n'
    f'Areas to Improve:\n'
    f'{", ".join(areas_to_improve)}\n\n'
    f'Suggestions:\n'
    f'{", ".join(improvement_suggestions)}'
    )

    # Lock the evaluation; create_notification commits this with it.
    evaluation.feedback_sent_at = datetime.now()

    # --------------------------------------------------
    # 13. Create IN-APP notification
    # --------------------------------------------------

    notification = create_notification(
        db=db,
        student_profile_id=str(student_profile.id),
        user_id=str(student_user.id),
        notification_type=(
            AINotificationType.ASSIGNMENT_EVALUATION_RESULT
        ),
        assignment_id=str(assignment.id),
        title="Assignment Feedback Available",
        message=notification_message,
    )

    # --------------------------------------------------
    # 14. Track channels
    # --------------------------------------------------

    channels = [
        "IN_APP"
    ]

    # --------------------------------------------------
    # 15. Send EMAIL
    # --------------------------------------------------

    if student_email:

        email_subject = (
            f"Assignment Evaluation Result - "
            f"{assignment.title}"
        )

        email_body = (
            f"Hello {student_name or 'Student'},\n\n"

            f"Your assignment "
            f'"{assignment.title}" '
            f"has been evaluated.\n\n"

            f"Score: "
            f"{score_obtained:g}/"
            f"{maximum_score:g} "
            f"({percentage:g}%)\n\n"

            f"Feedback:\n"
            f"{summary}\n\n"

            f"Strengths:\n"
            f"{strengths}\n\n"

            f"Areas to Improve:\n"
            f"{areas_to_improve}\n\n"

            f"Improvement Suggestions:\n"
            f"{improvement_suggestions}\n\n"

            f"Please log in to the AI E-Learning "
            f"Application to view your detailed "
            f"AI evaluation.\n\n"

            f"Regards,\n"
            f"AI E-Learning Application"
        )

        email_sent = send_email(
            to=student_email,
            subject=email_subject,
            body=email_body,
        )

        if email_sent:
            channels.append("EMAIL")

    # --------------------------------------------------
    # 16. Sent time
    # --------------------------------------------------
    # notification.created_at represents when the
    # in-app notification was created.

    sent_at = notification.created_at

    # --------------------------------------------------
    # 17. Return response
    # --------------------------------------------------

    return {
        "success": True,

        "message": (
            "AI evaluation and feedback have been "
            "shared with the student."
        ),

        "evaluation_id": str(
            evaluation.id
        ),

        "student": {
            "id": str(
                student_profile.id
            ),

            "name": student_name,

            "email": student_email,
        },

        "assignment": {
            "id": str(
                assignment.id
            ),

            "title": assignment.title,
        },

        "score": {
            "obtained": score_obtained,
            "maximum": maximum_score,
            "percentage": percentage,
        },

        "feedback": {
            "summary": summary,

            "strengths": strengths,

            "areas_to_improve": (
                areas_to_improve
            ),

            "improvement_suggestions": (
                improvement_suggestions
            ),
        },

        "channels": channels,

        "sent_at": sent_at,

        "notification_id": (
            str(notification.id)
            if notification
            else None
        ),
    }

# ============================================================
# 2. DETAILED AI FEEDBACK
# ============================================================

def get_detailed_feedback_service(
    db: Session,
    evaluation_id: str,
):
    evaluation = _get_evaluation(
        db,
        evaluation_id,
    )

    submission = evaluation.submission

    if not submission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment submission not found.",
        )

    assignment = submission.assignment

    if not assignment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment not found.",
        )

    student_profile = submission.student_profile

    if not student_profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found.",
        )

    feedback = _get_feedback(
        db,
        evaluation.id,
    )

    # --------------------------------------------------
    # Student
    # --------------------------------------------------

    student_name = ""

    if student_profile.user:
        student_name = (
            getattr(student_profile.user, "full_name", None)
            or getattr(student_profile.user, "name", None)
            or ""
        )

    # --------------------------------------------------
    # Overall evaluation result
    # --------------------------------------------------

    score_obtained = (
        float(evaluation.marks_obtained)
        if evaluation.marks_obtained is not None
        else 0.0
    )

    maximum_score = (
        float(evaluation.total_marks)
        if evaluation.total_marks is not None
        else 0.0
    )

    percentage = (
        float(evaluation.percentage)
        if evaluation.percentage is not None
        else (
            (score_obtained / maximum_score) * 100
            if maximum_score > 0
            else 0.0
        )
    )

    evaluation_status = (
        evaluation.status.value
        if hasattr(evaluation.status, "value")
        else str(evaluation.status)
        if evaluation.status
        else "PENDING"
    )

    # --------------------------------------------------
    # Overall feedback
    # --------------------------------------------------

    summary = (
        evaluation.evaluation_summary
        if evaluation.evaluation_summary
        else feedback.feedback_text
        if feedback and feedback.feedback_text
        else ""
    )

    strengths = _to_string_list(
        feedback.strengths if feedback else None
    )

    areas_to_improve = _to_string_list(
        feedback.areas_to_improve if feedback else None
    )

    improvement_suggestions = _to_string_list(
        feedback.improvement_suggestions
        if feedback
        else None
    )

    # --------------------------------------------------
    # Question-by-question AI feedback
    # --------------------------------------------------

    question_analysis = (
        feedback.question_analysis
        if feedback and feedback.question_analysis
        else []
    )

    if question_analysis and any(
        item.get("student_answer") == "See submitted assignment content."
        for item in question_analysis
        if isinstance(item, dict)
    ):
        try:
            engine = AssignmentEvaluationEngine()
            s3_service = S3Service()
            processed_content = engine.extractor.process(
                student_comment=submission.submission_comment,
                attachments=_build_submission_attachments(
                    submission=submission,
                    s3_service=s3_service,
                ),
            )
            display_request = AssignmentEvaluationInput(
                assignment_id=str(assignment.id),
                title=assignment.title,
                description=assignment.description,
                instructions=_assignment_instructions_to_text(
                    assignment.instructions
                ),
                submission_id=str(submission.id),
                student_id=str(submission.student_profile_id),
                student_comment=submission.submission_comment,
                max_score=maximum_score or DEFAULT_ASSIGNMENT_TOTAL_MARKS,
                template_content=engine.extractor.process(
                    student_comment=None,
                    attachments=_build_assignment_template_attachments(
                        assignment=assignment,
                        s3_service=s3_service,
                    ),
                ),
            )
            parsed_answers = engine.evaluator.question_answers_for(
                display_request,
                processed_content,
            )

            if parsed_answers:
                display_result = engine.evaluator._evaluate_question_answers(
                    request=display_request,
                    question_answers=parsed_answers,
                    extraction_problem=engine.evaluator._has_extraction_problem(
                        processed_content
                    ),
                    total_marks=engine.evaluator.declared_total_marks(
                        display_request,
                        processed_content,
                    ),
                )
                question_analysis = _build_question_analysis(
                    SimpleNamespace(
                        processed_content=processed_content,
                        criteria_scores=display_result["criteria_scores"],
                        incorrect_or_incomplete=display_result[
                            "incorrect_or_incomplete"
                        ],
                    )
                )
            else:
                extracted_answer = _student_answer_excerpt(
                    processed_content
                )
                question_analysis = [
                    {
                        **item,
                        "student_answer": extracted_answer,
                    }
                    if isinstance(item, dict)
                    and item.get("student_answer")
                    == "See submitted assignment content."
                    else item
                    for item in question_analysis
                ]
        except Exception:
            pass

    # --------------------------------------------------
    # Return detailed feedback
    # --------------------------------------------------

    return {
        "evaluation_id": str(evaluation.id),

        "student": {
            "id": str(student_profile.id),
            "name": student_name,
        },

        "assignment": {
            "id": str(assignment.id),
            "title": assignment.title,
        },

        "overall_score": {
            "obtained": score_obtained,
            "maximum": maximum_score,
            "percentage": percentage,
        },

        "evaluation_status": evaluation_status,

        "feedback_sent_at": evaluation.feedback_sent_at,

        "summary": summary,

        "feedback": {
            "feedback_text": summary,
            "strengths": strengths,
            "areas_to_improve": areas_to_improve,
            "improvement_suggestions": improvement_suggestions,
        },

        "question_analysis": question_analysis,

        "key_areas_to_improve": areas_to_improve,

        "recommended_actions": improvement_suggestions,
    }


# ============================================================
# 3. GET TEACHER REVIEW
# ============================================================

def get_teacher_review_service(db: Session,evaluation_id: str,current_user: User,):

    evaluation = _get_evaluation(db,evaluation_id,)

    submission = evaluation.submission

    if not submission:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Assignment submission not found.",)

    assignment = submission.assignment

    if not assignment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Assignment not found.",)

    student_profile = submission.student_profile

    if not student_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="Student profile not found.",)

    teacher_profile = _get_teacher_profile(db,current_user,)

    teacher_review = (
        db.query(AssignmentTeacherReview)
        .filter(
            AssignmentTeacherReview.evaluation_id
            == evaluation.id,

            AssignmentTeacherReview.teacher_id
            == teacher_profile.id,
        )
        .order_by(
            AssignmentTeacherReview.reviewed_at.desc()
        )
        .first()
    )

    student_name = ""

    if student_profile.user:
        student_name = (
            getattr(student_profile.user, "full_name", None)
            or getattr(student_profile.user, "name", None)
            or ""
        )

    score_obtained = (
        float(evaluation.marks_obtained)
        if evaluation.marks_obtained is not None
        else 0.0
    )

    maximum_score = (
        float(evaluation.total_marks)
        if evaluation.total_marks is not None
        else 0.0
    )

    percentage = (
        float(evaluation.percentage)
        if evaluation.percentage is not None
        else (
            (score_obtained / maximum_score) * 100
            if maximum_score > 0
            else 0.0
        )
    )

    evaluation_status = (
        evaluation.status.value
        if hasattr(evaluation.status, "value")
        else str(evaluation.status)
        if evaluation.status
        else "PENDING"
    )

    summary = (
        evaluation.evaluation_summary
        if evaluation.evaluation_summary
        else ""
    )

    return {
        "evaluation_id": evaluation.id,

        "student": {
            "id": student_profile.id,
            "name": student_name,
        },

        "assignment": {
            "id": assignment.id,
            "title": (
                assignment.title
                or "Algebra Practice Worksheet"
            ),
        },

        "submission": {
            "submitted_at": submission.submitted_at,

            "status": (
                submission.status.value
                if hasattr(
                    submission.status,
                    "value",
                )
                else str(submission.status)
                if submission.status
                else "SUBMITTED"
            ),

            "is_late": submission.is_late,
        },

        "ai_result": {
            "score": score_obtained,
            "max_score": maximum_score,
            "percentage": percentage,
            "status": evaluation_status,
            "summary": summary,
        },

        "teacher_review": {
            "teacher_marks": (
                teacher_review.teacher_marks
                if teacher_review
                and teacher_review.teacher_marks is not None
                else score_obtained
            ),

            "teacher_comments": (
                teacher_review.teacher_comments
                if teacher_review
                else None
            ),

            "action": (
                teacher_review.action.value
                if teacher_review
                and hasattr(
                    teacher_review.action,
                    "value",
                )
                else (
                    str(teacher_review.action)
                    if teacher_review
                    and teacher_review.action
                    else None
                )
            ),

            "status": (
                "COMPLETED"
                if teacher_review
                else "PENDING"
            ),

            "reviewed_at": (
                teacher_review.reviewed_at
                if teacher_review
                else None
            ),
        },
    }


# ============================================================
# 4. UPDATE TEACHER REVIEW
# ============================================================

def update_teacher_review_service(
    db: Session,
    evaluation_id: str,
    current_user: User,
    teacher_marks: float | None,
    teacher_comments: str | None,
    action: str | None,
):

    evaluation = _get_evaluation(
        db,
        evaluation_id,
    )

    submission = evaluation.submission

    if not submission:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment submission not found.",
        )

    _ensure_not_published(evaluation)

    teacher_profile = _get_teacher_profile(
        db,
        current_user,
    )

    # --------------------------------------------------------
    # Validate action
    # --------------------------------------------------------

    if action is not None:
        action = action.upper()

        if action not in ["APPROVE", "MODIFY"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Action must be APPROVE or MODIFY."
                ),
            )

    # --------------------------------------------------------
    # Validate marks
    # --------------------------------------------------------

    if teacher_marks is not None:

        if teacher_marks < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Teacher marks cannot be negative.",
            )

        if (
            evaluation.total_marks is not None
            and teacher_marks > evaluation.total_marks
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Teacher marks cannot exceed "
                    "the maximum marks."
                ),
            )

    # --------------------------------------------------------
    # Find existing teacher review
    # --------------------------------------------------------

    teacher_review = (
        db.query(AssignmentTeacherReview)
        .filter(
            AssignmentTeacherReview.evaluation_id
            == evaluation.id,

            AssignmentTeacherReview.teacher_id
            == teacher_profile.id,
        )
        .order_by(
            AssignmentTeacherReview.reviewed_at.desc()
        )
        .first()
    )

    # --------------------------------------------------------
    # Create review if it doesn't exist
    # --------------------------------------------------------

    if not teacher_review:

        teacher_review = AssignmentTeacherReview(
            evaluation_id=evaluation.id,
            teacher_id=teacher_profile.id,
            teacher_marks=(
                teacher_marks
                if teacher_marks is not None
                else evaluation.marks_obtained
            ),
            teacher_comments=teacher_comments,
            action=action,
            reviewed_at=datetime.now(),
        )

        db.add(teacher_review)

    # --------------------------------------------------------
    # Update existing review
    # --------------------------------------------------------

    else:

        if teacher_marks is not None:
            teacher_review.teacher_marks = teacher_marks

        if teacher_comments is not None:
            teacher_review.teacher_comments = (
                teacher_comments
            )

        if action is not None:
            teacher_review.action = action

        teacher_review.reviewed_at = datetime.now()

    db.commit()

    db.refresh(teacher_review)

    return {
        "success": True,

        "message": (
            "Teacher review saved successfully."
        ),

        "evaluation_id": evaluation.id,

        "teacher_review": {
            "teacher_marks": teacher_review.teacher_marks,

            "teacher_comments": (
                teacher_review.teacher_comments
            ),

            "action": (
                teacher_review.action.value
                if hasattr(
                    teacher_review.action,
                    "value",
                )
                else str(teacher_review.action)
                if teacher_review.action
                else None
            ),

            "status": "COMPLETED",

            "reviewed_at": teacher_review.reviewed_at,
        },
    }


# ============================================================
# 5. MANUAL EVALUATION (teacher edits the feedback)
# ============================================================

def update_evaluation_feedback_service(
    db: Session,
    evaluation_id: str,
    current_user: User,
    summary: str,
    strengths: list[str],
    areas_to_improve: list[str],
    improvement_suggestions: list[str],
):
    evaluation = _get_evaluation(db, evaluation_id)
    _ensure_assignment_owner(evaluation, current_user)
    _ensure_not_published(evaluation)

    def clean(items: list[str]) -> list[str]:
        return [item.strip() for item in items if item and item.strip()]

    summary = summary.strip()
    if not summary:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Feedback summary cannot be empty.",
        )

    feedback = _get_feedback(db, evaluation.id)
    if feedback is None:
        feedback = AssignmentFeedback(evaluation_id=evaluation.id)
        db.add(feedback)

    # The details view and the send step read the summary from different
    # columns, so keep both in step.
    evaluation.evaluation_summary = summary
    feedback.feedback_text = summary
    feedback.strengths = clean(strengths)
    feedback.areas_to_improve = clean(areas_to_improve)
    feedback.improvement_suggestions = clean(improvement_suggestions)

    db.commit()

    return get_detailed_feedback_service(db, evaluation.id)


def _assignment_instructions_to_text(
    instructions,
) -> str:
    if instructions is None:
        return ""

    if isinstance(instructions, list):
        return "\n".join(str(item) for item in instructions)

    return str(instructions)


def _download_attachment(
    object_key: str,
    file_name: str | None,
    mime_type: str | None,
    s3_service: S3Service,
) -> AttachmentContent:
    with tempfile.TemporaryDirectory() as tmpdir:
        destination = Path(tmpdir) / Path(
            file_name or "attachment-file"
        ).name
        s3_service.download_file(
            object_key,
            destination,
        )
        file_bytes = destination.read_bytes()

    return AttachmentContent(
        file_name=file_name,
        mime_type=mime_type,
        file_bytes=file_bytes,
    )


def _download_submission_file(
    submission_file: AssignmentSubmissionFile,
    s3_service: S3Service,
) -> AttachmentContent:
    return _download_attachment(
        object_key=submission_file.file_url,
        file_name=submission_file.file_name,
        mime_type=submission_file.mime_type,
        s3_service=s3_service,
    )


TEMPLATE_DOCUMENT_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
TEMPLATE_DOCUMENT_EXTENSIONS = {".pdf", ".docx"}


def _build_assignment_template_attachments(
    assignment: Assignment,
    s3_service: S3Service,
) -> list[AttachmentContent]:
    """The teacher's published PDF/DOCX question documents.

    Students attach the same document with their answers filled in, so the
    evaluator compares the two to find unanswered questions.
    """
    attachments: list[AttachmentContent] = []

    for resource in assignment.resources:
        if not resource.file_key:
            continue

        if (
            resource.mime_type not in TEMPLATE_DOCUMENT_MIME_TYPES
            and Path(resource.name or "").suffix.lower()
            not in TEMPLATE_DOCUMENT_EXTENSIONS
        ):
            continue

        try:
            attachments.append(
                _download_attachment(
                    object_key=resource.file_key,
                    file_name=resource.name,
                    mime_type=resource.mime_type,
                    s3_service=s3_service,
                )
            )
        except Exception:
            # Without the template the submission is still graded on its
            # own content.
            continue

    return attachments


def _build_submission_attachments(
    submission: AssignmentSubmission,
    s3_service: S3Service,
    attachment_overrides: dict[str, list[AttachmentContent]] | None = None,
) -> list[AttachmentContent]:
    if attachment_overrides and submission.id in attachment_overrides:
        return attachment_overrides[submission.id]

    attachments: list[AttachmentContent] = []

    for submission_file in submission.files:
        try:
            attachments.append(
                _download_submission_file(
                    submission_file,
                    s3_service,
                )
            )
        except Exception as exc:
            attachments.append(
                AttachmentContent(
                    file_name=submission_file.file_name,
                    mime_type=submission_file.mime_type,
                    extracted_text=(
                        "[Unable to extract this file during AI "
                        f"evaluation: {exc}]"
                    ),
                )
            )

    return attachments


def _build_peer_submissions(
    db: Session,
    assignment_id: str,
    current_submission_id: str,
    engine: AssignmentEvaluationEngine,
    s3_service: S3Service,
) -> list[tuple[str, str, str]]:
    peers: list[tuple[str, str, str]] = []

    submissions = (
        db.query(AssignmentSubmission)
        .filter(
            AssignmentSubmission.assignment_id == assignment_id,
            AssignmentSubmission.id != current_submission_id,
            AssignmentSubmission.submitted_at.isnot(None),
        )
        .all()
    )

    for peer in submissions:
        attachments = _build_submission_attachments(
            submission=peer,
            s3_service=s3_service,
        )
        processed_content = engine.extractor.process(
            student_comment=peer.submission_comment,
            attachments=attachments,
        )

        if processed_content.strip():
            peers.append(
                (
                    str(peer.id),
                    str(peer.student_profile_id),
                    processed_content,
                )
            )

    return peers


def _student_answer_excerpt(
    processed_content: str,
    limit: int = 1200,
) -> str:
    lines: list[str] = []

    for line in (processed_content or "").splitlines():
        stripped = line.strip()

        if not stripped:
            continue

        if stripped.startswith("### Attached File:"):
            lines.append(stripped.replace("### ", ""))
            continue

        if stripped.startswith("### Student Comment"):
            lines.append("Student Comment:")
            continue

        lines.append(stripped)

    excerpt = "\n".join(lines).strip()

    if not excerpt:
        return "No readable submission text was extracted."

    if len(excerpt) <= limit:
        return excerpt

    return excerpt[:limit].rstrip() + "..."


def _build_question_analysis(
    output,
) -> list[dict]:
    analysis = []
    student_answer = _student_answer_excerpt(
        output.processed_content,
    )

    for criterion in output.criteria_scores:
        max_marks = float(criterion.max_score or 0)
        not_answered = criterion.feedback == NOT_ANSWERED_FEEDBACK
        marks = 0.0 if not_answered else float(criterion.score_awarded or 0)
        criterion_answer = (
            "Not answered"
            if not_answered
            else getattr(criterion, "student_answer", None) or student_answer
        )

        if not_answered:
            status = "NOT_ANSWERED"
        elif max_marks > 0 and marks / max_marks >= 0.7:
            status = "CORRECT"
        else:
            status = "INCORRECT"

        analysis.append(
            {
                "question": criterion.criterion_name,
                "status": status,
                "marks": marks,
                "max_marks": max_marks,
                "student_answer": criterion_answer,
                "correct_answer": getattr(
                    criterion,
                    "correct_answer",
                    None,
                ),
                "ai_feedback": criterion.feedback,
            }
        )

    graded_questions = {entry["question"] for entry in analysis}

    for item in output.incorrect_or_incomplete:
        # Already shown with its marks and feedback as a graded question.
        if item.get("question_or_section") in graded_questions:
            continue

        analysis.append(
            {
                "question": str(
                    item.get("question_or_section")
                    or "Incomplete section"
                ),
                "status": "INCORRECT",
                "marks": 0.0,
                "max_marks": 0.0,
                "student_answer": str(
                    item.get("student_answer")
                    or student_answer
                ),
                "correct_answer": item.get("correct_answer"),
                "ai_feedback": str(
                    item.get("explanation")
                    or "The response was incomplete or incorrect."
                ),
            }
        )

    return analysis


def _similarity_details_json(
    output,
) -> str:
    return json.dumps(
        {
            "matches": [
                {
                    "submission_id": match.submission_id,
                    "student_id": match.student_id,
                    "similarity_percentage": (
                        match.similarity_percentage
                    ),
                    "overlap_summary": match.overlap_summary,
                }
                for match in output.similarity.matches
            ]
        }
    )


def evaluate_assignment_submission_service(
    db: Session,
    submission_id: str,
    current_user: User | None = None,
    attachment_overrides: dict[str, list[AttachmentContent]] | None = None,
    raise_on_failure: bool = True,
):
    submission = (
        db.query(AssignmentSubmission)
        .filter(AssignmentSubmission.id == submission_id)
        .first()
    )

    if submission is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Submission not found.",
        )

    assignment = submission.assignment

    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment not found.",
        )

    if (
        current_user is not None
        and str(assignment.created_by) != str(current_user.id)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to evaluate this submission.",
        )

    if current_user is not None and any(
        e.feedback_sent_at is not None for e in submission.evaluations
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Feedback has already been sent to the student and can no longer be edited.",
        )

    evaluation = AssignmentEvaluation(
        submission_id=submission.id,
        status=AssignmentEvaluationStatus.PROCESSING,
    )
    db.add(evaluation)

    previous_status = submission.status
    submission.status = AssignmentSubmissionStatus.EVALUATING
    db.flush()

    engine = AssignmentEvaluationEngine()
    s3_service = S3Service()

    try:
        attachments = _build_submission_attachments(
            submission=submission,
            s3_service=s3_service,
            attachment_overrides=attachment_overrides,
        )
        peer_submissions = _build_peer_submissions(
            db=db,
            assignment_id=assignment.id,
            current_submission_id=submission.id,
            engine=engine,
            s3_service=s3_service,
        )

        evaluation_input = AssignmentEvaluationInput(
            assignment_id=str(assignment.id),
            title=assignment.title,
            description=assignment.description,
            instructions=_assignment_instructions_to_text(
                assignment.instructions
            ),
            submission_id=str(submission.id),
            student_id=str(submission.student_profile_id),
            student_comment=submission.submission_comment,
            attachments=attachments,
            max_score=DEFAULT_ASSIGNMENT_TOTAL_MARKS,
            peer_submissions=peer_submissions,
            template_attachments=_build_assignment_template_attachments(
                assignment=assignment,
                s3_service=s3_service,
            ),
        )

        output = engine.evaluate(evaluation_input)

        evaluation.status = AssignmentEvaluationStatus.COMPLETED
        evaluation.total_marks = output.total_marks
        evaluation.marks_obtained = output.marks_obtained
        evaluation.percentage = output.percentage
        evaluation.evaluation_summary = output.summary
        evaluation.processed_at = datetime.now()

        db.add(
            AssignmentFeedback(
                evaluation_id=evaluation.id,
                feedback_text=output.summary,
                strengths=output.strengths,
                areas_to_improve=output.weak_areas,
                improvement_suggestions=(
                    output.improvement_suggestions
                ),
                question_analysis=_build_question_analysis(output),
            )
        )

        db.add(
            AssignmentSimilarityResult(
                evaluation_id=evaluation.id,
                similarity_percentage=(
                    output.similarity.highest_similarity_percentage
                ),
                threshold_percentage=(
                    output.similarity.threshold_percentage
                ),
                is_flagged=output.similarity.is_flagged,
                details=_similarity_details_json(output),
                checked_at=datetime.now(),
            )
        )

        submission.status = AssignmentSubmissionStatus.EVALUATED

        db.commit()
        db.refresh(evaluation)

        return {
            "success": True,
            "message": "Assignment submission evaluated successfully.",
            "evaluation_id": str(evaluation.id),
            "submission_id": str(submission.id),
            "assignment_id": str(assignment.id),
            "score": {
                "obtained": float(output.marks_obtained),
                "maximum": float(output.total_marks),
                "percentage": float(output.percentage),
            },
            "feedback": {
                "summary": output.summary,
                "strengths": output.strengths,
                "areas_to_improve": output.weak_areas,
                "improvement_suggestions": (
                    output.improvement_suggestions
                ),
            },
            "similarity": {
                "highest_similarity_percentage": (
                    output.similarity.highest_similarity_percentage
                ),
                "threshold_percentage": (
                    output.similarity.threshold_percentage
                ),
                "is_flagged": output.similarity.is_flagged,
                "matches_count": len(output.similarity.matches),
            },
            "teacher_review_required": (
                output.similarity.is_flagged
            ),
        }

    except Exception as exc:
        evaluation.status = AssignmentEvaluationStatus.FAILED
        evaluation.evaluation_summary = str(exc)
        evaluation.processed_at = datetime.now()
        submission.status = previous_status
        db.commit()

        if raise_on_failure:
            if isinstance(exc, AIEvaluationUnavailable):
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=str(exc),
                ) from exc

            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=(
                    "Unable to evaluate assignment submission."
                ),
            ) from exc

        return {
            "success": False,
            "message": "Assignment submission was saved, but AI evaluation failed.",
            "error": str(exc),
            "submission_id": str(submission.id),
            "evaluation_id": str(evaluation.id),
        }


# ==========================================================
# 2.1 Send pending submission reminders
# ==========================================================

def send_pending_submission_reminders(
    db: Session,
    assignment_id: str,
    current_user: User,
    student_profile_id: str | None = None,
):
    """Remind students who have not submitted; only `student_profile_id`
    when given."""

    assignment = (
        db.query(Assignment)
        .filter(
            Assignment.id == assignment_id
        )
        .first()
    )

    if assignment is None:
        raise HTTPException(
            status_code=404,
            detail="Assignment not found.",
        )
    
    if str(assignment.created_by) != str(current_user.id):
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to access this assignment.",
        )
    # Direct recipients and members of assigned groups, matching the
    # students listed on the submissions page.
    recipient_student_ids = set(
        get_assignment_student_context(db, assignment_id)
    )

    submissions = (
        db.query(AssignmentSubmission)
        .filter(
            AssignmentSubmission.assignment_id
            == assignment_id
        )
        .all()
    )

    submitted_student_ids = {
        str(submission.student_profile_id)
        for submission in submissions
        if submission.submitted_at is not None
    }

    pending_student_ids = (
        recipient_student_ids
        - submitted_student_ids
    )

    if student_profile_id is not None:
        resolved_student_profile_id = _resolve_student_profile_id(
            db=db,
            student_identifier=student_profile_id,
        )

        if (
            resolved_student_profile_id is None
            or resolved_student_profile_id not in recipient_student_ids
        ):
            raise HTTPException(
                status_code=404,
                detail="This student is not assigned to this assignment.",
            )

        if resolved_student_profile_id not in pending_student_ids:
            raise HTTPException(
                status_code=400,
                detail="This student has nothing pending to be reminded about.",
            )

        pending_student_ids = {resolved_student_profile_id}

    notifications = []

    for student_profile_id in pending_student_ids:

        notification = create_notification(
            db=db,
            student_profile_id=student_profile_id,
            user_id=None,  # Assuming user_id is not required for this notification
            notification_type=AINotificationType.ASSIGNMENT_REMINDER,
            assignment_id=str(assignment.id),
            commit=False,
            title="Assignment Submission Reminder",
            message=(
                f'You have not submitted the assignment '
                f'"{assignment.title}" yet. '
                f'Please submit it before the deadline.'
            ),
        )

        notifications.append(notification)

    db.commit()

    return {
        "success": True,
        "message": (
            "Pending submission reminders sent successfully."
        ),
        "assignment_id": str(assignment.id),
        "total_students": len(recipient_student_ids),
        "submitted_students": len(submitted_student_ids),
        "pending_students": len(pending_student_ids),
        "notifications_sent": len(notifications),
    }
