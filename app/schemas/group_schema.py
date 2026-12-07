from datetime import datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class GroupSubjectResponse(BaseModel):
    id: str
    name: str


class GroupScheduleInput(BaseModel):
    # Monday = 0 ... Sunday = 6, matching GroupSchedule model constraint.
    day_of_week: int = Field(..., ge=0, le=6)
    start_time: time
    end_time: time
    timezone: str = "Asia/Kolkata"
    is_active: bool = True

    model_config = ConfigDict(extra="forbid")

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Timezone is required.")
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Provide a valid IANA timezone, such as Asia/Kolkata.") from exc
        return value

    @model_validator(mode="after")
    def validate_time_range(self):
        if self.end_time <= self.start_time:
            raise ValueError("Schedule end_time must be later than start_time.")
        return self


class GroupScheduleResponse(BaseModel):
    id: str
    day_of_week: int
    start_time: time
    end_time: time
    timezone: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class GroupCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    course_id: str = Field(..., min_length=1)
    description: str | None = None
    is_active: bool = True
    schedules: list[GroupScheduleInput] = Field(default_factory=list)

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )


class GroupUpdateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    course_id: str | None = None
    description: str | None = None
    is_active: bool | None = None
    # Omit schedules to leave unchanged; pass [] to clear the timetable.
    schedules: list[GroupScheduleInput] | None = None

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Class name cannot be empty.")
        return value


class GroupResponse(BaseModel):
    id: str
    name: str
    description: str | None
    course_id: str | None
    course_title: str | None
    subjects: list[GroupSubjectResponse] = Field(default_factory=list)
    schedules: list[GroupScheduleResponse] = Field(default_factory=list)
    total_students: int
    is_active: bool
    created_by: str
    created_at: datetime
    updated_at: datetime


class GroupAddStudentsRequest(BaseModel):
    student_profile_ids: list[str] = Field(..., min_length=1)

    model_config = ConfigDict(extra="forbid")


class GroupAddStudentsResponse(BaseModel):
    message: str
    group_id: str
    added_student_profile_ids: list[str]
    reactivated_student_profile_ids: list[str]
    already_enrolled_student_profile_ids: list[str]
    added_count: int
    reactivated_count: int
    already_enrolled_count: int


class GroupStudentResponse(BaseModel):
    membership_id: str
    student_profile_id: str
    student_name: str
    email: str
    registration_number: str | None = None
    grade: str | None = None
    joined_at: datetime
    is_active: bool


class GroupRemoveStudentResponse(BaseModel):
    message: str
    group_id: str
    student_profile_id: str
