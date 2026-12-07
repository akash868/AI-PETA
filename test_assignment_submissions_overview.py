from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import OperationalError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.database import Base
from app.models.assignment_model import Assignment, AssignmentStatus
from app.models.assignment_recipient_model import AssignmentRecipient
from app.models.assignment_submission_file_model import AssignmentSubmissionFile
from app.models.assignment_submission_model import (
    AssignmentSubmission,
    AssignmentSubmissionStatus,
)
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User
from app.services.ai_evaluate_assignment_service import (
    _get_reminded_student_ids,
    get_assignment_submissions_overview,
    send_pending_submission_reminders,
)
from app.core.enums import AINotificationType
from app.models.ai_notification_model import AINotification
from app.schemas.ai_evaluate_assignment_schema import AssignmentsDetails
from app.schemas.student_assignment_submission_schema import (
    AssignmentSubmissionDetailsResponse,
)


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_assignment_submissions_overview_allows_missing_due_date(
    db_session,
):
    teacher = User(
        id="teacher-user-1",
        full_name="Teacher One",
        email="teacher@example.com",
        password_hash="hash",
    )
    student_user = User(
        id="student-user-1",
        full_name="Student One",
        email="student@example.com",
        password_hash="hash",
    )
    student = StudentProfile(
        id="student-profile-1",
        user_id=student_user.id,
        grade="10",
    )
    assignment = Assignment(
        id="assignment-1",
        created_by=teacher.id,
        course_id="course-1",
        title="No due date assignment",
        description="Load the submissions page.",
        due_at=None,
        status=AssignmentStatus.PUBLISHED,
    )
    recipient = AssignmentRecipient(
        id="recipient-1",
        assignment_id=assignment.id,
        student_profile_id=student.id,
        assigned_at=datetime.utcnow(),
    )
    db_session.add_all([teacher, student_user, student, assignment, recipient])
    db_session.commit()

    response = get_assignment_submissions_overview(
        db=db_session,
        assignment_id=assignment.id,
        current_user=SimpleNamespace(id=teacher.id),
    )

    assert response.due_at is None
    assert response.summary.total_students == 1
    assert response.submissions[0].student_name == "Student One"
    assert response.submissions[0].status == "NOT_SUBMITTED"


def test_assignment_submissions_overview_skips_stale_recipients(
    db_session,
):
    teacher = User(
        id="teacher-user-1",
        full_name="Teacher One",
        email="teacher@example.com",
        password_hash="hash",
    )
    assignment = Assignment(
        id="assignment-1",
        created_by=teacher.id,
        course_id="course-1",
        title="Assignment with stale recipient",
        description="Load the submissions page.",
        due_at=None,
        status=AssignmentStatus.PUBLISHED,
    )
    stale_recipient = AssignmentRecipient(
        id="recipient-1",
        assignment_id=assignment.id,
        student_profile_id="missing-student-profile",
        assigned_at=datetime.utcnow(),
    )
    db_session.add_all([teacher, assignment, stale_recipient])
    db_session.commit()

    response = get_assignment_submissions_overview(
        db=db_session,
        assignment_id=assignment.id,
        current_user=SimpleNamespace(id=teacher.id),
    )

    assert response.summary.total_students == 0
    assert response.submissions == []


def test_assignment_submissions_overview_returns_submitted_file_names(
    db_session,
):
    teacher = User(
        id="teacher-user-1",
        full_name="Teacher One",
        email="teacher@example.com",
        password_hash="hash",
    )
    student_user = User(
        id="student-user-1",
        full_name="Student One",
        email="student@example.com",
        password_hash="hash",
    )
    student = StudentProfile(
        id="student-profile-1",
        user_id=student_user.id,
        grade="10",
    )
    assignment = Assignment(
        id="assignment-1",
        created_by=teacher.id,
        course_id="course-1",
        title="Submitted assignment",
        description="Load the submissions page.",
        due_at=None,
        status=AssignmentStatus.PUBLISHED,
    )
    recipient = AssignmentRecipient(
        id="recipient-1",
        assignment_id=assignment.id,
        student_profile_id=student.id,
        assigned_at=datetime.utcnow(),
    )
    submission = AssignmentSubmission(
        id="submission-1",
        assignment_id=assignment.id,
        student_profile_id=student.id,
        status=AssignmentSubmissionStatus.SUBMITTED,
        submitted_at=datetime.utcnow(),
    )
    file = AssignmentSubmissionFile(
        id="file-1",
        submission_id=submission.id,
        file_name="answer.pdf",
        file_url="assignments/assignment-1/submissions/submission-1/answer.pdf",
        mime_type="application/pdf",
    )
    db_session.add_all(
        [
            teacher,
            student_user,
            student,
            assignment,
            recipient,
            submission,
            file,
        ]
    )
    db_session.commit()

    response = get_assignment_submissions_overview(
        db=db_session,
        assignment_id=assignment.id,
        current_user=SimpleNamespace(id=teacher.id),
    )

    assert response.summary.submitted_students == 1
    assert response.submissions[0].submission_id == "submission-1"
    assert response.submissions[0].student_id == "student-profile-1"
    assert response.submissions[0].files == ["answer.pdf"]


