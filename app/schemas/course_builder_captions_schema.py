from typing import Literal

from pydantic import BaseModel


CaptionLanguage = Literal[
    "en",
    "es",
    "fr",
    "de",
    "ar",
    "hi",
    "pt",
    "zh",
]


class CourseBuilderCaptionsResponse(BaseModel):
    course_builder_id: str

    caption_file_url: str | None
    caption_language: CaptionLanguage | None

    auto_generate_caption: bool

    current_step: str | None
    progress_percentage: int