from pydantic import BaseModel,ConfigDict


class DropdownResponse(BaseModel):
    id: str
    name: str


class CountryDropdownResponse(BaseModel):
    id: str
    name: str
    iso_code: str
    phone_code: str
    
class StudentDetailsListResponse(BaseModel):
    id: str
    full_name: str
    email: str
    phone_number: str
    student_profile_id: str
    
class CourseCategoryDropdownResponse(BaseModel):
    id: str
    name: str

class TopicDropdownResponse(BaseModel):
    id: str
    name: str

class GroupListResponse(BaseModel):
    id: str
    name: str
    student_count: int

    model_config = ConfigDict(from_attributes=True)