def test_send_single_pending_submission_reminder_creates_student_notification(
    db_session,
):
    teacher = User(
        id="teacher-user-1",
        full_name="Teacher One",
        email="teacher@example.com",
        password_hash="hash",
    )
    student_user = User(
        id="student-user-1",
        full_name="Student One",
        email="student@example.com",
        password_hash="hash",
    )
    student = StudentProfile(
        id="student-profile-1",
        user_id=student_user.id,
        grade="10",
    )
    assignment = Assignment(
        id="assignment-1",
        created_by=teacher.id,
        course_id="course-1",
        title="Pending assignment",
        description="Submit this assignment.",
        due_at=None,
        status=AssignmentStatus.PUBLISHED,
    )
    recipient = AssignmentRecipient(
        id="recipient-1",
        assignment_id=assignment.id,
        student_profile_id=student.id,
        assigned_at=datetime.utcnow(),
    )
    db_session.add_all([teacher, student_user, student, assignment, recipient])
    db_session.commit()

    response = send_pending_submission_reminders(
        db=db_session,
        assignment_id=assignment.id,
        current_user=SimpleNamespace(id=teacher.id),
        student_profile_id=student.id,
    )

    notification = db_session.query(AINotification).one()

    assert response["success"] is True
    assert response["notifications_sent"] == 1
    assert notification.student_profile_id == student.id
    assert notification.assignment_id == assignment.id
    assert notification.notification_type == AINotificationType.ASSIGNMENT_REMINDER

    overview = get_assignment_submissions_overview(
        db=db_session,
        assignment_id=assignment.id,
        current_user=SimpleNamespace(id=teacher.id),
    )

    assert overview.submissions[0].reminded is True
    assert overview.submissions[0].reminded_at == notification.created_at


def test_assignment_submission_reminder_time_serializes_as_utc():
    row = AssignmentsDetails(
        submission_id=None,
        student_id="student-profile-1",
        student_name="Student One",
        class_name="",
        submitted_at=None,
        files=[],
        status="NOT_SUBMITTED",
        reminded=True,
        reminded_at=datetime(2026, 10, 13, 11, 21, 52),
    )

    payload = row.model_dump(mode="json")

    assert payload["reminded_at"] == "2026-10-13T11:21:52+00:00"


def test_send_single_pending_submission_reminder_accepts_student_user_id(
    db_session,
):
    teacher = User(
        id="teacher-user-1",
        full_name="Teacher One",
        email="teacher@example.com",
        password_hash="hash",
    )
    student_user = User(
        id="student-user-1",
        full_name="Student One",
        email="student@example.com",
        password_hash="hash",
        registration_number="STU-001",
    )
    student = StudentProfile(
        id="student-profile-1",
        user_id=student_user.id,
        grade="10",
    )
    assignment = Assignment(
        id="assignment-1",
        created_by=teacher.id,
        course_id="course-1",
        title="Pending assignment",
        description="Submit this assignment.",
        due_at=None,
        status=AssignmentStatus.PUBLISHED,
    )
    recipient = AssignmentRecipient(
        id="recipient-1",
        assignment_id=assignment.id,
        student_profile_id=student.id,
        assigned_at=datetime.utcnow(),
    )
    db_session.add_all([teacher, student_user, student, assignment, recipient])
    db_session.commit()

    response = send_pending_submission_reminders(
        db=db_session,
        assignment_id=assignment.id,
        current_user=SimpleNamespace(id=teacher.id),
        student_profile_id=student_user.id,
    )

    notification = db_session.query(AINotification).one()

    assert response["notifications_sent"] == 1
    assert notification.student_profile_id == student.id


def test_reminder_lookup_failures_do_not_block_submissions_overview():
    class BrokenReminderDB:
        def query(self, *entities):
            raise OperationalError(
                "SELECT ai_notifications.assignment_id",
                {},
                Exception("missing assignment_id"),
            )

    assert (
        _get_reminded_student_ids(
            db=BrokenReminderDB(),
            assignment_id="assignment-1",
        )
        == set()
    )


def test_assignment_submissions_overview_rejects_non_owner(
    db_session,
):
    assignment = Assignment(
        id="assignment-1",
        created_by="teacher-user-1",
        course_id="course-1",
        title="Private assignment",
        description="Only the owner can view submissions.",
        due_at=None,
        status=AssignmentStatus.PUBLISHED,
    )
    db_session.add(assignment)
    db_session.commit()

    with pytest.raises(HTTPException) as exc:
        get_assignment_submissions_overview(
            db=db_session,
            assignment_id=assignment.id,
            current_user=SimpleNamespace(id="other-teacher"),
        )

    assert exc.value.status_code == 403


def test_student_submission_details_allows_missing_due_date():
    response = AssignmentSubmissionDetailsResponse(
        submission_id="submission-1",
        assignment_id="assignment-1",
        assignment_name="Submitted assignment",
        course_name="Python",
        due_date=None,
        status="SUBMITTED",
        evaluation_status="PENDING",
        resources=[],
        submitted_files=[],
    )

    assert response.due_date is None
