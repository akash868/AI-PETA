from pydantic import BaseModel, ConfigDict, Field


class ClassScheduleResponse(BaseModel):
    day_label: str
    start_time: str
    end_time: str
    timezone: str

class ClassStudentResponse(BaseModel):
    student_id: str
    student_name: str
    profile_image_url: str | None = None

class TeacherClassItemResponse(BaseModel):
    class_id: str
    class_name: str
    description: str | None = None

    course_id: str | None = None
    course_title: str | None = None
    subject_names: list[str] = Field(default_factory=list)

    teacher_name: str

    student_count: int
    students: list[ClassStudentResponse] = Field(default_factory=list)

    schedules: list[ClassScheduleResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)
