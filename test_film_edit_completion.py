"""Film & Edit is only complete once the intro video exists AND a resolution is set.

Run: python test_film_edit_completion.py
"""
from types import SimpleNamespace

from app.services import film_edit_service
from app.services.film_edit_service import FilmEditService


def completion_for(intro_video_url, video_resolution):
    """Call sync_step_completion and report the flag it would persist."""
    recorded = {}

    def fake_set(db, course_builder, step, is_completed):
        recorded["is_completed"] = is_completed
        return 0

    original = film_edit_service.set_step_completion_and_update_progress
    film_edit_service.set_step_completion_and_update_progress = fake_set
    try:
        FilmEditService.sync_step_completion(
            SimpleNamespace(commit=lambda: None),
            SimpleNamespace(
                intro_video_url=intro_video_url,
                video_resolution=video_resolution,
            ),
        )
    finally:
        film_edit_service.set_step_completion_and_update_progress = original

    return recorded["is_completed"]


def test_completion_rule():
    # The reported bug: resolution alone used to turn the step green.
    assert completion_for(None, "1080p") is False
    assert completion_for(None, None) is False
    # A video with no resolution chosen is not done either.
    assert completion_for("videos/intro.mp4", None) is False
    assert completion_for("videos/intro.mp4", "1080p") is True


if __name__ == "__main__":
    test_completion_rule()
    print("ok")
