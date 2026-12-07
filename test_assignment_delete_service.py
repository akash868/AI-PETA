from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.database import Base
from app.models.assignment_evaluation_model import (
    AssignmentEvaluation,
    AssignmentEvaluationStatus,
)
from app.models.assignment_feedback_model import AssignmentFeedback
from app.models.assignment_model import Assignment, AssignmentStatus
from app.models.assignment_recipient_model import AssignmentRecipient
from app.models.assignment_resource_model import (
    AssignmentResource,
    AssignmentResourceType,
)
from app.models.assignment_similarity_result_model import AssignmentSimilarityResult
from app.models.assignment_submission_file_model import AssignmentSubmissionFile
from app.models.assignment_submission_model import (
    AssignmentSubmission,
    AssignmentSubmissionStatus,
)
from app.models.assignment_teacher_review_model import (
    AssignmentTeacherReview,
    AssignmentTeacherReviewAction,
)
from app.services import assignment_service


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


class FakeS3Service:
    def __init__(self):
        self.deleted_keys: list[str] = []

    def delete_multiple_files(
        self,
        object_keys: list[str],
        raise_on_error: bool = True,
    ) -> None:
        self.deleted_keys.extend(object_keys)


def test_delete_assignment_removes_submissions_and_storage_keys(
    db_session,
    monkeypatch,
):
    fake_s3 = FakeS3Service()
    monkeypatch.setattr(assignment_service, "s3_service", fake_s3)

    now = datetime.utcnow()
    assignment = Assignment(
        id="assignment-1",
        created_by="teacher-user-1",
        course_id="course-1",
        title="Python basics",
        description="Complete the attached task.",
        due_at=now + timedelta(days=1),
        status=AssignmentStatus.PUBLISHED,
        published_at=now,
    )
    db_session.add(assignment)
    db_session.flush()

    db_session.add_all(
        [
            AssignmentResource(
                id="resource-1",
                assignment_id=assignment.id,
                resource_type=AssignmentResourceType.DOCUMENT,
                name="assignment.pdf",
                file_key="assignments/assignment-1/assignment.pdf",
            ),
            AssignmentRecipient(
                id="recipient-1",
                assignment_id=assignment.id,
                student_profile_id="student-profile-1",
                assigned_at=now,
            ),
        ]
    )

    submission = AssignmentSubmission(
        id="submission-1",
        assignment_id=assignment.id,
        student_profile_id="student-profile-1",
        status=AssignmentSubmissionStatus.SUBMITTED,
        submitted_at=now,
        is_late=False,
    )
    db_session.add(submission)
    db_session.flush()

    db_session.add(
        AssignmentSubmissionFile(
            id="submission-file-1",
            submission_id=submission.id,
            file_name="answer.pdf",
            file_url="assignments/assignment-1/submissions/submission-1/answer.pdf",
            mime_type="application/pdf",
            file_size=123,
        )
    )

    evaluation = AssignmentEvaluation(
        id="evaluation-1",
        submission_id=submission.id,
        status=AssignmentEvaluationStatus.COMPLETED,
    )
    db_session.add(evaluation)
    db_session.flush()

    db_session.add_all(
        [
            AssignmentFeedback(
                id="feedback-1",
                evaluation_id=evaluation.id,
                feedback_text="Good work.",
            ),
            AssignmentSimilarityResult(
                id="similarity-1",
                evaluation_id=evaluation.id,
                is_flagged=False,
                checked_at=now,
            ),
            AssignmentTeacherReview(
                id="review-1",
                evaluation_id=evaluation.id,
                teacher_id="teacher-profile-1",
                action=AssignmentTeacherReviewAction.APPROVE,
                reviewed_at=now,
            ),
        ]
    )
    db_session.commit()

    response = assignment_service.delete_assignment_service(
        db=db_session,
        current_user=SimpleNamespace(id="teacher-user-1"),
        assignment_id=assignment.id,
    )

    assert response["message"] == "Assignment deleted successfully."
    assert db_session.query(Assignment).count() == 0
    assert db_session.query(AssignmentResource).count() == 0
    assert db_session.query(AssignmentRecipient).count() == 0
    assert db_session.query(AssignmentSubmission).count() == 0
    assert db_session.query(AssignmentSubmissionFile).count() == 0
    assert db_session.query(AssignmentEvaluation).count() == 0
    assert db_session.query(AssignmentFeedback).count() == 0
    assert db_session.query(AssignmentSimilarityResult).count() == 0
    assert db_session.query(AssignmentTeacherReview).count() == 0
    assert fake_s3.deleted_keys == [
        "assignments/assignment-1/assignment.pdf",
        "assignments/assignment-1/submissions/submission-1/answer.pdf",
    ]
