from io import BytesIO

import pytest
from fastapi import HTTPException

from app.utils import file_validation
from app.utils.file_validation import validate_upload_file
from app.utils.s3_key_builder import (
    assessment_submission_key,
    certificate_key,
    course_resource_key,
    course_thumbnail_key,
    lesson_file_key,
    profile_photo_key,
    quiz_attachment_key,
)


class Upload:
    def __init__(self, filename: str, content_type: str, size: int = 10) -> None:
        self.filename = filename
        self.content_type = content_type
        self.file = BytesIO(b"x" * size)


def test_mixed_lesson_file_types_are_detected():
    assert validate_upload_file(Upload("lesson.mp4", "video/mp4")).file_type == "video"
    assert validate_upload_file(Upload("notes.pdf", "application/pdf")).file_type == "document"
    assert validate_upload_file(Upload("diagram.png", "image/png")).file_type == "image"
    assert validate_upload_file(Upload("voice.mp3", "audio/mpeg")).file_type == "audio"


def test_invalid_extension_is_rejected():
    with pytest.raises(HTTPException) as exc:
        validate_upload_file(Upload("malware.exe", "application/octet-stream"))

    assert exc.value.status_code == 400


def test_invalid_mime_type_is_rejected_even_with_valid_extension():
    with pytest.raises(HTTPException) as exc:
        validate_upload_file(Upload("notes.pdf", "text/plain"))

    assert exc.value.status_code == 400


def test_size_limit_uses_http_413(monkeypatch):
    monkeypatch.setitem(
        file_validation.MAX_SIZE_BY_TYPE,
        "image",
        1,
    )

    with pytest.raises(HTTPException) as exc:
        validate_upload_file(Upload("profile.jpg", "image/jpeg", size=2))

    assert exc.value.status_code == 413


def test_keys_use_uuid_filename_not_original_name():
    _, lesson_key = lesson_file_key("lesson-1", "video", ".mp4")
    _, profile_key = profile_photo_key("teacher", "teacher-1", ".jpg")

    assert lesson_key.startswith("lessons/videos/lesson-1/")
    assert lesson_key.endswith(".mp4")
    assert "lesson.mp4" not in lesson_key
    assert profile_key.startswith("profiles/teachers/teacher-1/profile/")


def test_required_s3_prefixes_are_prefix_first():
    _, thumbnail_key = course_thumbnail_key("course-1", ".jpg")
    _, resource_key = course_resource_key("course-1", ".pdf")
    _, document_key = lesson_file_key("lesson-1", "document", ".pdf")
    _, submission_key = assessment_submission_key("assessment-1", "student-1", ".pdf")
    _, quiz_key = quiz_attachment_key("quiz-1", ".png")
    _, cert_key = certificate_key("student-1", "certificate-1")

    assert thumbnail_key.startswith("courses/thumbnails/course-1/")
    assert resource_key.startswith("courses/resources/course-1/")
    assert document_key.startswith("lessons/documents/lesson-1/")
    assert submission_key.startswith("assessments/submissions/assessment-1/student-1/")
    assert quiz_key.startswith("quizzes/attachments/quiz-1/")
    assert cert_key.startswith("certificates/student-1/certificate-1/")
