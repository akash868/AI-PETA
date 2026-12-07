from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


# =====================================
# BROWSE COURSES RESPONSE
# =====================================

class CourseSchemaResponse(BaseModel):

    id: str
    title: str
    description: str

    thumbnail_url: Optional[str] = None

    difficulty_level: Optional[str] = None

    subject_name: Optional[str] = None

    duration: Optional[str] = None

    pricing_type: Optional[str] = None

    price: float = 0.0

    rating: float = 4.6

    review_count: int = 2341

    instructor_name: Optional[str] = None

    class Config:
        from_attributes = True

# =====================================
# WHAT YOU'LL LEARN RESPONSE
# =====================================

class LearningItemResponse(BaseModel):

    id: str
    item_type: str
    content: str
    display_order: int

# =====================================
# INSTRUCTOR RESPONSE
# =====================================

class InstructorResponse(BaseModel):
    
    id: str
    name: str
    profile_image: Optional[str] = None
    bio: Optional[str] = None
    rating: float = 4.8


# =====================================
# COURSE DETAILS RESPONSE
# =====================================

class CourseDetailsResponse(BaseModel):

    # COURSE BASIC DETAILS
    id: str
    title: str
    description: str
    thumbnail_url: Optional[str] = None
    difficulty_level: Optional[str] = None
    subject_name: Optional[str] = None
    duration: Optional[str] = None
    pricing_type: Optional[str] = None
    price: float = 0.0
    rating: float = 4.6
    review_count: int = 2341
    enrolled_count: int = 0
    learning_items: List[LearningItemResponse] = []
    prerequisites: List[str] = []
    instructor: Optional[InstructorResponse] = None

    class Config:
        from_attributes = True

# =====================================
# LESSON RESPONSE
# =====================================

class CurriculumLessonResponse(BaseModel):

    id: str
    title: str
    lesson_type: str
    duration: Optional[str] = None
    is_completed: bool


# =====================================
# MODULE RESPONSE
# =====================================

class CurriculumModuleResponse(BaseModel):

    id: str
    module_name: str
    total_lessons: int
    total_duration: Optional[str] = None
    completed_lessons: int
    progress_text: str
    lessons: List[CurriculumLessonResponse]


# =====================================
# COMPLETE CURRICULUM RESPONSE
# =====================================

class CourseCurriculumResponse(BaseModel):

    course_id: str
    total_modules: int
    total_lessons: int
    modules: List[CurriculumModuleResponse]


# =====================================
# ASSESSMENT ITEM RESPONSE
# =====================================

class CourseAssessmentResponse(BaseModel):

    id: str
    title: str
    due_date: Optional[datetime] = None
    total_marks: Optional[float] = None

    class Config:
        from_attributes = True


# =====================================
# COURSE ASSESSMENTS RESPONSE
# =====================================

class CourseAssessmentsResponse(BaseModel):

    course_id: str
    total_assessments: int
    assessments: List[CourseAssessmentResponse]


class CourseOverviewResponse(BaseModel):

    total_modules: int
    total_lessons: int
    total_assessments: int
    total_quizzes: int
    language: str
    difficulty_level: Optional[str] = None
    last_updated: Optional[datetime] = None

# =====================================
# QUIZ ITEM RESPONSE
# =====================================

class CourseQuizResponse(BaseModel):

    id: str
    title: str
    due_date: Optional[datetime] = None
    total_marks: Optional[float] = None

    class Config:
        from_attributes = True


# =====================================
# COURSE QUIZZES RESPONSE
# =====================================

class CourseQuizzesResponse(BaseModel):

    course_id: str

    total_quizzes: int

    quizzes: List[CourseQuizResponse]