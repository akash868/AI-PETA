"""Truth table for the Film & Edit completion rule.

Picking a resolution alone used to complete the step, turning it green with no
video uploaded. Run: python -m app.services.test_film_edit_completion
"""
from types import SimpleNamespace

from app.services import film_edit_service
from app.services.film_edit_service import FilmEditService


def _decide(intro_video_url, video_resolution):
    """Return what sync_step_completion would set is_completed to."""
    recorded = {}

    def spy(db, course_builder, step, is_completed):
        recorded["is_completed"] = is_completed

    original = film_edit_service.set_step_completion_and_update_progress
    film_edit_service.set_step_completion_and_update_progress = spy
    try:
        FilmEditService.sync_step_completion(
            db=None,
            course_builder=SimpleNamespace(
                intro_video_url=intro_video_url,
                video_resolution=video_resolution,
            ),
        )
    finally:
        film_edit_service.set_step_completion_and_update_progress = original

    return recorded["is_completed"]


def demo():
    # The reported bug: resolution chosen, no video uploaded.
    assert _decide(None, "1080p") is False, "resolution alone must not complete the step"

    # Video uploaded but no resolution picked yet.
    assert _decide("uploads/intro.mp4", None) is False

    # Neither.
    assert _decide(None, None) is False

    # Both present — the only completing case.
    assert _decide("uploads/intro.mp4", "1080p") is True

    print("film & edit completion rule OK")


if __name__ == "__main__":
    demo()
