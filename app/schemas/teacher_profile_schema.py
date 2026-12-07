import re
 
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    field_validator,
)
from typing import Optional
from app.core.enums import YearsOfExperience
from app.schemas.user_schema import UUID_REGEX, normalize_address, normalize_pincode, normalize_place_name
from app.models.lesson_model import LessonType
PHONE_REGEX = re.compile(
    r"^\+?[0-9]{10,15}$"
)
 
class TeacherProfileCreateRequest(BaseModel):
    user_id: str
    school_name: str
    subject_ids: list[str]
 
    @field_validator("user_id")
    @classmethod
    def validate_user_id(cls, value: str) -> str:
        value = value.strip()
 
        if not UUID_REGEX.match(value.lower()):
            raise ValueError("Invalid user ID format.")
 
        return value
 
    @field_validator("school_name")
    @classmethod
    def validate_school_name(cls, value: str) -> str:
        value = value.strip()
 
        if len(value) < 3:
            raise ValueError("School name must be at least 3 characters.")
 
        if len(value) > 255:
            raise ValueError("School name must not exceed 255 characters.")
 
        return value
 
    @field_validator("subject_ids")
    @classmethod
    def validate_subject_ids(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("At least one subject must be selected.")
 
        return value
 
 
class TeacherVerificationResponse(BaseModel):
    message: str
    user_id: str
    teacher_registration_number: str
 
 
class TeacherProfileUpdate(BaseModel):
    full_name: str | None = None
    qualification: str | None = None
    bio: str | None = None
    years_of_experience: YearsOfExperience | None = None
    subject_ids: list[str] | None = None
    pincode: str | None = None
    country_id: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    #phone_number: str | None = None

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
 
    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
 
        value = value.strip()
 
        if len(value) < 3:
            raise ValueError("Full name must contain at least 3 characters.")
 
        return value
    @field_validator("qualification")
    @classmethod
    def validate_qualification(cls, value: str | None) -> str | None:
        if value is None:
            return value
 
        value = value.strip()
 
        if len(value) < 2:
            raise ValueError("Qualification is required.")
 
        return value
   
    #@field_validator("phone_number")
    #@classmethod
    #def validate_phone_number(cls, value):
 
        #if value is None:
            #return value
 
        #if not PHONE_REGEX.match(value):
            #raise ValueError("Invalid phone number format.")
 
        #return value
 
    @field_validator("bio")
    @classmethod
    def validate_bio(cls, value: str | None) -> str | None:
        if value is None:
            return value
 
        value = value.strip()
 
        # 5-50 matches the Yup rule the Update Profile form enforces
        # (profileForm.ts "expertises"). The old 4/12 window rejected anything
        # longer than "Data Science" with a 422 *after* the client had accepted
        # it, so a teacher could not save a normal area of expertise.
        if len(value) < 5:
            raise ValueError("Bio must contain at least 5 characters.")
 
        if len(value) > 50:
            raise ValueError("Bio must not exceed 50 characters.")
 
        return value
 
    @field_validator("subject_ids")
    @classmethod
    def validate_update_subject_ids(
        cls,
        value: list[str] | None,
    ) -> list[str] | None:
        if value is None:
            return value
 
        if len(value) == 0:
            raise ValueError("At least one subject must be selected.")
 
        return value
 
 
class TeacherPasswordUpdate(BaseModel):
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
 
    @field_validator("confirm_password")
    @classmethod
    def validate_confirm_password(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Confirm password is required.")
 
        return value
 
 
class TeacherProfileResponse(BaseModel):
    id: str
    full_name: str
    email: EmailStr | None = None
    phone_number: str | None = None
    reference_email: EmailStr | None = None
    reference_phone_number: str | None = None
    qualification: str | None = None
    bio: str | None = None
    years_of_experience: YearsOfExperience | None = None
    subjects: list[str]
    profile_image: str | None = None
    pincode: str | None = None
    country_id: str | None = None
    country_name: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    teacher_id: str | None = None
 
    model_config = ConfigDict(from_attributes=True)
 
 
class TeacherDashboardResponse(BaseModel):
    full_name: str
    email: EmailStr | None = None
    phone_number: str | None = None
    profile_image: str | None = None
    role: str | None = None
    subjects: list[str]
    years_of_experience: YearsOfExperience | None = None
    qualification: str | None = None
    subjects_handling: int
    assessments_assigned: int
    students_above_80: int
 
    model_config = ConfigDict(from_attributes=True)
 
class AddEmailRequest(BaseModel):
    new_email: EmailStr
 
    @field_validator("new_email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return value.strip().lower()
   
class UpdateEmailRequest(BaseModel):
    update_email: EmailStr
    # set_as_primary: bool = True
 
    @field_validator("update_email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return value.strip().lower()
 
 
class VerifyEmailOTPRequest(BaseModel):
    email: EmailStr
    otp_code: str
 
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
    # set_as_primary: bool = True
 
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
 
class TeacherModuleRequest(BaseModel):
    course_id:str
    module_name:str
    description: str | None = None
 
 
    # @field_validator("display_order")
    # @classmethod
    # def validate_display_order(cls, value: int):
    #     if value <= 0:
    #         raise ValueError("Display order must be greater than 0.")
    #     return value
       
    @field_validator("module_name")
    @classmethod
    def validate_module_name(cls, value: str):
        value = value.strip()
        if not value:
            raise ValueError("Module name is required.")
        if len(value)<3:
            raise ValueError("Module name must be at least 3 characters.")
        if len(value)>255:
            raise ValueError("Module name must not exceed 255 characters.")
        return value
   
    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None):
        if value is None:
            return value
        value = value.strip()
        if value == "":
            return None  
        if len(value) > 500:
            raise ValueError("Module description must not exceed 500 characters.")
        return value
       
 
class TeacherModuleResponse(BaseModel):
    id:str
    course_id:str
    module_name:str
    description: str | None = None
    display_order:int
 
    model_config = ConfigDict(from_attributes=True)
 
class TeacherModuleUpdate(BaseModel):
    module_name: str | None = None
    description: str | None = None
    @field_validator("module_name")
    @classmethod
    def validate_module_name(cls, value: str | None):
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("Module name is required.")
        if len(value)<3:
            raise ValueError("Module name must be at least 3 characters.")
        if len(value) > 255:
            raise ValueError("Module name must not exceed 255 characters.")
        return value
   
    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None):
        if value is None:
            return value
        value = value.strip()
        if value == "":
            return None  
        if len(value) > 500:
            raise ValueError("Module description must not exceed 500 characters.")
        return value
   
class TeacherLessonRequest(BaseModel):
    lesson_title: str
    lesson_description: str | None = None
    lesson_type: LessonType
    # duration_minutes: int
    is_preview: bool = False
 
    @field_validator("lesson_title")
    @classmethod
    def validate_lesson_title(cls, value: str):
        value = value.strip()
        if not value:
            raise ValueError("Lesson title is required.")
        if len(value)<3:
            raise ValueError("Lesson title must be at least 3 characters.")
        if len(value) > 255:
            raise ValueError("Lesson title must not exceed 255 characters.")
        return value
   
    @field_validator("lesson_description")
    @classmethod
    def validate_description(cls, value: str | None):
        if value is None:
            return value
        value = value.strip()
        if value == "":
            return None  
        if len(value) > 500:
            raise ValueError("Lesson description must not exceed 500 characters.")
        return value
   
    # @field_validator("duration_minutes")
    # @classmethod
    # def validate_duration(cls, value: int):
    #     if value <= 0:
    #         raise ValueError("Duration must be greater than 0.")
    #     if value > 1440:
    #         raise ValueError("Duration cannot exceed 1440 minutes.")
    #     return value
 
class TeacherLessonResponse(BaseModel):
    id: str
    module_id: str
    lesson_title: str
    lesson_description: str | None
    lesson_type: LessonType
    # duration_minutes: int
    display_order: int
    is_preview: bool
 
    model_config = ConfigDict(from_attributes=True)
 
class TeacherLessonUpdate(BaseModel):
    lesson_ids: list[str]
 
 
 
class TeacherCurriculumLessonResponse(BaseModel):
    id: str
    lesson_title: str
    lesson_description: str | None = None
    lesson_type: LessonType
    # duration_minutes: int
    is_preview: bool
 
    model_config = ConfigDict(from_attributes=True)
 
 
class TeacherCurriculumModuleResponse(BaseModel):
    id: str
    module_name: str
    description: str | None = None
    display_order: int
    lessons: list[TeacherCurriculumLessonResponse]
 
    model_config = ConfigDict(from_attributes=True)
 
 
class TeacherCurriculumResponse(BaseModel):
    course_id: str
    course_title: str
    course_description:str | None = None
    modules: list[TeacherCurriculumModuleResponse]
 
    model_config = ConfigDict(from_attributes=True)

class TeacherLessonEditRequest(BaseModel):
    lesson_title: Optional[str] = None
    lesson_type: Optional[str] = None
    display_order: Optional[int] = None
 
 