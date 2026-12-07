from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------
# Live-class filters
# ---------------------------------------------------------

LiveClassFilter = Literal[
    "all",
    "live_now",
    "upcoming",
    "completed",
    "recordings",
]

TeacherRecordingFilter = Literal[
    "all",
    "recent",
    "most_viewed",
]


# ---------------------------------------------------------
# Student live-class list
# ---------------------------------------------------------

class StudentLiveClassItem(BaseModel):
    can_rejoin: bool = False
    id: str
    title: str
    description: str | None = None
    course_id: str | None = None
    course_name: str | None = None
    start_at: datetime
    end_at: datetime
    status: str
    teacher_name: str | None = None
    recording_available: bool = False
    recording_id: str | None = None
    reminder_set: bool = False
    remind_before_minutes: int | None = None

    model_config = ConfigDict(from_attributes=True)


class StudentLiveClassListResponse(BaseModel):
    filter: LiveClassFilter
    total: int
    items: list[StudentLiveClassItem]


# ---------------------------------------------------------
# Recording details and playback
# ---------------------------------------------------------

class StudentRecordingResponse(BaseModel):
    recording_id: str
    live_class_id: str
    live_class_title: str
    file_name: str
    duration_seconds: int | None = None
    available_at: datetime | None = None
    playback_url: str


# ---------------------------------------------------------
# Teacher recorded-class dashboard
# ---------------------------------------------------------

class TeacherRecordedClassItemResponse(BaseModel):
    id: str
    live_class_id: str
    title: str
    subject: str | None = None
    recorded_at: datetime | None = None
    duration_seconds: int | None = None
    students_reached: int = 0
    view_count: int = 0
    status: str
    thumbnail_url: str | None = None
    playback_available: bool = False

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------
# Teacher recorded-class summary
# ---------------------------------------------------------

class TeacherRecordedClassesSummaryResponse(BaseModel):
    total_recordings: int = 0
    total_watch_time_seconds: int = 0
    students_reached: int = 0
    total_views: int = 0


# ---------------------------------------------------------
# Teacher recorded-class list response
# ---------------------------------------------------------

class TeacherRecordedClassesResponse(BaseModel):
    summary: TeacherRecordedClassesSummaryResponse
    recordings: list[TeacherRecordedClassItemResponse]
    total: int = 0


# ---------------------------------------------------------
# Reminder request
# ---------------------------------------------------------

class StudentReminderRequest(BaseModel):
    remind_before_minutes: int = Field(
        default=10,
        ge=5,
        le=1440,
        description=(
            "Number of minutes before the live class "
            "when the reminder should be scheduled."
        ),
    )


# ---------------------------------------------------------
# Reminder response
# ---------------------------------------------------------

class StudentReminderResponse(BaseModel):
    reminder_id: str
    live_class_id: str
    remind_at: datetime
    message: str

    model_config = ConfigDict(from_attributes=True)
