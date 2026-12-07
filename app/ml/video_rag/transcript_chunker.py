from __future__ import annotations

from dataclasses import asdict, dataclass

from app.ml.video_rag.config import VideoRagSettings, get_video_rag_settings
from app.ml.video_rag.video_transcriber import Transcript, TranscriptSegment


class ChunkingError(RuntimeError):
    pass


@dataclass
class TranscriptChunk:
    text: str
    video_name: str
    source_type: str
    chunk_id: str
    start_time: float
    end_time: float
    video_id: str
    student_profile_id: str

    def to_dict(self) -> dict:
        return asdict(self)


class TranscriptChunker:
    def __init__(self, settings: VideoRagSettings | None = None) -> None:
        self.settings = settings or get_video_rag_settings()

    def chunk_transcript(
        self,
        transcript: Transcript,
        video_id: str,
        student_profile_id: str,
    ) -> list[TranscriptChunk]:
        segments = [segment for segment in transcript.segments if segment.text.strip()]
        if not segments:
            raise ChunkingError("Transcript has no non-empty segments to index.")

        chunks: list[TranscriptChunk] = []
        current_segments: list[TranscriptSegment] = []
        current_length = 0
        chunk_index = 0

        def flush_chunk() -> None:
            nonlocal chunk_index
            if not current_segments:
                return
            text = " ".join(segment.text for segment in current_segments).strip()
            if not text:
                return
            chunks.append(
                TranscriptChunk(
                    text=text,
                    video_name=transcript.video_name,
                    source_type=transcript.source_type,
                    chunk_id=f"{video_id}_chunk_{chunk_index:04d}",
                    start_time=current_segments[0].start,
                    end_time=current_segments[-1].end,
                    video_id=video_id,
                    student_profile_id=student_profile_id,
                )
            )
            chunk_index += 1

        for segment in segments:
            segment_length = len(segment.text) + 1
            if current_segments and current_length + segment_length > self.settings.chunk_size:
                flush_chunk()
                overlap_segments: list[TranscriptSegment] = []
                overlap_length = 0
                for previous_segment in reversed(current_segments):
                    previous_length = len(previous_segment.text) + 1
                    if overlap_length + previous_length > self.settings.chunk_overlap:
                        break
                    overlap_segments.insert(0, previous_segment)
                    overlap_length += previous_length
                current_segments = overlap_segments
                current_length = overlap_length

            current_segments.append(segment)
            current_length += segment_length

        flush_chunk()
        return chunks
