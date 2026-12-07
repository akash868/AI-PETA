
from pydantic import BaseModel, ConfigDict


# class StudentAnalyticsItem(BaseModel):
#     student_id: str
#     student_name: str
#     profile_image_url: str | None = None
#     score: float
#     progress: int
#     completed_assessments: int
#     total_assessments: int
#     status: str

#     model_config = ConfigDict(from_attributes=True)


class StudentAnalyticsResponse(BaseModel):
    total_students: int
    total_classes: int
    average_score: float
    currently_active: int
    # students: list[StudentAnalyticsItem]

    model_config = ConfigDict(from_attributes=True)
