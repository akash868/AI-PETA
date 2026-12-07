"""Each notification opens the exact page for its recipient's role."""
from app.core.enums import AINotificationType as T
from app.services.ai_notification_service import resolve_target_route as route


def test_student_routes():
    assert route(T.ASSIGNMENT_ASSIGNED, for_student=True, assignment_id="a1") == "/student/assignments/a1"
    assert route(T.CLASS_STARTED, for_student=True, live_class_id="c1") == "/student/live-classes/c1/join"
    assert route(T.CLASS_SCHEDULED, for_student=True, live_class_id="c1") == "/student/live-classes/c1/join"
    # A cancelled class can't be joined, so it opens the class list.
    assert route(T.CLASS_CANCELLED, for_student=True, live_class_id="c1") == "/student/live-classes"
    assert route(T.SKILL_GAP_UPDATED, for_student=True) == "/student/my-learning/skill-gap"


def test_teacher_routes():
    assert route(T.ASSIGNMENT_SUBMITTED, for_student=False, assignment_id="a1") == "/teacher/assignments/a1"
    assert route(T.CLASS_STARTING_SOON, for_student=False, live_class_id="c1") == "/teacher/live-classes"
    # Never hand a teacher a student route.
    assert route(T.SKILL_GAP_UPDATED, for_student=False) is None
