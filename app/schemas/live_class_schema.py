
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.live_class_model import LiveClassStatus, LiveClassType


class LiveClassCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    teacher_profile_id: str | None = None
    course_id: str
    subject_id: str
    start_at: datetime
    end_at: datetime
    class_type: LiveClassType = LiveClassType.LIVE
    record_automatically: bool = False
    interactive_chat_enabled: bool = True
    mute_participants_on_entry: bool = False

    @model_validator(mode="after")
    def validate_schedule(self):
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be later than start_at")
        return self


class LiveClassUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    course_id: str | None = None
    subject_id: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    record_automatically: bool | None = None
    interactive_chat_enabled: bool | None = None
    mute_participants_on_entry: bool | None = None

    @model_validator(mode="after")
    def validate_schedule(self):
        if self.start_at is not None and self.end_at is not None:
            if self.end_at <= self.start_at:
                raise ValueError("end_at must be later than start_at")
        return self


class LiveClassResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_by: str
    teacher_profile_id: str
    course_id: str
    subject_id: str
    title: str
    description: str | None
    start_at: datetime
    end_at: datetime
    class_type: LiveClassType
    status: LiveClassStatus
    record_automatically: bool
    interactive_chat_enabled: bool
    mute_participants_on_entry: bool
    scheduled_at: datetime | None
    started_at: datetime | None
    ended_at: datetime | None
    cancelled_at: datetime | None

    notification_message: str | None = None


class LiveClassListResponse(BaseModel):
    total: int
    items: list[LiveClassResponse]


class LiveClassMessageResponse(BaseModel):
    message: str
    live_class: LiveClassResponse

class LiveClassJoinResponse(BaseModel):
    live_class_id: str
    provider: str
    server_url: str
    room_name: str
    token: str
    token_expires_in_seconds: int

class LiveKitTokenRequest(BaseModel):
    live_class_id: str
    participant_name: str = Field(..., min_length=1, max_length=100)


class LiveKitTokenResponse(BaseModel):
    server_url: str
    room_name: str
    participant_token: str


class LiveClassRecordingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    live_class_id: str
    status: str
    trigger_type: str
    started_at: datetime | None
    ended_at: datetime | None
    duration_seconds: int | None
    available_at: datetime | None
    error_message: str | None


class LiveClassRecordingStatusResponse(BaseModel):
    recording: LiveClassRecordingResponse | None
    state: str

class AttendanceSummaryResponse(BaseModel):
    class_size: int
    attended: int
    absent: int
    attendance_rate: float


class LiveClassAttendanceHeaderResponse(BaseModel):
    class_id: str
    title: str
    subject_name: str
    teacher_name: str
    start_at: datetime | None
    class_size: int
    recording_duration_seconds: int
    view_count: int


class StudentAttendanceResponse(BaseModel):
    student_profile_id: str
    student_name: str
    registration_number: str | None
    attendance_status: str
    joined_at: datetime | None
    left_at: datetime | None
    time_attended_seconds: int


class TeacherLiveClassAttendanceResponse(BaseModel):
    class_info: LiveClassAttendanceHeaderResponse
    attendance_summary: AttendanceSummaryResponse
    total_students: int
    students: list[StudentAttendanceResponse]

    model_config = ConfigDict(from_attributes=True)
