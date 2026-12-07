from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock

from fastapi import BackgroundTasks, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR
from app.core.database import SessionLocal
from app.ml.video_rag.config import get_video_rag_settings
from app.ml.video_rag.embedder import Embedder
from app.ml.video_rag.qdrant_store import QdrantStore
from app.ml.video_rag.retriever import Retriever, RetrievalError
from app.ml.video_rag.prompt_templates import (
    NOT_FOUND_MESSAGE,
    build_video_answer_prompt,
)
from app.ml.video_rag.transcript_chunker import TranscriptChunker
from app.ml.video_rag.video_processor import VideoProcessor
from app.ml.video_rag.video_transcriber import VideoTranscriber
from app.models.student_video_upload_model import (
    StudentVideoUpload,
    VideoProcessingStatus,
)
from app.services.gemini_service import GeminiServiceError, generate_tutor_reply
from app.services.s3_service import S3Service, S3StorageError
from app.utils.file_conent_validator import FileValidator

logger = logging.getLogger(__name__)
_qdrant_lock = RLock()
VIDEO_PROCESSING_STATUSES = {
    VideoProcessingStatus.UPLOADING,
    VideoProcessingStatus.UPLOADED,
    VideoProcessingStatus.PENDING,
    VideoProcessingStatus.PROCESSING,
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _safe_processing_error(exc: Exception) -> str:
    text = str(exc).strip()
    if not text:
        return "Video processing failed."
    allowed_messages = (
        "FFmpeg is required",
        "GROQ_API_KEY is required",
        "The groq package is required",
        "The FlagEmbedding package is required",
        "The qdrant-client package is required",
        "The video did not produce any usable transcript text",
    )
    if any(message in text for message in allowed_messages):
        return text
    return "Video processing failed. Please try another video or try again later."


def _safe_filename(filename: str | None) -> str:
    raw_name = Path(filename or "video").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_name).strip("._")
    return cleaned or "video"


def _build_s3_object_key(student_profile_id: str, video_id: str, filename: str | None) -> str:
    safe_name = _safe_filename(filename)
    return S3Service.build_s3_key(
        "profiles",
        "students",
        student_profile_id,
        "videos",
        video_id,
        "original",
        safe_name,
    )


def _relative_to_base(path: Path) -> str:
    try:
        return path.resolve().relative_to(BASE_DIR).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _get_owned_video(
    db: Session,
    student_profile_id: str,
    video_id: str,
) -> StudentVideoUpload:
    video = (
        db.query(StudentVideoUpload)
        .filter(
            StudentVideoUpload.id == video_id,
            StudentVideoUpload.student_profile_id == student_profile_id,
        )
        .first()
    )
    if not video:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Video upload not found.",
        )
    return video


async def upload_student_video(
    db: Session,
    student_profile_id: str,
    file: UploadFile,
    background_tasks: BackgroundTasks,
) -> StudentVideoUpload:
    await FileValidator.validate_video(file)
    file.file.seek(0, 2)
    file_size = file.file.tell()
    file.file.seek(0)

    video = StudentVideoUpload(
        student_profile_id=student_profile_id,
        original_file_name=file.filename or "video",
        file_path="pending-s3-upload",
        storage_provider="s3",
        mime_type=file.content_type,
        file_size=file_size,
        status=VideoProcessingStatus.UPLOADING,
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    s3 = S3Service()
    object_key = _build_s3_object_key(student_profile_id, video.id, file.filename)
    try:
        s3.upload_fileobj(
            file.file,
            object_key=object_key,
            content_type=file.content_type,
        )
    except S3StorageError as exc:
        video.status = VideoProcessingStatus.FAILED
        video.processing_error = "Unable to upload video to secure storage."
        video.completed_at = _utc_now()
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to upload video to secure storage.",
        ) from exc

    video.file_path = object_key
    video.s3_bucket = s3.bucket_name
    video.s3_object_key = object_key
    video.status = VideoProcessingStatus.UPLOADED
    db.commit()
    db.refresh(video)

    background_tasks.add_task(process_student_video_task, video.id)
    return video


def list_student_videos(db: Session, student_profile_id: str) -> list[StudentVideoUpload]:
    return (
        db.query(StudentVideoUpload)
        .filter(StudentVideoUpload.student_profile_id == student_profile_id)
        .order_by(StudentVideoUpload.created_at.desc())
        .all()
    )


def get_student_video_status(
    db: Session,
    student_profile_id: str,
    video_id: str,
) -> StudentVideoUpload:
    return _get_owned_video(db, student_profile_id, video_id)


def get_student_video_access_url(
    db: Session,
    student_profile_id: str,
    video_id: str,
) -> str:
    video = _get_owned_video(db, student_profile_id, video_id)
    if video.storage_provider != "s3" or not video.s3_object_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Secure video object not found.",
        )

    try:
        return S3Service(bucket_name=video.s3_bucket).generate_presigned_url(
            video.s3_object_key
        )
    except S3StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to create a secure video URL.",
        ) from exc


