from pydantic import (
    BaseModel,
    Field,
)


class CourseAccessibilityUpdateRequest(BaseModel):
    audio_description: bool = False

    keyboard_navigation: bool = False

    high_contrast: bool = False

    image_alt_text_guidelines: str | None = Field(
        default=None,
        max_length=2000,
    )


class CourseAccessibilityResponse(BaseModel):
    course_builder_id: str

    audio_description: bool

    keyboard_navigation: bool

    high_contrast: bool

    image_alt_text_guidelines: str | None

    current_step: str | None

    progress_percentage: int