from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

from app.core.config import BASE_DIR, settings

load_dotenv(BASE_DIR / ".env")


def _env_str(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw)


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return float(raw)


def _env_path(name: str, default: str) -> Path:
    raw = os.getenv(name, default)
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = BASE_DIR / path
    return path.resolve()


@dataclass(frozen=True)
class VideoRagSettings:
    audio_directory: Path
    transcript_directory: Path
    qdrant_path: Path
    temp_directory: Path
    collection_name: str = "student_video_uploads"
    embedding_model: str = "BAAI/bge-m3"
    embedding_dimension: int = 1024
    chunk_size: int = 900
    chunk_overlap: int = 150
    retrieval_limit: int = 4
    retrieval_score_threshold: float = 0.4
    groq_api_key: str | None = None
    groq_stt_model: str = "whisper-large-v3-turbo"
    stt_timeout_seconds: int = 120
    supported_video_extensions: tuple[str, ...] = field(
        default_factory=lambda: (".mp4", ".mov", ".avi", ".mkv")
    )
    supported_audio_extensions: tuple[str, ...] = field(
        default_factory=lambda: (".wav",)
    )

    def __post_init__(self) -> None:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("VIDEO_RAG_CHUNK_OVERLAP must be smaller than VIDEO_RAG_CHUNK_SIZE.")
        for directory in (
            self.audio_directory,
            self.transcript_directory,
            self.qdrant_path,
            self.temp_directory,
        ):
            directory.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_video_rag_settings() -> VideoRagSettings:
    return VideoRagSettings(
        audio_directory=_env_path("VIDEO_RAG_AUDIO_DIR", "data/video_rag/audio"),
        transcript_directory=_env_path("VIDEO_RAG_TRANSCRIPT_DIR", "data/video_rag/transcripts"),
        qdrant_path=_env_path("VIDEO_RAG_QDRANT_PATH", "data/video_rag/qdrant_storage"),
        temp_directory=_env_path("VIDEO_RAG_TEMP_DIR", "data/video_rag/tmp"),
        collection_name=_env_str("VIDEO_RAG_QDRANT_COLLECTION", "student_video_uploads"),
        embedding_model=_env_str("VIDEO_RAG_EMBEDDING_MODEL", "BAAI/bge-m3"),
        embedding_dimension=_env_int("VIDEO_RAG_EMBEDDING_DIMENSION", 1024),
        chunk_size=_env_int("VIDEO_RAG_CHUNK_SIZE", 900),
        chunk_overlap=_env_int("VIDEO_RAG_CHUNK_OVERLAP", 150),
        retrieval_limit=_env_int("VIDEO_RAG_RETRIEVAL_LIMIT", 4),
        retrieval_score_threshold=_env_float("VIDEO_RAG_RETRIEVAL_SCORE_THRESHOLD", 0.4),
        groq_api_key=_env_str("GROQ_API_KEY") or _env_str("LLAMA_API_KEY"),
        groq_stt_model=_env_str("GROQ_STT_MODEL", "whisper-large-v3-turbo"),
        stt_timeout_seconds=_env_int("VIDEO_RAG_STT_TIMEOUT_SECONDS", 120),
    )
