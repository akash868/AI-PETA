
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import (
    get_current_active_student,
    get_current_user,
    get_current_role_name,
)
from app.models.user_model import User
from app.schemas.student_live_class_schema import (
    StudentLiveClassListResponse,
    StudentRecordingResponse,
    StudentReminderRequest,
    StudentReminderResponse,
    TeacherRecordedClassesResponse,
)
from app.services.student_live_class_service import (
    create_live_class_reminder,
    get_recording_details,
    get_student_live_classes,
    cancel_live_class_reminder,
    delete_teacher_recording,
)

from fastapi import Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user_model import User
from app.services.student_live_class_service import (
    get_teacher_recorded_classes,
)


router = APIRouter(
    prefix="/student/live-classes",
    tags=["Student Live Classes"],
)


# ---------------------------------------------------------
# 1. List student live classes
# GET /student/live-classes?filter=all
# ---------------------------------------------------------
@router.get(
    "",
    response_model=StudentLiveClassListResponse,
)
def list_student_live_classes(
    filter_by: Literal[
        "all",
        "live_now",
        "upcoming",
        "completed",
        "recordings",
    ] = Query(default="all", alias="filter"),
    current_user: User = Depends(get_current_active_student),
    db: Session = Depends(get_db),
):
    return get_student_live_classes(
        db=db,
        user=current_user,
        filter_by=filter_by,
    )


# ---------------------------------------------------------
# 2. Get recording details and playback URL
# GET /student/live-classes/recordings/{recording_id}
#
# Supports students and teachers through the same endpoint.
# ---------------------------------------------------------
@router.get(
    "/recordings/{recording_id}",
    response_model=StudentRecordingResponse,
)
def get_live_class_recording(
    recording_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user_role = get_current_role_name(current_user)

    if user_role not in {"student", "teacher"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only students and teachers can access recordings.",
        )

    return get_recording_details(
        db=db,
        user=current_user,
        recording_id=recording_id,
    )


@router.delete("/recordings/{recording_id}")
def delete_live_class_recording(
    recording_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return delete_teacher_recording(db=db, user=current_user, recording_id=recording_id)


# ---------------------------------------------------------
# 3. Create or update a reminder for a live class
# POST /student/live-classes/{class_id}/reminders
# ---------------------------------------------------------
@router.post(
    "/{class_id}/reminders",
    response_model=StudentReminderResponse,
    status_code=status.HTTP_201_CREATED,
)
def set_student_live_class_reminder(
    class_id: str,
    request: StudentReminderRequest,
    current_user: User = Depends(get_current_active_student),
    db: Session = Depends(get_db),
):
    return create_live_class_reminder(
        db=db,
        user=current_user,
        class_id=class_id,
        remind_before_minutes=request.remind_before_minutes,
    )


@router.delete("/{class_id}/reminders")
def delete_student_live_class_reminder(
    class_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return cancel_live_class_reminder(
        db=db,
        user=current_user,
        class_id=class_id,
    )


@router.get(
    "/recordings",
    response_model=TeacherRecordedClassesResponse,
)
def get_teacher_recordings(
    filter_by: Literal["all", "recent", "most_viewed"] = Query(
        default="all",
        alias="filter",
        pattern="^(all|recent|most_viewed)$",
    ),
    search: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Return the authenticated teacher's recorded classes
    and dashboard summary statistics.
    """

    role_name = (
        current_user.role.name.strip().lower()
        if current_user.role
        else ""
    )

    if role_name != "teacher":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only teachers can access this endpoint.",
        )

    return get_teacher_recorded_classes(
        db=db,
        user=current_user,
        filter_by=filter_by,
        search=search,
    )
