from types import SimpleNamespace

from app.models.assessment_result_model import ResultStatus
from app.services.assessment_result_service import _published


def test_students_only_see_published_results():
    published = SimpleNamespace(status=ResultStatus.PUBLISHED)
    assert _published(published) is published
    # Awaiting first publish, or edited after publishing.
    assert _published(SimpleNamespace(status=ResultStatus.PENDING)) is None
    assert _published(None) is None
