"""Overdue detail: shape of the response for an assignment with no submission.

Since cea5c2de an assignment is only "overdue" when the student has no
submission at all (DRAFT included), so submitted_files is always empty and
the old draft-files case no longer applies.
"""
from datetime import datetime, timedelta
from types import SimpleNamespace

import app.services.student_assignment_overdue_service as mod
from app.services.student_assignment_overdue_service import StudentAssignmentService


class _FakeS3:
    def generate_presigned_url(self, key):
        return f"https://signed/{key}"


class _FakeQuery:
    def __init__(self, result):
        self._result = result

    def filter(self, *a, **k):
        return self

    def first(self):
        return self._result


def test_overdue_detail_for_unsubmitted_assignment(monkeypatch):
    now = datetime(2026, 11, 6, 12, 0)
    assignment = SimpleNamespace(
        id="a1",
        title="Essay",
        description="d",
        due_at=now - timedelta(days=3),
        instructions=["one"],
        course=SimpleNamespace(title="Maths"),
        creator=SimpleNamespace(full_name="Ms Rao"),
        resources=[],
    )
    monkeypatch.setattr(mod, "get_student_assignment_assigned_at", lambda **_: None)

    svc = StudentAssignmentService()
    svc.s3_service = _FakeS3()
    svc._get_current_time = lambda: now
    svc._get_student_profile = lambda db, current_user: SimpleNamespace(id="sp1")
    svc._overdue_assignment_query = lambda db, student_profile_id, current_time: _FakeQuery(assignment)

    out = svc.get_overdue_assignment(
        db=None,
        current_user=SimpleNamespace(full_name="Amara", registration_number="R1"),
        assignment_id="a1",
    )

    assert out.status == "OVERDUE"
    assert out.submission_status == "NOT_SUBMITTED"
    assert out.submitted_files == []
    assert out.overdue_days == 3
    assert (out.course_title, out.assigned_by, out.student_name) == ("Maths", "Ms Rao", "Amara")
