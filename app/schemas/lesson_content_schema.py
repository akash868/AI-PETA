from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.lesson_model import LessonType




class LessonBaseSchema(BaseModel):
    module_id: str = Field(..., description="Module ID")
    lesson_title: str = Field(..., min_length=1, max_length=255)
    # lesson_description: Optional[str] = None



class LessonUploadSchema(BaseModel):
    module_id: str = Field(..., description="Module ID")
    lesson_id: str = Field(..., description="Lesson ID")
    lesson_type: LessonType
    # lesson_description: Optional[str] = None

    duration_seconds: int = Field(
        default=0,
        ge=0,
        description="Duration in seconds"
    )




class LessonTextSchema(LessonBaseSchema):
    lesson_type: LessonType = LessonType.TEXT

    text_content: str = Field(
        ...,
        min_length=1
    )

    duration_seconds: int = 0

    # display_order: int = Field(
    #     ...,
    #     ge=1
    # )


class LessonUpdateSchema(BaseModel):
    lesson_title: Optional[str] = Field(
        default=None,
        max_length=255
    )

    # lesson_description: Optional[str] = None

    display_order: Optional[int] = Field(
        default=None,
        ge=1
    )

    # duration_minutes: Optional[int] = Field(
    #     default=None,
    #     ge=0
    # )


class LessonContentResponse(BaseModel):
    content_url: Optional[str] = None

    text_content: Optional[str] = None

    original_file_name: Optional[str] = None

    file_size: Optional[int] = None

    mime_type: Optional[str] = None

    page_count: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)

class LessonResponseSchema(BaseModel):
    id: str

    module_id: str

    lesson_title: str

    # lesson_description: Optional[str]

    lesson_type: LessonType

    duration_seconds: int | None

    display_order: int

    created_at: datetime

    updated_at: Optional[datetime]

    lesson_content: Optional[LessonContentResponse]

    status: str = "Active"

    model_config = ConfigDict(from_attributes=True)


class LessonSummarySchema(BaseModel):
    id: str

    lesson_title: str

    lesson_type: LessonType

    duration_seconds: int | None 

    display_order: int

    created_at: datetime

    status: str = "Active"

    model_config = ConfigDict(from_attributes=True)

class LessonListSchema(BaseModel):
    lessons: list[LessonSummarySchema]