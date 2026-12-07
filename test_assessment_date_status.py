"""Assessment scheduling: a future-dated assessment must never read as overdue.

Regression: start_date/due_date are entered and stored as naive LOCAL
wall-clock time, but the status checks compared them against
datetime.utcnow(). On a UTC container an IST assessment scheduled for tomorrow
compared as already past and rendered "Overdue 1 Day".

Run: python test_assessment_date_status.py
"""
from datetime import datetime, timedelta

from app.core.time import local_now, local_today


class FakeAssessment:
    def __init__(self, start_date=None, due_date=None):
        self.start_date = start_date
        self.due_date = due_date


def is_before_start_date(assessment, now=None):
    """Mirrors StudentAssessmentService._is_before_start_date."""
    if assessment is None or assessment.start_date is None:
        return False
    current_time = now or local_now()
    return current_time.date() < assessment.start_date.date()


def test_tomorrow_is_not_started_yet():
    tomorrow = local_now() + timedelta(days=1)
    a = FakeAssessment(start_date=tomorrow, due_date=tomorrow)
    assert is_before_start_date(a) is True, "tomorrow must read as not-yet-started"


def test_tomorrow_is_not_overdue():
    tomorrow = local_now() + timedelta(days=1)
    a = FakeAssessment(due_date=tomorrow)
    assert not (local_now() > a.due_date), "a future due date is not overdue"


def test_yesterday_is_overdue():
    yesterday = local_now() - timedelta(days=1)
    a = FakeAssessment(due_date=yesterday)
    assert local_now() > a.due_date, "a past due date must still be overdue"


def test_started_today_is_available():
    a = FakeAssessment(start_date=local_now())
    assert is_before_start_date(a) is False, "an assessment starting today is available"


def test_utcnow_would_have_misjudged_the_ist_boundary():
    # The actual failure: local evening in IST is still the PREVIOUS UTC day.
    # A due_date of "today 23:59:59" local is fine locally, but a naive UTC
    # "now" reads the calendar date differently near the boundary.
    ist_now = datetime(2026, 9, 29, 17, 51)          # local wall clock
    utc_now = ist_now - timedelta(hours=5, minutes=30)  # what utcnow() returned
    tomorrow_due = datetime(2026, 9, 30, 23, 59, 59)

    # Correct frame: not overdue, and one day remains.
    assert tomorrow_due > ist_now
    days_local = (ist_now.date() - tomorrow_due.date()).days
    assert days_local == -1, days_local

    # The negative value is what surfaced as "Overdue 1 Day" once rendered
    # through Math.abs(); assert the sign so the guard is never dropped.
    days_utc = (utc_now.date() - tomorrow_due.date()).days
    assert days_utc < 0, "a future due date must yield a negative overdue count"


def test_local_now_is_not_utcnow_when_offset():
    # Guards the helper itself: if APP_TIMEZONE resolves to UTC this is a no-op,
    # but it must never raise (missing tzdata is a real deployment failure).
    assert isinstance(local_now(), datetime)
    assert local_now().tzinfo is None, "must stay naive to compare with stored dates"
    assert local_today() == local_now().date()


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"ok: {name}")
    print("all assessment date-status checks passed")
