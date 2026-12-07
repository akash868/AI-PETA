import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.enums import AINotificationType
from app.models.ai_notification_model import AINotification
from app.models.live_class_model import LiveClass
from app.models.live_class_reminder_model import (
    LiveClassReminder,
    LiveClassReminderStatus,
)
from app.services.ai_notification_service import (
    create_notification,
)


logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler(timezone="UTC")


def deliver_live_class_reminder(
    db: Session,
    reminder: LiveClassReminder,
) -> AINotification:
    """
    Create an in-app notification for a due live-class reminder.

    The caller commits the notification and reminder status
    together in a single transaction.
    """

    live_class = (
        db.query(LiveClass)
        .filter(
            LiveClass.id == reminder.live_class_id
        )
        .first()
    )

    if live_class is None:
        raise ValueError(
            f"Live class {reminder.live_class_id} was not found."
        )

    notification = create_notification(
    db=db,
    user_id=None,
    student_profile_id=str(reminder.student_profile_id),
    notification_type=AINotificationType.CLASS_STARTING_SOON,
    title="Live class starting soon",
    message=(
        f'"{live_class.title}" is starting soon. '
        "Join your live class at the scheduled time."
    ),
    live_class_id=str(live_class.id),
    commit=False,
)
    
    # If the live class was created by a teacher, also send a notification to the teacher.
    if live_class.created_by:
        create_notification(
            db=db,
            user_id=str(live_class.created_by),
            student_profile_id=None,
            notification_type=AINotificationType.CLASS_STARTING_SOON,
            title="Live class starting soon",
            message=(
                f'"{live_class.title}" is starting soon. '
                "Join your live class at the scheduled time."
            ),
            live_class_id=str(live_class.id),
            commit=False,
        )  

    return notification


def process_due_live_class_reminders():
    """
    Find and process reminders whose remind_at time has arrived.
    """

    logger.info(
        "Live-class reminder scheduler is running."
    )

    db: Session = SessionLocal()

    try:
        now = datetime.now(ZoneInfo("UTC")).replace(tzinfo=None)

        due_reminders = (
            db.query(LiveClassReminder)
            .filter(
                LiveClassReminder.status
                == LiveClassReminderStatus.SCHEDULED,
                LiveClassReminder.remind_at <= now,
            )
            .with_for_update(skip_locked=True)
            .all()
        )

        logger.info(
            "Found %s due live-class reminders.",
            len(due_reminders),
        )

        for reminder in due_reminders:
            reminder_id = str(reminder.id)

            try:
                logger.info(
                    "Processing live-class reminder %s.",
                    reminder_id,
                )

                deliver_live_class_reminder(
                    db=db,
                    reminder=reminder,
                )

                reminder.status = (
                    LiveClassReminderStatus.SENT
                )
                reminder.sent_at = now

                # Save notification and reminder status together.
                db.commit()

                logger.info(
                    "Successfully processed reminder %s.",
                    reminder_id,
                )

            except Exception:
                db.rollback()

                logger.exception(
                    "Failed to process reminder %s.",
                    reminder_id,
                )

    except Exception:
        db.rollback()

        logger.exception(
            "Live-class reminder scheduler failed."
        )

    finally:
        db.close()


def start_reminder_scheduler():
    """
    Register and start the recurring reminder job.
    """

    if scheduler.running:
        logger.info(
            "Live-class reminder scheduler is already running."
        )
        return

    scheduler.add_job(
        process_due_live_class_reminders,
        trigger="interval",
        seconds=30,
        id="live_class_reminder_job",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    scheduler.start()

    logger.info(
        "Live-class reminder scheduler started."
    )


def stop_reminder_scheduler():
    """
    Stop the scheduler during application shutdown.
    """

    if scheduler.running:
        scheduler.shutdown(wait=False)

        logger.info(
            "Live-class reminder scheduler stopped."
        )