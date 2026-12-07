"""The teacher hears about a module only once its last lesson is done."""
from types import SimpleNamespace as NS

from app.services import student_course_access_service as svc


def _run(completed_ids, monkeypatch):
    sent = []
    monkeypatch.setattr(svc, "notify_teacher", lambda *args, **kw: sent.append(args))
    course = NS(created_by="teacher-1", title="ML")
    module = NS(module_name="Module 3", course=course)
    lessons = [NS(id="a", module_id="m3"), NS(id="b", module_id="m3"), NS(id="c", module_id="m4")]
    svc._notify_if_module_completed(
        None, NS(full_name="Sarah"), NS(module_id="m3", module=module), lessons, set(completed_ids)
    )
    return sent


def test_notifies_when_module_finished(monkeypatch):
    sent = _run({"a", "b"}, monkeypatch)
    assert len(sent) == 1
    assert sent[0][1] == "teacher-1"
    assert "Sarah completed Module 3" in sent[0][4]


def test_silent_while_module_unfinished(monkeypatch):
    assert _run({"a", "c"}, monkeypatch) == []
