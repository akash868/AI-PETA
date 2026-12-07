from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

# Change this import only if your auth dependency is elsewhere.
from app.core.dependencies import get_current_active_student, get_current_user

from app.core.database import get_db
from app.models.user_model import User
from app.schemas.student_course_access_schema import (
    AssignedCourseResponse,
    CompleteLessonResponse,
    CourseCountResponse,
    CourseDetailsResponse,
    LessonContentResponse,
    UpdateLessonProgressRequest,
)
from app.services.certificate_service import (
    generate_course_certificate,
)
from app.services.student_course_access_service import (
    complete_lesson_service,
    get_completed_courses_service,
    get_course_details_service,
    get_lesson_content_service,
    get_my_course_count_service,
    get_my_courses_purchased_service,
    get_my_courses_service,
    update_lesson_progress_service,
)


router = APIRouter(
    prefix="/student/courses",
    tags=["Student Course Access"],
)


@router.get("/purchased-courses")
def get_my_courses(
    search: str | None = Query(
        default=None,
        description="Search courses by title",
    ),
    filter_status: str = Query(
        default="all",
        alias="filter",
        description=(
            "all, in_progress or completed"
        ),
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    return get_my_courses_purchased_service(
        db=db,
        current_user=current_user,
        search=search,
        filter_status=filter_status,
    )

@router.get("/purchased-courses/completed")
def get_completed_courses(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    return get_completed_courses_service(
        db=db,
        current_user=current_user,
    )

@router.get("/purchased-courses/{course_id}/certificate")
def download_course_certificate(
    course_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    pdf_buffer, filename = generate_course_certificate(
        db=db,
        current_user=current_user,
        course_id=course_id,
    )

    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{filename}"'
            )
        },
    )


@router.get("/purchased-courses/{course_id}",response_model=CourseDetailsResponse)
def get_course_details(
    course_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    return get_course_details_service(
        db=db,
        current_user=current_user,
        course_id=course_id,
    )

@router.get(
    "",
    response_model=list[AssignedCourseResponse],
)
def get_my_courses(
    db: Session = Depends(get_db),
    current_student: User = Depends(get_current_active_student),
):
    return get_my_courses_service(
        db,
        current_student,
    )


@router.get(
    "/count",
    response_model=CourseCountResponse,
)
def get_my_course_count(
    db: Session = Depends(get_db),
    current_student: User = Depends(get_current_active_student),
):
    return get_my_course_count_service(
        db,
        current_student,
    )


@router.get(
    "/{course_id}",
    response_model=CourseDetailsResponse,
)
def get_course_details(
    course_id: str,
    db: Session = Depends(get_db),
    current_student: User = Depends(get_current_active_student),
):
    return get_course_details_service(
        db,
        current_student,
        course_id,
    )


@router.get(
    "/lessons/{lesson_id}",
    response_model=LessonContentResponse,
)
def get_lesson_content(
    lesson_id: str,
    db: Session = Depends(get_db),
    current_student: User = Depends(get_current_active_student),
):
    return get_lesson_content_service(
        db,
        current_student,
        lesson_id,
    )


@router.patch("/lessons/{lesson_id}/progress")
def update_lesson_progress(
    lesson_id: str,
    payload: UpdateLessonProgressRequest,
    db: Session = Depends(get_db),
    current_student: User = Depends(get_current_active_student),
):
    return update_lesson_progress_service(
        db,
        current_student,
        lesson_id,
        payload,
    )


@router.post(
    "/lessons/{lesson_id}/complete",
    response_model=CompleteLessonResponse,
)
def complete_lesson(
    lesson_id: str,
    db: Session = Depends(get_db),
    current_student: User = Depends(get_current_active_student),
):
    return complete_lesson_service(
        db,
        current_student,
        lesson_id,
    )
