"""Assessment create/update must reject invalid dates, scores and durations.

Regression: AssessmentUpdateRequest validated only "due after start", never
"not in the past" — so a valid assessment could be edited into the past and
would then render as overdue. Create rejected it; update did not.

Run: python test_assessment_input_validation.py
"""
from datetime import timedelta

from pydantic import ValidationError

from app.core.time import local_now
from app.schemas.assessment_schema import (
    AssessmentCreateRequest,
    AssessmentUpdateRequest,
)

PAST = local_now() - timedelta(days=5)
FUTURE = local_now() + timedelta(days=5)

CREATE_BASE = dict(
    course_id="c1",
    subject_id="s1",
    title="Sample",
    difficulty="EASY",
    assessment_type="QUIZ",
    evaluation_method="SYSTEM",
)


def rejects(label, model, **kwargs):
    try:
        model(**kwargs)
    except ValidationError:
        return
    raise AssertionError(f"{label}: accepted but should have been rejected")


def accepts(label, model, **kwargs):
    try:
        model(**kwargs)
    except ValidationError as exc:
        raise AssertionError(f"{label}: rejected but should be valid — {exc}")


def test_create_rejects_past_dates():
    rejects("create past start", AssessmentCreateRequest, **CREATE_BASE, start_date=PAST)
    rejects("create past due", AssessmentCreateRequest, **CREATE_BASE, due_date=PAST)


def test_update_rejects_past_dates():
    # The actual bug: update skipped this check entirely.
    rejects("update past start", AssessmentUpdateRequest, start_date=PAST)
    rejects("update past due", AssessmentUpdateRequest, due_date=PAST)


def test_due_must_follow_start():
    rejects(
        "due before start",
        AssessmentUpdateRequest,
        start_date=FUTURE,
        due_date=FUTURE - timedelta(days=1),
    )


def test_future_dates_are_accepted():
    accepts("future dates", AssessmentUpdateRequest, start_date=FUTURE, due_date=FUTURE)


def test_partial_update_without_dates_still_works():
    # exclude_unset means a PATCH that never touches dates must not be blocked.
    accepts("title-only patch", AssessmentUpdateRequest, title="Corrected title")


def test_numeric_bounds_enforced_on_both_models():
    for label, model, base in (
        ("create", AssessmentCreateRequest, CREATE_BASE),
        ("update", AssessmentUpdateRequest, {}),
    ):
        rejects(f"{label} duration 0", model, **base, duration_minutes=0)
        rejects(f"{label} duration >24h", model, **base, duration_minutes=1441)
        rejects(f"{label} score <0", model, **base, passing_score=-1)
        rejects(f"{label} score >100", model, **base, passing_score=101)
        rejects(f"{label} attempts 0", model, **base, max_attempts=0)
        rejects(f"{label} attempts >5", model, **base, max_attempts=6)
        rejects(f"{label} negative marks", model, **base, total_marks=-5)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"ok: {name}")
    print("all assessment input-validation checks passed")
