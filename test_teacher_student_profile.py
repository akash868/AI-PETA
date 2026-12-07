"""Student profile: weekly buckets, subject averages, and class scoping."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.schemas.teacher_student_analytics_schema import (
    CompletionCount,
    StudentAnalyticsResponse,
    StudentAnalyticsRow,
    StudentAnalyticsSummary,
)
from app.services import teacher_student_analytics_service as service

TODAY = datetime.now(timezone.utc).replace(tzinfo=None, hour=10)


def _row(student_id):
    count = CompletionCount(completed=1, total=2)
    return StudentAnalyticsRow(
        student_id=student_id, name="Amara Nwosu", email="a@x.edu", classes=["Math A1"],
        avg_score=80, tests_completed=count, lessons_completed=count, attendance=50,
        assignments=count, status="active",
    )


@pytest.fixture
def stub(monkeypatch):
    summary = StudentAnalyticsSummary(total_students=1, active=1, at_risk=0)
    monkeypatch.setattr(service, "get_student_analytics", lambda *a, **k: StudentAnalyticsResponse(
        class_id="g1", class_name="Math A1", summary=summary, students=[_row("s1")]))
    repo = service.repo
    monkeypatch.setattr(repo, "get_teacher_group", lambda *a: SimpleNamespace(id="g1", name="Math A1", course_id="c1"))
    monkeypatch.setattr(repo, "get_group_member", lambda *a: SimpleNamespace(joined_at=TODAY))
    monkeypatch.setattr(repo, "get_student_contact", lambda *a: (None, SimpleNamespace(phone_number="+1", profile_image_url=None)))
    monkeypatch.setattr(repo, "get_recent_assessments", lambda *a: [("Test 1", 100, 91, SimpleNamespace(value="GRADED"), TODAY)])
    monkeypatch.setattr(repo, "get_assessment_scores", lambda *a: [
        (TODAY, 90, "Mathematics"),
        (TODAY, 70, "Mathematics"),            # same day -> averaged
        (TODAY - timedelta(days=2), 60, None),  # no subject -> "General"
        (TODAY - timedelta(days=30), 100, "Mathematics"),  # outside the week
        (TODAY, None, "Mathematics"),           # ungraded -> ignored
    ])


def test_profile_aggregates(stub):
    p = service.get_student_profile(None, "t1", "g1", "s1")

    assert [d.score for d in p.weekly_scores] == [None, None, None, None, 60.0, None, 80.0]
    assert p.weekly_scores[-1].date == TODAY.date()
    # Subject average covers all graded work, not just this week.
    assert [(s.subject, s.score) for s in p.subject_performance] == [("Mathematics", 86.7), ("General", 60.0)]
    assert p.recent_assessments[0].status == "GRADED"
    assert p.phone_number == "+1" and p.metrics.avg_score == 80


def test_student_outside_class_is_404(stub):
    with pytest.raises(HTTPException) as exc:
        service.get_student_profile(None, "t1", "g1", "someone-else")
    assert exc.value.status_code == 404
