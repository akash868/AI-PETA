from pydantic import (
    BaseModel,
    Field,
    field_validator,
)

from app.core.enums import CourseLevel


class CourseLandingPageUpdateRequest(BaseModel):
    course_title: str = Field(..., max_length=200)
    course_subtitle: str = Field(..., max_length=300)
    course_description: str = Field(..., max_length=2000)
    language: str = Field(..., max_length=50)
    level: CourseLevel
    category_id: str = Field(..., max_length=100)

    @field_validator(
        "course_title",
        "course_subtitle",
        "course_description",
        "language",
        "category_id",
    )
    @classmethod
    def validate_fields(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("This field cannot be empty.")

        return value

    @field_validator("course_title")
    @classmethod
    def validate_course_title(cls, value: str) -> str:
        if len(value) < 3:
            raise ValueError(
                "Course title must contain at least 5 characters."
            )
        return value

    @field_validator("course_subtitle")
    @classmethod
    def validate_course_subtitle(cls, value: str) -> str:
        if len(value) < 3:
            raise ValueError(
                "Course subtitle must contain at least 5 characters."
            )
        return value

    @field_validator("course_description")
    @classmethod
    def validate_course_description(cls, value: str) -> str:
        if len(value) < 3:
            raise ValueError(
                "Course description must contain at least 10 characters."
            )
        return value

class CourseLandingPageResponse(BaseModel):
    course_builder_id: str

    course_title: str

    course_subtitle: str

    course_description: str

    language: str

    level: CourseLevel | None

    category_id: str

    thumbnail_url: str | None

    current_step: str | None

    progress_percentage: int