from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from app.ml.video_rag.config import VideoRagSettings, get_video_rag_settings


class VideoProcessorError(RuntimeError):
    pass


class VideoProcessor:
    def __init__(self, settings: VideoRagSettings | None = None) -> None:
        self.settings = settings or get_video_rag_settings()

    def extract_audio(self, video_path: Path | str, output_stem: str, force: bool = True) -> Path:
        source = Path(video_path).expanduser().resolve()
        if not source.exists() or not source.is_file():
            raise VideoProcessorError("Video file was not found.")
        if source.suffix.lower() not in self.settings.supported_video_extensions:
            raise VideoProcessorError("Unsupported video format.")

        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise VideoProcessorError("FFmpeg is required for video audio extraction.")

        self.settings.audio_directory.mkdir(parents=True, exist_ok=True)
        output_path = self.settings.audio_directory / f"{output_stem}.wav"
        if output_path.exists() and not force:
            return output_path

        result = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-i",
                str(source),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-acodec",
                "pcm_s16le",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise VideoProcessorError("FFmpeg could not extract audio from this video.")
        if not output_path.exists() or output_path.stat().st_size == 0:
            raise VideoProcessorError("Audio extraction produced no usable output.")
        return output_path
