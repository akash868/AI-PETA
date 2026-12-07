from types import SimpleNamespace

from app.models.student_video_upload_model import VideoProcessingStatus
from app.services import student_video_service


def test_uploaded_video_is_reported_as_still_processing(monkeypatch):
    video = SimpleNamespace(
        status=VideoProcessingStatus.UPLOADED,
        chunk_count=0,
    )

    monkeypatch.setattr(
        student_video_service,
        "_get_owned_video",
        lambda *_, **__: video,
    )

    answer, follow_ups, token_count, response_time_ms = (
        student_video_service.answer_question_from_video(
            db=None,
            student_profile_id="student-1",
            video_id="video-1",
            question="What happens in this video?",
        )
    )

    assert answer == "This video is still processing. Please wait until it is ready for questions."
    assert follow_ups == []
    assert token_count is None
    assert response_time_ms is None
