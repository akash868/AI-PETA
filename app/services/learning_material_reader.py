from __future__ import annotations

import logging
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from app.core.config import BASE_DIR
from app.models.file_attachment_model import FileAttachment
from app.models.lesson_content_model import LessonContent
from app.services.content_url_service import parse_s3_content_url
from app.services.s3_service import S3Service, S3StorageError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    text: str


class LearningMaterialReadError(RuntimeError):
    pass


def extract_pdf_pages(path: Path) -> list[ExtractedPage]:
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
    except Exception as exc:
        raise LearningMaterialReadError("Unable to read PDF content.") from exc

    pages: list[ExtractedPage] = []
    for index, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append(ExtractedPage(page_number=index, text=text))
    return pages


@contextmanager
def lesson_content_file_path(content: LessonContent) -> Iterator[Path | None]:
    if not content.content_url:
        yield None
        return

    s3_location = parse_s3_content_url(content.content_url)
    if s3_location:
        bucket, object_key = s3_location
        suffix = Path(content.original_file_name or object_key).suffix
        temp_file: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as handle:
                temp_file = Path(handle.name)

            S3Service(bucket_name=bucket).download_file(object_key, temp_file)
            yield temp_file
        except S3StorageError:
            logger.exception(
                "Could not download lesson content object=%s",
                object_key,
            )
            yield None
        finally:
            if temp_file is not None and temp_file.exists():
                temp_file.unlink()
        return

    path = (BASE_DIR / "uploads" / content.content_url).resolve()
    uploads_root = (BASE_DIR / "uploads").resolve()

    try:
        path.relative_to(uploads_root)
    except ValueError:
        logger.warning(
            "Ignoring lesson content path outside uploads: %s",
            content.content_url,
        )
        yield None
        return

    yield path if path.exists() else None


@contextmanager
def attachment_file_path(attachment: FileAttachment) -> Iterator[Path | None]:
    suffix = Path(attachment.original_file_name or attachment.file_name).suffix
    temp_file: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as handle:
            temp_file = Path(handle.name)

        S3Service(bucket_name=attachment.s3_bucket).download_file(
            attachment.s3_key,
            temp_file,
        )
        yield temp_file
    except S3StorageError:
        logger.exception(
            "Could not download learning material attachment=%s",
            attachment.id,
        )
        yield None
    finally:
        if temp_file is not None and temp_file.exists():
            temp_file.unlink()
