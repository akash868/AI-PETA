from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db

from app.schemas.assignment_deadline_schema import (
    AssignmentDeadlineResponse,
)

from app.services.assignment_deadline_service import (
    get_assignment_deadline,
    send_deadline_reminder_notifications,
    send_upcoming_assignment_notifications,
)


router = APIRouter(
    prefix="/assignments",
    tags=["Assignment Deadline"],
)


@router.get(
    "/{assignment_id}/deadline",
    response_model=AssignmentDeadlineResponse,
)
def get_deadline(
    assignment_id: str,
    db: Session = Depends(get_db),
):
    return get_assignment_deadline(
        db=db,
        assignment_id=assignment_id,
    )


# ==========================================================
# 2. SEND UPCOMING DEADLINE NOTIFICATIONS
# ==========================================================

@router.post(
    "/deadline-notifications/upcoming",
)
def send_upcoming_notifications(
    db: Session = Depends(get_db),
):
    return send_upcoming_assignment_notifications(
        db=db,
    )


@router.post(
    "/deadline-notifications/reminder",
)
def send_deadline_reminders(
    db: Session = Depends(get_db),
):
    return send_deadline_reminder_notifications(
        db=db,
    )