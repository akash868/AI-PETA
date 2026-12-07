from __future__ import annotations

import logging
from pathlib import Path

from app.ml.video_rag.video_processor import VideoProcessor
from app.ml.video_rag.video_transcriber import Transcript, VideoTranscriber

logger = logging.getLogger(__name__)


def extract_video_transcript_text(
    video_path: Path,
    output_stem: str,
    video_name: str,
) -> str | None:
    try:
        processor = VideoProcessor()
        transcriber = VideoTranscriber()
        audio_path = processor.extract_audio(
            video_path,
            output_stem=output_stem,
            force=True,
        )
        try:
            transcript = transcriber.transcribe(
                audio_path,
                video_name=output_stem,
                force=True,
            )
        finally:
            if audio_path.exists():
                audio_path.unlink()
    except Exception:
        logger.exception(
            "Could not extract transcript for teacher video=%s",
            video_name,
        )
        return None

    return format_transcript_for_course_context(transcript, video_name)


def format_transcript_for_course_context(
    transcript: Transcript,
    video_name: str,
) -> str | None:
    lines = [
        f"Video transcript: {video_name}",
        f"Detected language: {transcript.language}",
        "",
    ]

    for segment in transcript.segments:
        text = segment.text.strip()
        if not text:
            continue
        lines.append(
            f"[{_format_time(segment.start)} - {_format_time(segment.end)}] {text}"
        )

    return "\n".join(lines).strip() if len(lines) > 3 else None


def _format_time(seconds: float) -> str:
    total_seconds = max(0, int(seconds))
    minutes, second = divmod(total_seconds, 60)
    hours, minute = divmod(minutes, 60)
    if hours:
        return f"{hours:02d}:{minute:02d}:{second:02d}"
    return f"{minute:02d}:{second:02d}"
