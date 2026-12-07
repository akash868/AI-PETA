from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.enums import CourseFormat


EstimatedDuration = Literal[
    "Under 1 hour",
    "1-3 hours",
    "3-6 hours",
    "6-12 hours",
    "12-20 hours",
    "20+ hours",
]


PlannedSections = Literal[
    "1-3",
    "4-6",
    "7-10",
    "10-15",
    "15+",
]


class CourseStructureUpdateRequest(BaseModel):
    course_outline: str | None = Field(
        default=None,
        max_length=500,
    )

    course_format: CourseFormat | None = None

    estimated_duration: EstimatedDuration | None = None

    planned_sections: PlannedSections | None = None

    @field_validator("course_outline")
    @classmethod
    def validate_course_outline(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return value

        cleaned_value = value.strip()

        if not cleaned_value:
            raise ValueError(
                "Course outline cannot be empty."
            )

        return cleaned_value


class CourseStructureResponse(BaseModel):
    course_builder_id: str

    course_outline: str | None
    course_format: CourseFormat | None
    estimated_duration: str | None
    planned_sections: str | None

    current_step: str | None
    progress_percentage: int