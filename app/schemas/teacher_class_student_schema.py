from pydantic import BaseModel, ConfigDict, EmailStr,Field
from typing import List, Optional


class AvailableStudentResponse(BaseModel):
    student_profile_id: str
    full_name: str
    email: EmailStr | None
    phone_number: str | None
    profile_image_url: str | None

    model_config = ConfigDict(from_attributes=True)


class AvailableStudentsResponse(BaseModel):
    group_id: str
    group_name: str
    total_available: int
    students: list[AvailableStudentResponse]

# for add the students

class AddStudentsRequest(BaseModel):
    student_profile_ids: list[str]

class AddStudentsResponse(BaseModel):
    group_id: str
    message: str
    total_added: int
    student_profile_ids: list[str]

#for get all the students

 
class TeacherGroupScheduleResponse(BaseModel):
    day_of_week: str
    start_time: str
    end_time: str
    timezone: str
 
 
class TeacherGroupStudentResponse(BaseModel):
    student_id: str
    student_name: str
    email: Optional[str] = None
    phone_number: Optional[str] = None
 
    contact_value: Optional[str] = None
    contact_type: Optional[str] = None
 
    profile_image_url: Optional[str] = None
 
    tests_completed: int
    tests_total: int
 
    lessons_completed: int
    lessons_total: int
 
    assignments_completed: int
    assignments_total: int
 
    status: str
 
 
class TeacherGroupStudentsResponse(BaseModel):
    group_id: str
    group_name: str
    course_name: Optional[str] = None
 
    schedules: List[TeacherGroupScheduleResponse] = Field(default_factory=list)
 
    enrolled_count: int
    students: List[TeacherGroupStudentResponse]
