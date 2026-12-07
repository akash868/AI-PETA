from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict

from app.core.enums import (
    CourseBuilderStatus,
    CourseFormat,
    VideoResolution,
    CourseLevel,
    PricingType,
    LearningItemType
)


class CourseBuilderOverviewStepResponse(BaseModel):
    name: str
    is_completed: bool
    is_current: bool
    completed_at: datetime | None


class CourseBuilderOverviewResponse(BaseModel):
    course_builder_id: str
    status: str
    current_step: str | None
    progress_percentage: int
    completed_steps: int
    total_steps: int
    is_submitted: bool
    is_published: bool
    steps: list[CourseBuilderOverviewStepResponse]
class CourseLandingPageResponse(BaseModel):
    course_builder_id: str

    course_title: str | None
    course_subtitle: str | None
    course_description: str | None

    language: str | None
    level: CourseLevel | None
    category_id: str | None
    thumbnail_url: str | None


class CourseStructureResponse(BaseModel):
    course_outline: str | None
    course_format: CourseFormat | None
    estimated_duration: str | None
    planned_sections: str | None


class CourseFilmEditResponse(BaseModel):
    intro_video_url: str | None
    raw_footage_url: str | None
    video_resolution: VideoResolution | None


class CourseCaptionsResponse(BaseModel):
    caption_file_url: str | None
    caption_language: str | None
    auto_generate_caption: bool


class CourseAccessibilityResponse(BaseModel):
    audio_description: bool
    keyboard_navigation: bool
    high_contrast: bool
    image_alt_text_guidelines: str | None


class CoursePricingResponse(BaseModel):
    pricing_type: PricingType | None
    custom_price: Decimal | None
    free_preview: bool


class CoursePromotionsResponse(BaseModel):
    coupon_code: str | None
    discount_percentage: int | None
    expiry_date: datetime | None
    affiliate_link: str | None


class CourseMessagesResponse(BaseModel):
    welcome_message: str | None
    completion_message: str | None


class CourseWorkflowResponse(BaseModel):
    progress_percentage: int
    current_step: str | None

    status: CourseBuilderStatus
    is_submitted: bool
    is_published: bool

    submitted_at: datetime | None
    published_at: datetime | None

class IntendedLearnersResponse(BaseModel):
    objectives: list[str]
    requirements: list[str]
    audience: list[str]

class GetCourseBuilderResponse(BaseModel):
    course_landing_page: CourseLandingPageResponse
    course_structure: CourseStructureResponse
    film_and_edit: CourseFilmEditResponse
    captions: CourseCaptionsResponse
    accessibility: CourseAccessibilityResponse
    pricing: CoursePricingResponse
    promotions: CoursePromotionsResponse
    course_messages: CourseMessagesResponse
    intended_learners:IntendedLearnersResponse
    workflow: CourseWorkflowResponse

    model_config = ConfigDict(from_attributes=True)