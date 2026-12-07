from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Security,
    status,
)

from sqlalchemy.orm import Session

from app.core.database import get_db

from app.core.dependencies import (
    get_current_active_teacher,
)

from app.models.user_model import User

from app.schemas.ai_recommendation_schema import (
    NotificationResponse,
    TeacherNotificationListResponse,
)

from app.services.ai_notification_service import (
    get_user_notifications as service_get_user_notifications,
    mark_user_notification_as_read as service_mark_user_notification_as_read,
    mark_all_user_notifications_as_read as service_mark_all_user_notifications_as_read,
    delete_user_notification as service_delete_user_notification,
    delete_all_user_notifications as service_delete_all_user_notifications,
)


router = APIRouter(
    prefix="/teacher/notifications",
    tags=["Teacher Notifications"],
)


# =========================================================
# GET TEACHER NOTIFICATIONS
# =========================================================

@router.get(
    "",
    response_model=TeacherNotificationListResponse,
)
def get_teacher_notifications(
    db: Session = Depends(get_db),
    current_user: User = Security(
        get_current_active_teacher
    ),
):
    
    notifications = service_get_user_notifications(
        db=db,
        user_id=str(current_user.id),
    )
    
    total = len(notifications)

    unread_count = sum(
        1
        for notification in notifications
        if not notification.is_read
    )

    return {
        "notifications": notifications,
        "total": total,
        "unread_count": unread_count,
    }


# =========================================================
# MARK SINGLE NOTIFICATION AS READ
# =========================================================

@router.patch(
    "/{notification_id}/read",
    response_model=NotificationResponse,
)
def mark_teacher_notification_as_read(
    notification_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Security(
        get_current_active_teacher
    ),
):

    notification = service_mark_user_notification_as_read(
        db=db,
        user_id=str(current_user.id),
        notification_id=notification_id,
    )

    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        )

    return notification


# =========================================================
# MARK ALL NOTIFICATIONS AS READ
# =========================================================

@router.patch(
    "/read-all",
)
def mark_all_teacher_notifications_as_read(
    db: Session = Depends(get_db),
    current_user: User = Security(
        get_current_active_teacher
    ),
):

    notifications = service_mark_all_user_notifications_as_read(
        db=db,
        user_id=str(current_user.id),
    )

    return {
        "message": "All notifications marked as read.",
        "count": len(notifications),
    }


# =========================================================
# DELETE SINGLE NOTIFICATION
# =========================================================

@router.delete(
    "/{notification_id}",
)
def delete_teacher_notification(
    notification_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Security(
        get_current_active_teacher
    ),
):

    notification = service_delete_user_notification(
        db=db,
        user_id=str(current_user.id),
        notification_id=notification_id,
    )

    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        )

    return {
        "message": "Notification deleted successfully.",
        "notification_id": str(notification_id),
    }


# =========================================================
# DELETE ALL NOTIFICATIONS
# =========================================================

@router.delete(
    "",
)
def delete_all_teacher_notifications(
    db: Session = Depends(get_db),
    current_user: User = Security(
        get_current_active_teacher
    ),
):

    count = service_delete_all_user_notifications(
        db=db,
        user_id=str(current_user.id),
    )

    return {
        "message": "All notifications deleted successfully.",
        "count": count,
    }