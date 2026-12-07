import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.enums import AINotificationType
from app.models.ai_notification_model import AINotification
from app.models.user_model import User

logger = logging.getLogger(__name__)


# Student pages for types that aren't tied to one record.
_STUDENT_TYPE_ROUTES = {
    AINotificationType.NEW_RECOMMENDATION: "/student/my-learning/recommendations",
    AINotificationType.LEARNING_PATH_UPDATED: "/student/my-learning/personalized-path",
    AINotificationType.SKILL_GAP_UPDATED: "/student/my-learning/skill-gap",
    AINotificationType.DIFFICULTY_UPDATED: "/student/my-learning/adaptive",
    AINotificationType.QUIZ_FEEDBACK: "/student/assessments",
    AINotificationType.LEARNING_ACTIVITY_REMINDER: "/student/my-learning",
    AINotificationType.RECORDING_AVAILABLE: "/student/live-classes",
}


def resolve_target_route(
    notification_type: AINotificationType,
    *,
    for_student: bool,
    assignment_id: str | None = None,
    live_class_id: str | None = None,
    group_id: str | None = None,
) -> str | None:
    """
    The one place that maps a notification to the page it opens. The frontend
    follows this route only when it matches the viewer's role, and the target
    page's own API still checks the viewer may see that record.
    """
    if for_student:
        if assignment_id:
            return f"/student/assignments/{assignment_id}"
        if live_class_id and notification_type != AINotificationType.CLASS_CANCELLED:
            return f"/student/live-classes/{live_class_id}/join"
        if live_class_id:
            return "/student/live-classes"
        return _STUDENT_TYPE_ROUTES.get(notification_type)

    if assignment_id:
        return f"/teacher/assignments/{assignment_id}"
    if live_class_id or notification_type == AINotificationType.RECORDING_AVAILABLE:
        # ponytail: no per-class teacher page exists yet; point here once one does.
        return "/teacher/live-classes"
    # Group notifications
    if group_id:
        return f"/teacher/student-analytics/classes/{group_id}"
    return None


def create_notification(
    db: Session,
    student_profile_id: str | None,
    user_id: str | None,
    notification_type: AINotificationType,
    title: str,
    message: str,
    assignment_id: str | None = None,
    commit: bool = True,
    live_class_id: str | None = None,
    group_id: str | None = None,
    target_route: str | None = None,
):
    """
    Supports both student and teacher notifications.

    Student:
        student_profile_id = student profile ID
        user_id = student user ID

    Teacher:
        student_profile_id = None
        user_id = teacher user ID

    commit=False allows bulk notification creation.
    target_route overrides the resolved route when the caller knows a more
    exact record (e.g. one submission rather than the whole assignment).
    """

    if student_profile_id is None and user_id is None:
        raise ValueError(
            "Either student_profile_id or user_id must be provided."
        )

    notification = AINotification(
        target_route=target_route
        or resolve_target_route(
            notification_type,
            for_student=student_profile_id is not None,
            assignment_id=assignment_id,
            live_class_id=live_class_id,
            group_id=group_id,
        ),
        student_profile_id=(
            str(student_profile_id)
            if student_profile_id is not None
            else None
        ),
        user_id=str(user_id) if user_id is not None else None,
        notification_type=notification_type,
        live_class_id=live_class_id,
        title=title,
        message=message,
        is_read=False,
        assignment_id=assignment_id,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )

    db.add(notification)

    if commit:
        db.commit()
        db.refresh(notification)

    return notification


def notify_teacher(
    db: Session,
    teacher_user_id: str | None,
    notification_type: AINotificationType,
    title: str,
    message: str,
    assignment_id: str | None = None,
    target_route: str | None = None,
) -> None:
    """
    Best effort: call it after the student's own work is committed. A failed
    notification is logged and rolled back, never surfaced to the student.
    """
    if not teacher_user_id:
        return
    try:
        create_notification(
            db=db,
            student_profile_id=None,
            user_id=str(teacher_user_id),
            notification_type=notification_type,
            title=title,
            message=message,
            assignment_id=assignment_id,
            target_route=target_route,
        )
    except Exception:
        db.rollback()
        logger.exception("Could not notify teacher %s (%s).", teacher_user_id, notification_type)


# =========================================================
# STUDENT NOTIFICATIONS
# =========================================================

