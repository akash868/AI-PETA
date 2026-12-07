from datetime import datetime

from pydantic import BaseModel


class HubPermissions(BaseModel):
    can_create_live_class: bool = False


class HubInstructor(BaseModel):
    id: str | None = None
    name: str | None = None
    department: str | None = None


class HubLiveNow(BaseModel):
    can_rejoin: bool = False
    id: str
    status: str
    class_title: str | None = None
    course_id: str
    course_title: str
    subject: str | None = None
    lecture_number: int
    title: str
    description: str | None = None
    instructor: HubInstructor
    start_at: datetime
    end_at: datetime
    minutes_elapsed: int
    minutes_remaining: int
    participant_count: int = 0
    join_endpoint: str  # POST this to start/join the class


class HubScheduleItem(BaseModel):
    id: str
    course_title: str
    class_title: str | None = None
    teacher_name: str | None = None
    start_at: datetime
    end_at: datetime
    status: str  # LIVE | SCHEDULED


class HubDailyQuote(BaseModel):
    text: str
    author: str


class HubUpcomingItem(BaseModel):
    id: str
    course_title: str
    class_title: str | None = None
    description: str | None = None
    teacher_name: str | None = None
    start_at: datetime
    end_at: datetime


class HubCompletedItem(BaseModel):
    id: str
    course_title: str
    description: str | None = None
    class_title: str | None = None
    teacher_name: str | None = None
    completed_at: datetime
    duration_seconds: int
    view_count: int = 0
    recording_id: str | None = None
    recording_available: bool = False


class HubUpcomingSection(BaseModel):
    items: list[HubUpcomingItem]
    total: int


class HubCompletedSection(BaseModel):
    items: list[HubCompletedItem]
    total: int


class LiveClassroomHubResponse(BaseModel):
    server_time: datetime
    permissions: HubPermissions
    live_now: HubLiveNow | None = None
    today_schedule: list[HubScheduleItem]
    daily_quote: HubDailyQuote
    upcoming: HubUpcomingSection
    completed: HubCompletedSection
