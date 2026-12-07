from pydantic import (
    BaseModel,
    Field,
    field_validator,
)


class CourseMessagesUpdateRequest(BaseModel):
    welcome_message: str | None = Field(
        default=None,
        max_length=5000,
    )

    completion_message: str | None = Field(
        default=None,
        max_length=5000,
    )

    @field_validator(
        "welcome_message",
        "completion_message",
    )
    @classmethod
    def strip_messages(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        value = value.strip()

        return value or None


class CourseMessagesResponse(BaseModel):
    course_builder_id: str

    welcome_message: str | None

    completion_message: str | None

    current_step: str | None

    progress_percentage: int