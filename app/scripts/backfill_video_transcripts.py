from __future__ import annotations

import argparse
import logging

from sqlalchemy.orm import joinedload

from app.core.database import SessionLocal
from app.models.lesson_content_model import LessonContent
from app.models.lesson_model import Lesson, LessonType
from app.services.learning_material_reader import lesson_content_file_path
from app.services.video_transcript_service import extract_video_transcript_text

logger = logging.getLogger(__name__)


def backfill_video_transcripts(
    lesson_id: str | None = None,
    force: bool = False,
    dry_run: bool = False,
) -> int:
    db = SessionLocal()
    updated = 0
    try:
        query = (
            db.query(Lesson)
            .options(joinedload(Lesson.lesson_content))
            .filter(Lesson.lesson_type == LessonType.VIDEO)
        )
        if lesson_id:
            query = query.filter(Lesson.id == lesson_id)

        lessons = query.order_by(Lesson.created_at.asc()).all()
        for lesson in lessons:
            content: LessonContent | None = lesson.lesson_content
            if content is None or not content.content_url:
                logger.info("Skipping lesson=%s because no video content is attached.", lesson.id)
                continue

            if content.text_content and content.text_content.strip() and not force:
                logger.info("Skipping lesson=%s because transcript already exists.", lesson.id)
                continue

            logger.info("Processing lesson=%s video=%s", lesson.id, content.original_file_name)
            if dry_run:
                continue

            with lesson_content_file_path(content) as path:
                if path is None:
                    logger.warning("Could not read video file for lesson=%s.", lesson.id)
                    continue

                transcript_text = extract_video_transcript_text(
                    path,
                    output_stem=f"lesson_{lesson.id}",
                    video_name=content.original_file_name or lesson.lesson_title,
                )

            if not transcript_text:
                logger.warning("No transcript was produced for lesson=%s.", lesson.id)
                continue

            content.text_content = transcript_text
            updated += 1

        if updated:
            db.commit()
        return updated
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Populate missing text transcripts for video lesson content."
    )
    parser.add_argument("--lesson-id", help="Only process one lesson id.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Regenerate transcripts even when text_content already exists.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List eligible lessons without changing the database.",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    updated = backfill_video_transcripts(
        lesson_id=args.lesson_id,
        force=args.force,
        dry_run=args.dry_run,
    )
    logger.info("Updated %s video lesson transcript(s).", updated)


if __name__ == "__main__":
    main()
