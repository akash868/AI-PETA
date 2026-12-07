from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.ml.video_rag.config import VideoRagSettings, get_video_rag_settings


class TranscriptionError(RuntimeError):
    pass


@dataclass
class TranscriptSegment:
    segment_id: int
    start: float
    end: float
    text: str


@dataclass
class Transcript:
    source_type: str
    video_name: str
    language: str
    segments: list[TranscriptSegment] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "source_type": self.source_type,
            "video_name": self.video_name,
            "language": self.language,
            "segments": [asdict(segment) for segment in self.segments],
        }


class VideoTranscriber:
    def __init__(self, settings: VideoRagSettings | None = None) -> None:
        self.settings = settings or get_video_rag_settings()
        self._client = None

    def transcribe(self, audio_path: Path | str, video_name: str, force: bool = True) -> Transcript:
        audio_path = Path(audio_path).expanduser().resolve()
        if not audio_path.exists() or not audio_path.is_file():
            raise TranscriptionError("Extracted audio file was not found.")
        if audio_path.suffix.lower() not in self.settings.supported_audio_extensions:
            raise TranscriptionError("Unsupported audio format.")

        transcript_path = self.transcript_path(video_name)
        if transcript_path.exists() and not force:
            return self._load_transcript(transcript_path)

        client = self._get_client()
        try:
            with open(audio_path, "rb") as audio_file:
                response = client.audio.transcriptions.create(
                    file=(audio_path.name, audio_file.read()),
                    model=self.settings.groq_stt_model,
                    response_format="verbose_json",
                    timestamp_granularities=["segment"],
                    timeout=self.settings.stt_timeout_seconds,
                )
        except Exception as exc:
            raise TranscriptionError("Speech-to-text processing failed.") from exc

        segments = []
        for index, raw_segment in enumerate(getattr(response, "segments", None) or []):
            text = self._clean_text(getattr(raw_segment, "text", "") or "")
            if not text:
                continue
            segments.append(
                TranscriptSegment(
                    segment_id=index,
                    start=round(float(getattr(raw_segment, "start", 0.0) or 0.0), 2),
                    end=round(float(getattr(raw_segment, "end", 0.0) or 0.0), 2),
                    text=text,
                )
            )

        if not segments:
            raise TranscriptionError("The video did not produce any usable transcript text.")

        transcript = Transcript(
            source_type="video",
            video_name=video_name,
            language=getattr(response, "language", None) or "unknown",
            segments=segments,
        )
        self._save_transcript(transcript)
        return transcript

    def transcript_path(self, video_name: str) -> Path:
        return self.settings.transcript_directory / f"{video_name}.json"

    def _get_client(self):
        if self._client is not None:
            return self._client
        if not self.settings.groq_api_key:
            raise TranscriptionError("GROQ_API_KEY is required for video transcription.")
        try:
            from groq import Groq
        except ImportError as exc:
            raise TranscriptionError("The groq package is required for video transcription.") from exc
        self._client = Groq(api_key=self.settings.groq_api_key)
        return self._client

    def _save_transcript(self, transcript: Transcript) -> None:
        self.settings.transcript_directory.mkdir(parents=True, exist_ok=True)
        self.transcript_path(transcript.video_name).write_text(
            json.dumps(transcript.to_dict(), indent=2),
            encoding="utf-8",
        )

    def _load_transcript(self, transcript_path: Path) -> Transcript:
        data = json.loads(transcript_path.read_text(encoding="utf-8"))
        return Transcript(
            source_type=data.get("source_type", "video"),
            video_name=data["video_name"],
            language=data.get("language", "unknown"),
            segments=[TranscriptSegment(**segment) for segment in data.get("segments", [])],
        )

    @staticmethod
    def _clean_text(text: str) -> str:
        return re.sub(r"\s+", " ", text).strip()