def get_notifications(
    db: Session,
    student_profile_id: str,
):
    student_profile_id = str(student_profile_id)

    return (
        db.query(AINotification)
        .filter(
            AINotification.student_profile_id == student_profile_id
        )
        .order_by(AINotification.created_at.desc())
        .all()
    )


def mark_notification_as_read(
    db: Session,
    student_profile_id: str,
    notification_id: UUID,
):
    notification = (
        db.query(AINotification)
        .filter(
            AINotification.id == str(notification_id),
            AINotification.student_profile_id == str(student_profile_id),
        )
        .first()
    )

    if notification is None:
        return None

    notification.is_read = True

    db.commit()
    db.refresh(notification)

    return notification


def mark_all_notifications_as_read(
    db: Session,
    student_profile_id: str,
):
    notifications = (
        db.query(AINotification)
        .filter(
            AINotification.student_profile_id == str(student_profile_id),
            AINotification.is_read.is_(False),
        )
        .all()
    )

    for notification in notifications:
        notification.is_read = True

    db.commit()

    return notifications


def delete_notification(
    db: Session,
    student_profile_id: str,
    notification_id: UUID,
):
    notification = (
        db.query(AINotification)
        .filter(
            AINotification.id == str(notification_id),
            AINotification.student_profile_id == str(student_profile_id),
        )
        .first()
    )

    if notification is None:
        return None

    db.delete(notification)
    db.commit()

    return notification


def delete_all_notifications(
    db: Session,
    student_profile_id: str,
):
    notifications = (
        db.query(AINotification)
        .filter(
            AINotification.student_profile_id == str(student_profile_id)
        )
        .all()
    )

    for notification in notifications:
        db.delete(notification)

    db.commit()


# =========================================================
# TEACHER / USER NOTIFICATIONS
# =========================================================

def get_user_notifications(
    db: Session,
    user_id: str,
):
    """
    Retrieves notifications belonging to an authenticated user.
    The router must verify that the user has the teacher role.
    """
    return (
        db.query(AINotification)
        .filter(
            AINotification.user_id == str(user_id)
        )
        .order_by(AINotification.created_at.desc())
        .all()
    )


def mark_user_notification_as_read(
    db: Session,
    user_id: str,
    notification_id: UUID,
):
    notification = (
        db.query(AINotification)
        .filter(
            AINotification.id == str(notification_id),
            AINotification.user_id == str(user_id),
        )
        .first()
    )

    if notification is None:
        return None

    notification.is_read = True

    db.commit()
    db.refresh(notification)

    return notification


def mark_all_user_notifications_as_read(
    db: Session,
    user_id: str,
):
    notifications = (
        db.query(AINotification)
        .filter(
            AINotification.user_id == str(user_id),
            AINotification.is_read.is_(False),
        )
        .all()
    )

    for notification in notifications:
        notification.is_read = True

    db.commit()

    return notifications


def delete_user_notification(
    db: Session,
    user_id: str,
    notification_id: UUID,
):
    notification = (
        db.query(AINotification)
        .filter(
            AINotification.id == str(notification_id),
            AINotification.user_id == str(user_id),
        )
        .first()
    )

    if notification is None:
        return None

    db.delete(notification)
    db.commit()

    return notification


def delete_all_user_notifications(
    db: Session,
    user_id: str,
):
    notifications = (
        db.query(AINotification)
        .filter(
            AINotification.user_id == str(user_id)
        )
        .all()
    )

    for notification in notifications:
        db.delete(notification)

    db.commit()

    return len(notifications)

# =========================================================
# ANY ROLE: notifications owned by the current user
# =========================================================

def owned_notifications(db: Session, user: User):
    """
    Every notification addressed to this user, whichever way it was sent:
    by user_id (teachers, and some student ones) or by student profile.
    All /notifications endpoints start here, so a user can never read,
    change or delete anyone else's notification.
    """
    owner = AINotification.user_id == str(user.id)
    if user.student_profile is not None:
        owner = or_(owner, AINotification.student_profile_id == str(user.student_profile.id))
    return db.query(AINotification).filter(owner)


def get_owned_notification(db: Session, user: User, notification_id: UUID):
    return owned_notifications(db, user).filter(AINotification.id == str(notification_id)).first()


def count_unread(db: Session, user: User) -> int:
    return owned_notifications(db, user).filter(AINotification.is_read.is_(False)).count()
