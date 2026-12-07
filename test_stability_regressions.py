"""Regressions found by the 2026-11-06 GET-route smoke test (each was a 500)."""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services import teacher_course_analytics_service as analytics
from app.services.payment.payment_service import PaymentService


def test_payment_history_with_no_payments_returns_zero_totals():
    # Totals used to be assigned inside the per-payment loop -> UnboundLocalError.
    svc = PaymentService.__new__(PaymentService)
    svc.repository = SimpleNamespace(
        get_payment_history=lambda **_: ([], 0),
        get_total_spent=lambda **_: 0,
        get_active_courses_count=lambda **_: 0,
    )
    out = svc.get_payment_history(student_id="s1")
    assert out.items == [] and out.total_spent == 0 and out.active_courses_count == 0


def test_csv_export_unknown_course_is_404_not_500(monkeypatch):
    # The `status` filter parameter shadowed fastapi.status -> AttributeError.
    monkeypatch.setattr(analytics, "get_teacher_profile_by_user_id", lambda *_: SimpleNamespace(id="tp1"))
    monkeypatch.setattr(analytics, "get_course_analytics_summary", lambda *_: None)
    with pytest.raises(HTTPException) as exc:
        analytics.export_course_students_csv_service(
            db=None, current_user=SimpleNamespace(id="u1"), course_id="missing", status=None
        )
    assert exc.value.status_code == 404
