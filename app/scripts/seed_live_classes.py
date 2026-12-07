from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
 
from sqlalchemy.orm import Session
 
from app.core.database import SessionLocal
from app.models.course_model import Course
from app.models.live_class_model import (
    LiveClass,
    LiveClassStatus,
    LiveClassType,
)
from app.models.live_class_participant_model import LiveClassParticipant, LiveClassParticipantRole
from app.models.live_class_reminder_model import (
    LiveClassReminder,
    LiveClassReminderStatus,
)
from app.models.student_profile_model import StudentProfile
from app.models.subject_model import Subject
from app.models.teacher_profile_model import TeacherProfile
 
 
TIMEZONE = ZoneInfo("Asia/Kolkata")
 
 
def get_enum_member(model, field_name: str, member_name: str):
    """Return an enum member configured on a SQLAlchemy model column."""
    column = getattr(model, field_name).property.columns[0]
    enum_class = getattr(column.type, "enum_class", None)
 
    if enum_class is None:
        raise ValueError(
            f"{model.__name__}.{field_name} is not configured "
            "with a SQLAlchemy Enum."
        )
 
    try:
        return enum_class[member_name]
    except KeyError as exc:
        available = ", ".join(enum_class.__members__.keys())
        raise ValueError(
            f"Enum member '{member_name}' is not available for "
            f"{model.__name__}.{field_name}. Available members: "
            f"{available}"
        ) from exc
 
 
def get_seed_prerequisites(db: Session):
    """Fetch existing student, teacher, course, and subject records."""
    student = db.query(StudentProfile).first()
    teacher = db.query(TeacherProfile).first()
    course = db.query(Course).first()
    subject = db.query(Subject).first()
 
    missing = []
 
    if student is None:
        missing.append("StudentProfile")
    if teacher is None:
        missing.append("TeacherProfile")
    if course is None:
        missing.append("Course")
    if subject is None:
        missing.append("Subject")
 
    if missing:
        raise RuntimeError(
            "Missing prerequisite records: "
            + ", ".join(missing)
            + ". Create these records before running the seed script."
        )
 
    if course.created_by is None:
        raise RuntimeError(
            "The selected course has no created_by value. "
            "Choose a course with a valid creator."
        )
 
    if student.user_id is None:
        raise RuntimeError(
            "The selected student profile has no user_id."
        )
 
    return student, teacher, course, subject
 
 
def create_live_class(
    db: Session,
    *,
    creator_id,
    teacher_id,
    course_id,
    subject_id,
    title: str,
    status: LiveClassStatus,
    start_at: datetime,
    end_at: datetime,
    now: datetime,
) -> LiveClass:
    """Create a live-class record and flush it to obtain its ID."""
    live_class = LiveClass(
        created_by=creator_id,
        teacher_profile_id=teacher_id,
        course_id=course_id,
        subject_id=subject_id,
        title=title,
        description="Seed data for testing Sprint 8 live-class APIs.",
        class_type=LiveClassType.LIVE,
        status=status,
        start_at=start_at,
        end_at=end_at,
        record_automatically=False,
        interactive_chat_enabled=True,
        mute_participants_on_entry=False,
        scheduled_at=(
            now if status == LiveClassStatus.SCHEDULED else None
        ),
    )
 
    db.add(live_class)
    db.flush()
 
    return live_class
 
 
def register_student(
    db: Session,
    live_class: LiveClass,
    student: StudentProfile,
) -> LiveClassParticipant:
    """Register the test student for a live class."""
    participant = LiveClassParticipant(
        live_class_id=live_class.id,
        student_profile_id=student.id,
        role=LiveClassParticipantRole.STUDENT,
        status=get_enum_member(
            LiveClassParticipant,
            "status",
            "REGISTERED",
        ),
    )
 
    db.add(participant)
    return participant
 
 
def create_reminder(
    db: Session,
    *,
    live_class: LiveClass,
    student: StudentProfile,
) -> LiveClassReminder:
    """Schedule a reminder ten minutes before the upcoming class."""
    reminder = LiveClassReminder(
        live_class_id=live_class.id,
        student_profile_id=student.id,
        remind_at=live_class.start_at - timedelta(minutes=10),
        status=LiveClassReminderStatus.SCHEDULED,
    )
 
    db.add(reminder)
    db.flush()
 
    return reminder
 
 
