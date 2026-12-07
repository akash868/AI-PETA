"""
Notification endpoints shared by every role (student, teacher, parent, admin).

Notifications are created only by the backend when something happens
(assignment submitted, class scheduled, ...), never through this API, so one
user can't post notifications into another user's inbox.
"""
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.enums import AINotificationType
from app.models.ai_notification_model import AINotification
from app.models.user_model import User
from app.schemas.ai_recommendation_schema import NotificationResponse
from app.services.ai_notification_service import (
    count_unread,
    get_owned_notification,
    owned_notifications,
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


class NotificationPage(BaseModel):
    notifications: list[NotificationResponse]
    total: int
    unread_count: int
    page: int
    page_size: int


def _get_or_404(db: Session, user: User, notification_id: UUID) -> AINotification:
    notification = get_owned_notification(db, user, notification_id)
    if notification is None:
        # Same answer for "doesn't exist" and "not yours", so ids can't be probed.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found.")
    return notification


@router.get("", response_model=NotificationPage)
def list_notifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    unread_only: bool = False,
    notification_type: AINotificationType | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = owned_notifications(db, user)
    if unread_only:
        query = query.filter(AINotification.is_read.is_(False))
    if notification_type is not None:
        query = query.filter(AINotification.notification_type == notification_type)

    return {
        "notifications": query.order_by(AINotification.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all(),
        "total": query.count(),
        "unread_count": count_unread(db, user),
        "page": page,
        "page_size": page_size,
    }


@router.get("/unread-count")
def unread_count(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"unread_count": count_unread(db, user)}


@router.patch("/mark-all-read")
def mark_all_read(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    count = (
        owned_notifications(db, user)
        .filter(AINotification.is_read.is_(False))
        .update({"is_read": True, "read_at": now}, synchronize_session=False)
    )
    db.commit()
    return {"message": "All notifications marked as read.", "count": count}


@router.delete("")
def delete_all(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    count = owned_notifications(db, user).delete(synchronize_session=False)
    db.commit()
    return {"message": "All notifications deleted.", "count": count}


@router.get("/{notification_id}", response_model=NotificationResponse)
def get_notification(
    notification_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return _get_or_404(db, user, notification_id)


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
def mark_read(
    notification_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    notification = _get_or_404(db, user, notification_id)
    if not notification.is_read:
        notification.is_read = True
        notification.read_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
        db.refresh(notification)
    return notification


@router.delete("/{notification_id}")
def delete_notification(
    notification_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    db.delete(_get_or_404(db, user, notification_id))
    db.commit()
    return {"message": "Notification deleted.", "notification_id": str(notification_id)}
