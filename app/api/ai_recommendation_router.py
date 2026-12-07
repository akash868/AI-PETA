from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Security,
    status,
)

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db

from app.core.dependencies import (
    get_current_active_student,
)

from app.core.enums import AINotificationType

from app.models.student_profile_model import (
    StudentProfile,
)

from app.models.user_model import User

from app.schemas.ai_recommendation_schema import (
    RecommendationResponse,
    RecommendationUpdateListResponse,
    NotificationListResponse,
    NotificationResponse,
    LearningPathResponse,
    DifficultyLevelResponse,
)

from app.services.ai_notification_service import (
    get_notifications as service_get_notifications,
    mark_notification_as_read as service_mark_notification_as_read,
    mark_all_notifications_as_read as service_mark_all_notifications_as_read,
    delete_notification as service_delete_notification,
    delete_all_notifications as service_delete_all_notifications,
)

from app.services.ai_recommendation_service import (
    AIRecommendationService,
)


router = APIRouter(
    prefix="/student/ai-recommendations",
    tags=["Student AI Recommendations"],
)


RECOMMENDATION_NOTIFICATION_TYPES = {
    AINotificationType.NEW_RECOMMENDATION,
}


ACTION_REQUIRED_NOTIFICATION_TYPES = {
    AINotificationType.SKILL_GAP_UPDATED,
    AINotificationType.DIFFICULTY_UPDATED,
    AINotificationType.QUIZ_FEEDBACK,
    AINotificationType.LEARNING_ACTIVITY_REMINDER,
    AINotificationType.ASSIGNMENT_ASSIGNED,
    AINotificationType.ASSIGNMENT_REMINDER,
    AINotificationType.ASSIGNMENT_OVERDUE,
    AINotificationType.ASSIGNMENT_UPCOMING,
}


def get_student_profile_id(
    current_user: User,
    db: Session,
) -> str:

    result = db.execute(
        select(StudentProfile.id)
        .where(
            StudentProfile.user_id
            == current_user.id
        )
    )

    student_profile_id = (
        result.scalar_one_or_none()
    )

    if student_profile_id is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found.",
        )

    return str(student_profile_id)


@router.get(
    "",
    response_model=list[RecommendationResponse],
)
async def get_ai_recommendations(
    db: Session = Depends(get_db),
    current_user: User = Security(
        get_current_active_student
    ),
):

    student_profile_id = get_student_profile_id(
        current_user=current_user,
        db=db,
    )

    return await AIRecommendationService.get_recommendations(
        db=db,
        student_profile_id=student_profile_id,
    )


@router.get(
    "/updates",
    response_model=RecommendationUpdateListResponse,
)
async def get_recommendation_updates(
    db: Session = Depends(get_db),
    current_user: User = Security(
        get_current_active_student
    ),
):

    student_profile_id = get_student_profile_id(
        current_user=current_user,
        db=db,
    )

    return await AIRecommendationService.get_recommendation_updates(
        db=db,
        student_profile_id=student_profile_id,
    )


@router.get(
    "/notifications",
    response_model=NotificationListResponse,
)
def get_notifications(
    db: Session = Depends(get_db),
    current_user: User = Security(
        get_current_active_student
    ),
):

    student_profile_id = get_student_profile_id(
        current_user=current_user,
        db=db,
    )

    notifications = service_get_notifications(
        db=db,
        student_profile_id=student_profile_id,
    )

    total = len(notifications)

    unread_count = sum(
        1
        for notification in notifications
        if not notification.is_read
    )

    action_required = sum(
        1
        for notification in notifications
        if notification.notification_type
        in ACTION_REQUIRED_NOTIFICATION_TYPES
    )

    recommendations = sum(
        1
        for notification in notifications
        if notification.notification_type
        in RECOMMENDATION_NOTIFICATION_TYPES
    )

    return {
        "notifications": notifications,
        "total": total,
        "unread_count": unread_count,
        "action_required": action_required,
        "recommendations": recommendations,
    }


@router.patch(
    "/notifications/{notification_id}/read",
    response_model=NotificationResponse,
)
def mark_notification_as_read(
    notification_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Security(
        get_current_active_student
    ),
):

    student_profile_id = get_student_profile_id(
        current_user=current_user,
        db=db,
    )

    notification = service_mark_notification_as_read(
        db=db,
        student_profile_id=student_profile_id,
        notification_id=notification_id,
    )

    if notification is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        )

    return notification


@router.patch(
    "/notifications/read-all",
)
def mark_all_notifications_as_read(
    db: Session = Depends(get_db),
    current_user: User = Security(
        get_current_active_student
    ),
):

    student_profile_id = get_student_profile_id(
        current_user=current_user,
        db=db,
    )

    notifications = (
        service_mark_all_notifications_as_read(
            db=db,
            student_profile_id=student_profile_id,
        )
    )

    return {
        "message": (
            "All notifications marked as read."
        ),
        "notifications": notifications,
        "count": len(notifications),
    }


@router.delete(
    "/notifications/{notification_id}",
)
def delete_notification(
    notification_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Security(
        get_current_active_student
    ),
):

    student_profile_id = get_student_profile_id(
        current_user=current_user,
        db=db,
    )

    notification = service_delete_notification(
        db=db,
        student_profile_id=student_profile_id,
        notification_id=notification_id,
    )

    if notification is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        )

    return {
        "message": (
            "Notification deleted successfully."
        ),
        "notification_id": str(
            notification_id
        ),
    }


@router.delete(
    "/notifications",
)
def delete_all_notifications(
    db: Session = Depends(get_db),
    current_user: User = Security(
        get_current_active_student
    ),
):

    student_profile_id = get_student_profile_id(
        current_user=current_user,
        db=db,
    )

    service_delete_all_notifications(
        db=db,
        student_profile_id=student_profile_id,
    )

    return {
        "message": (
            "All notifications deleted successfully."
        )
    }


@router.get(
    "/updated-learning-path",
    response_model=LearningPathResponse,
)
async def updated_learning_path(
    db: Session = Depends(get_db),
    current_user: User = Security(
        get_current_active_student
    ),
):

    student_profile_id = get_student_profile_id(
        current_user=current_user,
        db=db,
    )

    return await AIRecommendationService.get_updated_learning_path(
        db=db,
        student_profile_id=student_profile_id,
    )


@router.get(
    "/difficulty-level",
    response_model=DifficultyLevelResponse,
)
async def get_course_difficulty_level(
    course_id: str,
    db: Session = Depends(get_db),
    current_user: User = Security(
        get_current_active_student
    ),
):

    # Verify that the current user is a student
    get_student_profile_id(
        current_user=current_user,
        db=db,
    )

    return await AIRecommendationService.get_difficulty_level(
        db=db,
        course_id=course_id,
    )
