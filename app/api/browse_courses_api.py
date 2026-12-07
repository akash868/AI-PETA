from fastapi import APIRouter, Depends

from sqlalchemy.orm import Session

from typing import List, Optional

from app.core.database import get_db

from app.schemas.browse_courses_schema import (
    CourseOverviewResponse,
    CourseSchemaResponse,
    CourseDetailsResponse,
    CourseCurriculumResponse,
    CourseAssessmentsResponse,
    CourseQuizzesResponse
)

from app.services import browse_courses_service

from app.core.dependencies import (
    get_current_active_student
)


router = APIRouter(

    prefix="/browse-courses",
    tags=["Browse Courses"]
)


# =====================================
# 1. GET ALL PUBLISHED COURSES
# =====================================

@router.get("/",response_model=List[CourseSchemaResponse])

def get_all_courses(db: Session = Depends(get_db),current_user=Depends(get_current_active_student)):

    return browse_courses_service.get_all_courses(db=db,current_user=current_user)


@router.get("/filter",response_model=List[CourseSchemaResponse])

def filter_courses(

    category_id: Optional[str] = None,
    level: Optional[str] = None,
    duration: Optional[str] = None,
    sort_by: Optional[str] = "recommended",
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_student)):

    return browse_courses_service.filter_courses(

        db=db,
        current_user=current_user,
        category_id=category_id,
        level=level,
        duration=duration,
        sort_by=sort_by
    )


# =====================================
# 3. GET COURSE BY UUID
# =====================================

@router.get(
    "/search",
    response_model=List[CourseSchemaResponse]
)
def search_courses(
    search: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_student)
):

    return browse_courses_service.search_courses(
        db=db,
        search=search,
        current_user=current_user
    )

# =====================================
# 3. GET COURSE DETAILS
# =====================================

@router.get("/{course_id}/Overview",response_model=CourseDetailsResponse, summary="Get Overview")

def get_course_details(
    course_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_student)):

    return (

        browse_courses_service.get_course_details(
            db=db,
            course_id=course_id,
            current_user=current_user
        )
    )

@router.get("/{course_id}/curriculum",response_model=CourseCurriculumResponse)

def get_course_curriculum(course_id: str,db: Session = Depends(get_db),current_user = Depends(get_current_active_student)):

    return browse_courses_service.get_course_curriculum(
        db=db,
        course_id=course_id,
        current_user=current_user
    )

# =====================================
# 4. GET COURSE ASSESSMENTS
# =====================================

@router.get("/details/{course_id}/assessments",response_model=CourseAssessmentsResponse)
def get_course_assessments(
    course_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_student)):

    return browse_courses_service.get_course_assessments(
        db=db,
        course_id=course_id,
        current_user=current_user
    )

@router.get("/{course_id}/Details",response_model=CourseOverviewResponse, summary="Get Course Details")
def get_course_overview(
    course_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(
        get_current_active_student
    )
):

    return browse_courses_service.get_course_overview_details(
        db=db,
        course_id=course_id,
        current_user=current_user
    )

# =====================================
# GET COURSE QUIZZES
# =====================================

@router.get(
    "/details/{course_id}/quizzes",
    response_model=CourseQuizzesResponse
)
def get_course_quizzes(

    course_id: str,

    db: Session = Depends(get_db),

    current_user=Depends(
        get_current_active_student
    )

):

    return browse_courses_service.get_course_quizzes(

        db=db,

        course_id=course_id,

        current_user=current_user

    )