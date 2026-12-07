from datetime import datetime

from pydantic import (
    BaseModel,
    Field,
    field_validator,
)


class CoursePromotionsUpdateRequest(BaseModel):
    coupon_code: str | None = Field(
        default=None,
        max_length=100,
    )

    discount_percentage: int | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    expiry_date: datetime | None = None

    affiliate_link: str | None = Field(
        default=None,
        max_length=500,
    )

    @field_validator(
        "coupon_code",
        "affiliate_link",
    )
    @classmethod
    def strip_strings(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        value = value.strip()

        return value or None


class CoursePromotionsResponse(BaseModel):
    course_builder_id: str

    coupon_code: str | None

    discount_percentage: int | None

    expiry_date: datetime | None

    affiliate_link: str | None

    current_step: str | None

    progress_percentage: int