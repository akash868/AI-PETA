from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.assignment_model import Assignment, AssignmentStatus
from app.models.assignment_recipient_model import AssignmentRecipient
from app.models.assignment_submission_model import AssignmentSubmission

from app.core.enums import AINotificationType

from app.services.ai_notification_service import (
    create_notification,
)


def get_assignment_deadline(db: Session,assignment_id: str,):

    assignment = (db.query(Assignment).filter(Assignment.id == assignment_id).first())

    if assignment is None:
        raise HTTPException(status_code=404,detail="Assignment not found.",)

    current_time = datetime.now()

    if current_time >= assignment.due_at:
        remaining_seconds = 0
        remaining_text = "Deadline passed"

    else:
        remaining_seconds = int((assignment.due_at - current_time).total_seconds())
        days = remaining_seconds // 86400
        hours = (
            remaining_seconds % 86400
        ) // 3600
        minutes = (
            remaining_seconds % 3600
        ) // 60

        if days > 0:
            remaining_text = (
                f"{days} Day"
                f"{'s' if days != 1 else ''} "
                f"{hours} Hour"
                f"{'s' if hours != 1 else ''} "
                "remaining"
            )

        elif hours > 0:
            remaining_text = (
                f"{hours} Hour"
                f"{'s' if hours != 1 else ''} "
                f"{minutes} Minute"
                f"{'s' if minutes != 1 else ''} "
                "remaining"
            )

        elif minutes > 0:
            remaining_text = (
                f"{minutes} Minute"
                f"{'s' if minutes != 1 else ''} "
                "remaining"
            )

        else:
            remaining_text = (
                "Less than 1 minute remaining"
            )

    return {
        "assignment_id": str(assignment.id),
        "due_at": assignment.due_at,
        "remaining_seconds": remaining_seconds,
        "remaining_text": remaining_text,
    }


def send_upcoming_assignment_notifications(
    db: Session,
):
    current_time = datetime.now()

    assignments = (
        db.query(Assignment)
        .filter(
            Assignment.due_at > current_time,
            # Drafts are not visible to students yet.
            Assignment.status == AssignmentStatus.PUBLISHED,
        )
        .all()
    )

    notifications_sent = 0

    for assignment in assignments:

        recipients = (
            db.query(AssignmentRecipient)
            .filter(
                AssignmentRecipient.assignment_id
                == assignment.id
            )
            .all()
        )

        submissions = (
            db.query(AssignmentSubmission)
            .filter(
                AssignmentSubmission.assignment_id
                == assignment.id
            )
            .all()
        )

        submitted_student_ids = {
            str(
                submission.student_profile_id
            )
            for submission in submissions
            if submission.submitted_at is not None
        }

        remaining_seconds = int(
            (
                assignment.due_at
                - current_time
            ).total_seconds()
        )

        days = remaining_seconds // 86400

        hours = (
            remaining_seconds % 86400
        ) // 3600

        minutes = (
            remaining_seconds % 3600
        ) // 60


        if days > 0:

            remaining_text = (
                f"{days} day"
                f"{'s' if days != 1 else ''}"
            )

        elif hours > 0:

            remaining_text = (
                f"{hours} hour"
                f"{'s' if hours != 1 else ''}"
            )

        else:

            remaining_text = (
                f"{minutes} minute"
                f"{'s' if minutes != 1 else ''}"
            )

        for recipient in recipients:

            if recipient.student_profile_id is None:
                continue

            student_profile_id = str(
                recipient.student_profile_id
            )

            if (
                student_profile_id
                in submitted_student_ids
            ):
                continue

            create_notification(
                db=db,
                student_profile_id=student_profile_id,
                user_id=None,  # Assuming user_id is not required for this notification
                notification_type=(
                    AINotificationType.ASSIGNMENT_UPCOMING
                ),
                assignment_id=str(assignment.id),
                commit=False,
                title="Upcoming Assignment",
                message=(
                    f'Your assignment '
                    f'"{assignment.title}" '
                    f'is due in '
                    f'{remaining_text}.'
                ),
            )

            notifications_sent += 1

    db.commit()

    return {
        "success": True,
        "message": (
            "Upcoming assignment notifications "
            "processed successfully."
        ),
        "assignments_checked": len(
            assignments
        ),
        "notifications_sent": notifications_sent,
    }


def send_deadline_reminder_notifications(
    db: Session,
):
    """
    Create one notification for students whose
    assignment is due within the next 24 hours.

    Students who already submitted are skipped.
    Assignments without deadlines are skipped.
    """

    current_time = datetime.now()

    reminder_limit = (
        current_time
        + timedelta(hours=24)
    )

    assignments = (
        db.query(Assignment)
        .filter(
            Assignment.due_at > current_time,
            Assignment.due_at <= reminder_limit,
        )
        .all()
    )

    notifications_sent = 0
    notifications_skipped = 0

    for assignment in assignments:

        recipients = (
            db.query(AssignmentRecipient)
            .filter(
                AssignmentRecipient.assignment_id
                == assignment.id
            )
            .all()
        )

        if not recipients:
            continue

        submissions = (
            db.query(AssignmentSubmission)
            .filter(
                AssignmentSubmission.assignment_id
                == assignment.id
            )
            .all()
        )

        submitted_student_ids = {
            str(
                submission.student_profile_id
            )
            for submission in submissions
            if (
                submission.student_profile_id is not None
                and submission.submitted_at is not None
            )
        }

        due_text = assignment.due_at.strftime(
            "%d %b %Y | %I:%M %p"
        )

        for recipient in recipients:

            if recipient.student_profile_id is None:
                continue

            student_profile_id = str(
                recipient.student_profile_id
            )

            if student_profile_id in submitted_student_ids:
                notifications_skipped += 1
                continue

            notification = create_notification(
                db=db,
                student_profile_id=student_profile_id,
                user_id=None,  # Assuming user_id is not required for this notification
                notification_type=(
                    AINotificationType.ASSIGNMENT_REMINDER
                ),
                assignment_id=str(assignment.id),
                commit=False,
                title="Deadline Reminder",
                message=(
                    f'Your assignment '
                    f'"{assignment.title}" '
                    f'is due within 24 hours.\n\n'
                    f'Due: {due_text}\n\n'
                    f'Please submit it before '
                    f'the deadline.'
                ),
            )

            if notification:
                notifications_sent += 1

    db.commit()

    return {
        "success": True,
        "message": (
            "Deadline reminder notifications "
            "processed successfully."
        ),
        "assignments_checked": len(assignments),
        "notifications_sent": notifications_sent,
        "notifications_skipped": notifications_skipped,
    }