import re
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.schemas.user_schema import normalize_address, normalize_pincode, normalize_place_name
from app.core.enums import (
    GradeLevel,
    LearningStyle,
)
PHONE_REGEX = re.compile(
    r"^\+?[0-9]{10,15}$"
)

class StudentProfileUpdate(BaseModel):
    """Request body for PATCH /student/profile."""

    full_name: str | None = Field(
        default=None,
        min_length=3,
        max_length=100,
    )

    grade: GradeLevel | None = None

    school_name: str | None = Field(
        default=None,
        min_length=3,
        max_length=255,
    )

    learning_interests: list[UUID] | None = Field(
    default=None,
    max_length=5,
)

    @field_validator("learning_interests")
    @classmethod
    def validate_learning_interests(
        cls,
        value: list[UUID] | None,
            ) -> list[UUID] | None:
        if value is None:
            return value

        if len(value) == 0:
            raise ValueError("At least one learning interest must be selected.")

        return list(dict.fromkeys(value))

    # phone_number: str | None = None

    # @field_validator("phone_number")
    # @classmethod
    # def validate_phone_number(cls, value):
 
    #     if value is None:
    #         return value
 
    #     if not PHONE_REGEX.match(value):
    #         raise ValueError("Invalid phone number format.")
 
    #     return value

    preferred_learning_style: LearningStyle | None = None

    address: str | None = None
    city: str | None = None
    state: str | None = None
    pincode: str | None = None
    country_id: str | None = None

    @field_validator("city")
    @classmethod
    def validate_city(cls, value: str | None) -> str | None:
        return normalize_place_name(value, "City")

    @field_validator("state")
    @classmethod
    def validate_state(cls, value: str | None) -> str | None:
        # Membership in the country's state list is checked in set_user_state.
        return (value.strip() or None) if value is not None else None

    @field_validator("pincode")
    @classmethod
    def validate_pincode(cls, value: str | None) -> str | None:
        return normalize_pincode(value)

    @field_validator("address")
    @classmethod
    def validate_address(cls, value: str | None) -> str | None:
        return normalize_address(value)

    @field_validator("full_name", "school_name")
    @classmethod
    def normalize_text(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        return " ".join(value.split())


    @model_validator(mode="after")
    def validate_at_least_one_field(self):
        if not self.model_fields_set:
            raise ValueError(
                "At least one profile field must be provided."
            )

        return self


class StudentProfileResponse(BaseModel):
    """Response for profile view, update, and image upload."""

    id: UUID
    full_name: str
    email: EmailStr | None = None
    grade: GradeLevel | None = None
    school_name: str | None = None
    phone_number: str | None = None
    reference_email: EmailStr | None = None
    reference_phone_number: str | None = None

    learning_interests: list[UUID] = Field(
        default_factory=list
    )

    preferred_learning_style: LearningStyle | None = None
    profile_image: str | None = None
    student_id: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    pincode: str | None = None
    country_id: str | None = None
    country_name: str | None = None

    model_config = ConfigDict(
        from_attributes=True
    )

class StudentPasswordUpdate(BaseModel):
    current_password: str
    new_password: str
    confirm_password: str

    @field_validator("current_password")
    @classmethod
    def validate_current_password(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Current password is required.")

        return value

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("New password is required.")

        if len(value) < 8:
            raise ValueError("New password must be at least 8 characters.")

        return value


class StudentProfileImageResponse(BaseModel):
    message: str
    profile_image: str


class StudentDashboardResponse(BaseModel):
    full_name: str
    grade: GradeLevel

    learning_interests: list[UUID] = Field(
        default_factory=list
    )

    pending_tasks: int = Field(
        default=0,
        ge=0,
    )

    ongoing_tasks: int = Field(
        default=0,
        ge=0,
    )

    completed_tasks: int = Field(
        default=0,
        ge=0,
    )


#---- Email----
class AddEmailRequest(BaseModel):
    new_email: EmailStr
 
    @field_validator("new_email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return value.strip().lower()

class UpdateEmailRequest(BaseModel):
    update_email: EmailStr

    @field_validator("update_email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return value.strip().lower()
 
 
class VerifyEmailOTPRequest(BaseModel):
    email: EmailStr
    otp_code: str
    
 
    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return value.strip().lower()
 
    @field_validator("otp_code")
    @classmethod
    def validate_otp(cls, value: str) -> str:
        value = value.strip()
 
        if len(value) != 6:
            raise ValueError("OTP must be 6 digits.")
 
        if not value.isdigit():
            raise ValueError("OTP must contain only digits.")
 
        return value
 
 
class OTPSentResponse(BaseModel):
    message: str
    email: str
    
 
 
class OTPVerifyResponse(BaseModel):
    message: str
    success: bool
 
#---Phone---

class AddPhoneRequest(BaseModel):
    new_phone_number: str
 
    @field_validator("new_phone_number")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        value = value.strip()
 
        if not PHONE_REGEX.match(value):
            raise ValueError("Invalid phone number format.")
 
        return value

class UpdatePhoneRequest(BaseModel):
    update_phone_number: str

    @field_validator("update_phone_number")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        value = value.strip()
 
        if not PHONE_REGEX.match(value):
            raise ValueError("Invalid phone number format.")
 
        return value
 
 
class VerifyPhoneOTPRequest(BaseModel):
    phone_number: str
    otp_code: str
 
    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        value = value.strip()
 
        if not PHONE_REGEX.match(value):
            raise ValueError("Invalid phone number format.")
 
        return value
 
    @field_validator("otp_code")
    @classmethod
    def validate_otp(cls, value: str) -> str:
        value = value.strip()
 
        if len(value) != 6:
            raise ValueError("OTP must be 6 digits.")
 
        if not value.isdigit():
            raise ValueError("OTP must contain only digits.")
 
        return value
 
 
class PhoneOTPSentResponse(BaseModel):
    message: str
    phone_number: str
 
 
class PhoneOTPVerifyResponse(BaseModel):
    message: str
    success: bool
 
 