def main() -> None:
    db: Session = SessionLocal()
 
    try:
        student, teacher, course, subject = get_seed_prerequisites(db)
 
        # Match the naive datetime convention used by the existing models.
        now = datetime.now(TIMEZONE).replace(tzinfo=None)
        run_id = now.strftime("%Y%m%d%H%M%S")
        creator_id = course.created_by
 
        # ---------------------------------------------------------
        # 1. Create one live class.
        # ---------------------------------------------------------
        live_class = create_live_class(
            db,
            creator_id=creator_id,
            teacher_id=teacher.id,
            course_id=course.id,
            subject_id=subject.id,
            title=f"TEST Live Class {run_id}",
            status=LiveClassStatus.LIVE,
            start_at=now - timedelta(minutes=20),
            end_at=now + timedelta(minutes=40),
            now=now,
        )
 
        # ---------------------------------------------------------
        # 2. Create two upcoming classes.
        # ---------------------------------------------------------
        upcoming_class_1 = create_live_class(
            db,
            creator_id=creator_id,
            teacher_id=teacher.id,
            course_id=course.id,
            subject_id=subject.id,
            title=f"TEST Upcoming Class 1 {run_id}",
            status=LiveClassStatus.SCHEDULED,
            start_at=now + timedelta(hours=2),
            end_at=now + timedelta(hours=3),
            now=now,
        )
 
        upcoming_class_2 = create_live_class(
            db,
            creator_id=creator_id,
            teacher_id=teacher.id,
            course_id=course.id,
            subject_id=subject.id,
            title=f"TEST Upcoming Class 2 {run_id}",
            status=LiveClassStatus.SCHEDULED,
            start_at=now + timedelta(days=1),
            end_at=now + timedelta(days=1, hours=1),
            now=now,
        )
 
        # ---------------------------------------------------------
        # 3. Create one completed class.
        # ---------------------------------------------------------
        completed_class = create_live_class(
            db,
            creator_id=creator_id,
            teacher_id=teacher.id,
            course_id=course.id,
            subject_id=subject.id,
            title=f"TEST Completed Class {run_id}",
            status=LiveClassStatus.COMPLETED,
            start_at=now - timedelta(days=2, hours=2),
            end_at=now - timedelta(days=2, hours=1),
            now=now,
        )
 
        # ---------------------------------------------------------
        # 4. Register the student for all four classes.
        # ---------------------------------------------------------
        classes = [
            live_class,
            upcoming_class_1,
            upcoming_class_2,
            completed_class,
        ]
 
        for class_item in classes:
            register_student(db, class_item, student)
 
        db.flush()
 
        # ---------------------------------------------------------
        # 5. Schedule a reminder for the first upcoming class.
        # ---------------------------------------------------------
        reminder = create_reminder(
            db,
            live_class=upcoming_class_1,
            student=student,
        )
 
        # ---------------------------------------------------------
        # 6. Commit all database records together.
        # No S3 access or recording metadata is created.
        # ---------------------------------------------------------
        db.commit()
 
        print("\nLive-class test data created successfully.")
        print("=" * 55)
        print(f"Student profile ID:  {student.id}")
        print(f"Teacher profile ID:  {teacher.id}")
        print(f"Course ID:           {course.id}")
        print(f"Subject ID:          {subject.id}")
        print(f"Live class ID:       {live_class.id}")
        print(f"Upcoming class 1 ID: {upcoming_class_1.id}")
        print(f"Upcoming class 2 ID: {upcoming_class_2.id}")
        print(f"Completed class ID:  {completed_class.id}")
        print(f"Reminder ID:         {reminder.id}")
        print("=" * 55)
 
        print("\nCreated records:")
        print("- 1 live class")
        print("- 2 upcoming classes")
        print("- 1 completed class")
        print("- 4 student registrations")
        print("- 1 scheduled reminder")
        print("\nNo S3 objects or recording metadata were created.")
 
    except Exception:
        db.rollback()
        raise
 
    finally:
        db.close()
 
 
if __name__ == "__main__":
    main()