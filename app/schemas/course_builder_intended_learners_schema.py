from pydantic import BaseModel, Field, field_validator


class IntendedLearnersUpdateRequest(BaseModel):
    learning_objectives: list[str] = Field(
        default_factory=list,
        max_length=20,
    )

    prerequisites: list[str] = Field(
        default_factory=list,
        max_length=20,
    )

    learning_outcomes: list[str] = Field(
        default_factory=list,
        max_length=20,
    )

    @field_validator(
        "learning_objectives",
        "prerequisites",
        "learning_outcomes",
    )
    @classmethod
    def validate_items(
        cls,
        values: list[str],
    ) -> list[str]:
        cleaned_values = []

        for value in values:
            cleaned_value = value.strip()

            if not cleaned_value:
                raise ValueError(
                    "Learning item content cannot be empty."
                )

            cleaned_values.append(cleaned_value)

        return cleaned_values


class IntendedLearnersResponse(BaseModel):
    course_builder_id: str

    learning_objectives: list[str]
    prerequisites: list[str]
    learning_outcomes: list[str]

    current_step: str | None
    progress_percentage: int


class CourseBuilderDraftResponse(BaseModel):
    id: str
    status: str
    current_step: str | None
    progress_percentage: int
    is_submitted: bool
    is_published: bool