from decimal import Decimal

from pydantic import (
    BaseModel,
    Field,
    model_validator,
)

from app.core.enums import PricingType


class CoursePricingUpdateRequest(BaseModel):
    pricing_type: PricingType

    custom_price: Decimal | None = Field(
        default=None,
        ge=0,
        decimal_places=2,
    )

    free_preview: bool = False

    @model_validator(mode="after")
    def validate_pricing(self):
        if (
            self.pricing_type == PricingType.FREE
            and self.custom_price is not None
        ):
            raise ValueError(
                "Free courses cannot have a custom price."
            )

        if (
            self.pricing_type == PricingType.CUSTOM
            and self.custom_price is None
        ):
            raise ValueError(
                "Custom price is required for custom pricing."
            )

        if (
            self.pricing_type != PricingType.CUSTOM
            and self.pricing_type != PricingType.FREE
        ):
            self.custom_price = None

        return self


class CoursePricingResponse(BaseModel):
    course_builder_id: str

    pricing_type: PricingType | None

    custom_price: Decimal | None

    free_preview: bool

    current_step: str | None

    progress_percentage: int