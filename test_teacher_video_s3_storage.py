from io import BytesIO
from app.services.content_url_service import (
    build_s3_content_url,
    parse_s3_content_url,
    resolve_secure_content_url,
)
from app.services.video_transcript_service import format_transcript_for_course_context
from app.services.lesson_content_service import LessonService
from app.ml.video_rag.video_transcriber import Transcript, TranscriptSegment
from app.utils import course_builder_curriculum_utils as curriculum_utils


class Upload:
    def __init__(self, filename: str, content_type: str, content: bytes) -> None:
        self.filename = filename
        self.content_type = content_type
        self.file = BytesIO(content)


class FakeS3Service:
    uploaded = []

    def __init__(self, bucket_name=None, region_name=None) -> None:
        self.bucket_name = bucket_name or "test-bucket"

    @staticmethod
    def build_s3_key(*parts: str) -> str:
        return "/".join(part.strip("/") for part in parts if part)

    def upload_fileobj(self, fileobj, object_key, content_type=None) -> None:
        FakeS3Service.uploaded.append(
            {
                "object_key": object_key,
                "content_type": content_type,
                "content": fileobj.read(),
            }
        )


def test_build_and_parse_s3_content_url():
    content_url = build_s3_content_url("bucket", "courses/course-1/video.mp4")

    assert content_url == "s3://bucket/courses/course-1/video.mp4"
    assert parse_s3_content_url(content_url) == (
        "bucket",
        "courses/course-1/video.mp4",
    )
    assert parse_s3_content_url("videos/local.mp4") is None


def test_resolves_s3_content_url_to_presigned_url(monkeypatch):
    class PresigningS3:
        def __init__(self, bucket_name=None, region_name=None) -> None:
            self.bucket_name = bucket_name

        def generate_presigned_url(self, object_key, expires_in=None):
            return f"https://signed.example/{self.bucket_name}/{object_key}?X-Amz-Signature=test"

    import app.services.content_url_service as content_url_service

    monkeypatch.setattr(content_url_service, "S3Service", PresigningS3)

    assert resolve_secure_content_url("videos/local.mp4") == "videos/local.mp4"
    assert resolve_secure_content_url("s3://bucket/lessons/1/videos/a.mp4") == (
        "https://signed.example/bucket/lessons/1/videos/a.mp4?X-Amz-Signature=test"
    )


def test_course_builder_video_upload_stores_in_s3(monkeypatch):
    FakeS3Service.uploaded = []
    monkeypatch.setattr(curriculum_utils, "S3Service", FakeS3Service)
    monkeypatch.setattr(curriculum_utils, "get_video_duration", lambda _: 42)
    monkeypatch.setattr(
        curriculum_utils,
        "extract_video_transcript_text",
        lambda *_, **__: "Video transcript text",
    )

    result = curriculum_utils.upload_video_content(
        Upload("intro.mp4", "video/mp4", b"video-bytes"),
        course_builder_id="builder-1",
        lecture_id="lecture-1",
    )

    assert result["content_url"].startswith("s3://test-bucket/")
    assert result["duration_seconds"] == 42
    assert result["text_content"] == "Video transcript text"
    assert result["file_size"] == len(b"video-bytes")
    assert FakeS3Service.uploaded[0]["object_key"].startswith(
        "lessons/videos/course-builders/builder-1/lectures/lecture-1/"
    )
    assert FakeS3Service.uploaded[0]["content"] == b"video-bytes"


def test_course_builder_pdf_upload_stores_in_s3(monkeypatch):
    class FakePdfReader:
        def __init__(self, path: str) -> None:
            self.pages = [object(), object()]

    FakeS3Service.uploaded = []
    monkeypatch.setattr(curriculum_utils, "S3Service", FakeS3Service)
    monkeypatch.setattr(curriculum_utils, "PdfReader", FakePdfReader)

    result = curriculum_utils.upload_pdf_content(
        Upload("notes.pdf", "application/pdf", b"%PDF-test"),
        course_builder_id="builder-1",
        lecture_id="lecture-1",
    )

    assert result["content_url"].startswith("s3://test-bucket/")
    assert result["content_url"].endswith(".pdf")
    assert result["page_count"] == 2
    assert result["file_size"] == len(b"%PDF-test")
    assert FakeS3Service.uploaded[0]["object_key"].startswith(
        "lessons/documents/course-builders/builder-1/lectures/lecture-1/"
    )
    assert FakeS3Service.uploaded[0]["content"] == b"%PDF-test"


def test_teacher_lesson_video_upload_stores_in_s3(monkeypatch):
    FakeS3Service.uploaded = []
    monkeypatch.setattr(
        "app.services.lesson_content_service.S3Service",
        FakeS3Service,
    )
    monkeypatch.setattr(
        LessonService,
        "_get_video_duration",
        staticmethod(lambda _: 30),
    )
    monkeypatch.setattr(
        "app.services.lesson_content_service.extract_video_transcript_text",
        lambda *_, **__: "Lesson transcript text",
    )

    service = LessonService(db=None)
    content_url, file_size, duration, text_content = service._store_video_in_s3(
        "lesson-1",
        Upload("lesson.mp4", "video/mp4", b"lesson-video"),
    )

    assert content_url.startswith("s3://test-bucket/")
    assert file_size == len(b"lesson-video")
    assert duration == 30
    assert text_content == "Lesson transcript text"
    assert FakeS3Service.uploaded[0]["object_key"].startswith(
        "lessons/videos/lesson-1/"
    )


def test_formats_video_transcript_for_course_context():
    transcript = Transcript(
        source_type="video",
        video_name="lesson-1",
        language="en",
        segments=[
            TranscriptSegment(
                segment_id=0,
                start=3.2,
                end=8.9,
                text="A for loop repeats a block for each item.",
            )
        ],
    )

    text = format_transcript_for_course_context(transcript, "loops.mp4")

    assert text is not None
    assert "Video transcript: loops.mp4" in text
    assert "[00:03 - 00:08]" in text
    assert "for loop repeats" in text
