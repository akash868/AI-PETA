"""Every AssignmentSubmissionStatus must map to a status/action, not UnboundLocalError."""
from datetime import datetime, timedelta
from types import SimpleNamespace

from app.models.assignment_submission_model import AssignmentSubmissionStatus
from app.services.student_assignment_service import StudentAssignmentService


class _FakeService(StudentAssignmentService):
    def __init__(self, rows):
        self._rows = rows

    def _run(self):
        import app.services.student_assignment_service as mod
        orig_profile = mod.get_student_profile
        orig_list = mod.get_student_assignments
        mod.get_student_profile = lambda u, db: SimpleNamespace(id="sp1")
        mod.get_student_assignments = lambda pid, db: self._rows
        try:
            return StudentAssignmentService.get_student_assignments(self, None, None)
        finally:
            mod.get_student_profile = orig_profile
            mod.get_student_assignments = orig_list


def _row(sub_status, due_at):
    a = SimpleNamespace(id="a1", title="A", due_at=due_at)
    c = SimpleNamespace(title="C")
    s = None if sub_status is None else SimpleNamespace(
        status=sub_status, submitted_at=datetime.now()
    )
    return (a, c, s)


def test_every_status_maps():
    past = datetime.now() - timedelta(days=1)
    future = datetime.now() + timedelta(days=1)

    # no submission, not yet due -> PENDING; overdue -> OVERDUE
    assert _FakeService([_row(None, future)])._run().assignments[0].status == "PENDING"
    assert _FakeService([_row(None, past)])._run().assignments[0].status == "OVERDUE"

    # every enum member must produce a value and never raise
    for st in AssignmentSubmissionStatus:
        out = _FakeService([_row(st, future)])._run()
        assert out.assignments[0].status, st
        assert out.assignments[0].action, st

    # counts stay consistent with the rows returned
    out = _FakeService([_row(None, future), _row(None, past)])._run()
    assert out.counts.all == 2
    assert out.counts.pending == 1
    assert out.counts.overdue == 1


if __name__ == "__main__":
    test_every_status_maps()
    print("OK")