def process_student_video_task(video_id: str) -> None:
    db = SessionLocal()
    try:
        process_student_video(db, video_id)
    finally:
        db.close()


def process_student_video(db: Session, video_id: str) -> None:
    video = db.query(StudentVideoUpload).filter(StudentVideoUpload.id == video_id).first()
    if not video:
        return

    video.status = VideoProcessingStatus.PROCESSING
    video.processing_error = None
    video.started_at = _utc_now()
    db.commit()

    store: QdrantStore | None = None
    temp_video_path: Path | None = None
    try:
        settings = get_video_rag_settings()
        output_stem = video.id
        if video.storage_provider == "s3":
            if not video.s3_object_key:
                raise RuntimeError("Video storage metadata is missing.")
            temp_video_path = settings.temp_directory / f"{video.id}{Path(video.original_file_name).suffix.lower()}"
            S3Service(bucket_name=video.s3_bucket).download_file(
                video.s3_object_key,
                temp_video_path,
            )
            video_path = temp_video_path
        else:
            from app.utils.file_conent_storage import FileStorage

            video_path = Path(FileStorage.get_absolute_path(video.file_path)).resolve()

        processor = VideoProcessor(settings)
        transcriber = VideoTranscriber(settings)
        chunker = TranscriptChunker(settings)
        embedder = Embedder(settings)
        store = QdrantStore(settings)

        audio_path = processor.extract_audio(video_path, output_stem=output_stem, force=True)
        transcript = transcriber.transcribe(audio_path, video_name=output_stem, force=True)
        chunks = chunker.chunk_transcript(
            transcript,
            video_id=video.id,
            student_profile_id=video.student_profile_id,
        )
        vectors = embedder.embed_batch([chunk.text for chunk in chunks])

        with _qdrant_lock:
            store.ensure_collection()
            chunk_count = store.upsert_chunks(chunks, vectors)

        video.transcript_path = _relative_to_base(transcriber.transcript_path(output_stem))
        video.extracted_text = json.dumps(
            {
                "language": transcript.language,
                "segment_count": len(transcript.segments),
                "chunk_count": chunk_count,
                "transcript_path": video.transcript_path,
            }
        )
        video.chunk_count = chunk_count
        video.status = VideoProcessingStatus.COMPLETED
        video.completed_at = _utc_now()
        db.commit()
    except Exception as exc:
        logger.exception("Video processing failed for upload=%s", video_id)
        video.status = VideoProcessingStatus.FAILED
        video.processing_error = _safe_processing_error(exc)
        video.completed_at = _utc_now()
        db.commit()
    finally:
        if store is not None:
            store.close()
        if temp_video_path is not None and temp_video_path.exists():
            temp_video_path.unlink()


def answer_question_from_video(
    db: Session,
    student_profile_id: str,
    video_id: str,
    question: str,
    history: list[dict] | None = None,
) -> tuple[str, list[str], int | None, int | None]:
    video = _get_owned_video(db, student_profile_id, video_id)

    if video.status in VIDEO_PROCESSING_STATUSES:
        return (
            "This video is still processing. Please wait until it is ready for questions.",
            [],
            None,
            None,
        )
    if video.status == VideoProcessingStatus.FAILED:
        return (
            video.processing_error or "This video could not be processed.",
            [],
            None,
            None,
        )
    if video.chunk_count <= 0:
        return (NOT_FOUND_MESSAGE, [], None, None)

    store: QdrantStore | None = None
    try:
        settings = get_video_rag_settings()
        embedder = Embedder(settings)
        store = QdrantStore(settings)
        retriever = Retriever(settings=settings, embedder=embedder, store=store)

        with _qdrant_lock:
            chunks = retriever.retrieve(
                question=question,
                video_id=video.id,
                student_profile_id=student_profile_id,
            )

        if not chunks:
            return (NOT_FOUND_MESSAGE, [], None, None)

        prompt, system_instruction = build_video_answer_prompt(
            question=question,
            chunks=chunks,
            history=history,
        )
        response_data, token_count, response_time_ms = generate_tutor_reply(
            prompt,
            system_instruction,
            "application/json",
        )
        answer = response_data.get("answer") or NOT_FOUND_MESSAGE
        follow_ups = response_data.get("follow_up_questions", [])
        if not isinstance(follow_ups, list):
            follow_ups = []
        return (answer, follow_ups[:4], token_count, response_time_ms)
    except RetrievalError:
        return (NOT_FOUND_MESSAGE, [], None, None)
    except GeminiServiceError as exc:
        logger.warning("Video AI tutor generation failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to generate a video answer right now.",
        ) from exc
    finally:
        if store is not None:
            store.close()
