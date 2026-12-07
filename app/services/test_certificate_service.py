"""Self-check for course completion certificates.

Run: python -m app.services.test_certificate_service
"""
from datetime import datetime
from types import SimpleNamespace

from fastapi import HTTPException

from app.services import certificate_service
from app.services.certificate_service import (
    _certificate_filename,
    _render_certificate_pdf,
    certificate_number,
    generate_course_certificate,
)


def _patch(monkeypatched: dict):
    """Swap module globals, returning the originals for restoration."""
    originals = {}

    for name, value in monkeypatched.items():
        originals[name] = getattr(certificate_service, name)
        setattr(certificate_service, name, value)

    return originals


def _run_with(is_completed: bool, course=None):
    course = course or SimpleNamespace(id="course-1", title="ML Basics")

    progress = SimpleNamespace(
        id="3f2a1b9c-1234-4d5e-8f90-abcdef123456",
        is_completed=is_completed,
        completed_at=datetime(2026, 3, 12) if is_completed else None,
    )

    db = SimpleNamespace(commit=lambda: None, rollback=lambda: None)

    originals = _patch(
        {
            "get_student_profile_id": lambda *a, **k: "student-1",
            "get_assigned_course_by_id": lambda *a, **k: course,
            "validate_course_access": lambda *a, **k: None,
            "get_course_progress_data": lambda *a, **k: ([], set(), progress),
            "get_instructor_name": lambda _course: "Dr. Sarah Chen",
        }
    )

    try:
        return generate_course_certificate(
            db,
            SimpleNamespace(full_name="Asha Rao"),
            "course-1",
        )
    finally:
        _patch(originals)


def test_completed_course_returns_pdf():
    buffer, filename = _run_with(is_completed=True)
    data = buffer.getvalue()

    assert data.startswith(b"%PDF-"), data[:20]
    assert filename.endswith(".pdf")
    assert "ML-Basics" in filename


def test_unfinished_course_is_refused():
    """The guard that stops a certificate being issued for partial work."""
    try:
        _run_with(is_completed=False)
    except HTTPException as exc:
        assert exc.status_code == 409, exc.status_code
    else:
        raise AssertionError("expected an unfinished course to be refused")


def test_missing_course_is_404():
    originals = _patch(
        {
            "get_student_profile_id": lambda *a, **k: "student-1",
            "get_assigned_course_by_id": lambda *a, **k: None,
        }
    )

    try:
        generate_course_certificate(
            SimpleNamespace(commit=lambda: None, rollback=lambda: None),
            SimpleNamespace(full_name="Asha Rao"),
            "missing",
        )
    except HTTPException as exc:
        assert exc.status_code == 404, exc.status_code
    else:
        raise AssertionError("expected a missing course to 404")
    finally:
        _patch(originals)


def test_certificate_number_is_stable():
    progress_id = "3f2a1b9c-1234-4d5e-8f90-abcdef123456"

    assert certificate_number(progress_id) == certificate_number(progress_id)
    assert certificate_number(progress_id).startswith("CERT-")
    assert "-" not in certificate_number(progress_id)[5:]


def test_filename_strips_unsafe_characters():
    name = _certificate_filename("Cloud / Infra: 101", "CERT-X")

    assert "/" not in name and ":" not in name
    assert name.endswith(".pdf")


def test_renders_without_optional_fields():
    """A legacy completion has no date, and a course may have no instructor."""
    data = _render_certificate_pdf(
        student_name="Asha Rao",
        course_title="A" * 120,
        instructor_name=None,
        completed_at=None,
        number="CERT-X",
    ).getvalue()

    assert data.startswith(b"%PDF-")


if __name__ == "__main__":
    for name, case in sorted(globals().items()):
        if name.startswith("test_") and callable(case):
            case()
            print(f"ok  {name}")

    print("all certificate checks passed")
