from sqlalchemy.orm import Session
import math
import csv
from io import StringIO
from datetime import datetime, timezone

from fastapi import status as http_status  # the CSV export's `status` param shadows fastapi.status
from fastapi.responses import StreamingResponse

from fastapi import (
    HTTPException,
    status,
)

from app.models.user_model import User
from app.services.content_url_service import resolve_secure_content_url
from app.repository.teacher_course_analytics_repository import (
    get_course_analytics_summary,
    get_course_students_export,
    get_progress_distribution,
    get_teacher_course_cards,
    get_teacher_dashboard_summary,
    get_course_students,
    get_course_students_count,
)
from app.repository.teacher_profile_repository import (
    get_teacher_profile_by_user_id,
)
from app.schemas.teacher_course_analytics_schema import (
    CourseAnalyticsResponse,
    ProgressDistributionResponse,
    TeacherCourseCardResponse,
    TeacherDashboardSummaryResponse,
    TeacherMyCoursesResponse,
    StudentLearningStatus,
    StudentProgressResponse,
    CourseStudentsResponse,
)
from app.models.student_course_assessment_model import (
    EnrollmentStatus,
)

def _format_time_ago(
    dt: datetime | None,
) -> str:
    if dt is None:
        return ""

    now = datetime.now(timezone.utc)

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)

    diff = now - dt

    if diff.days > 0:
        return f"{diff.days}d ago"

    hours = diff.seconds // 3600
    if hours > 0:
        return f"{hours}h ago"

    minutes = diff.seconds // 60
    if minutes > 0:
        return f"{minutes}m ago"

    return "Just now"

def _format_duration_hours(
    total_seconds: int | None,
) -> str:
    if not total_seconds:
        return "0h"

    hours = total_seconds // 3600
    return f"{hours}h"

def _get_student_learning_status(
    enrollment_status: EnrollmentStatus,
    progress_percentage: int | None,
) -> StudentLearningStatus:

    if enrollment_status == EnrollmentStatus.COMPLETED:
        return StudentLearningStatus.COMPLETED

    if enrollment_status == EnrollmentStatus.DROPPED:
        return StudentLearningStatus.DROPPED

    if enrollment_status == EnrollmentStatus.ACTIVE:
        if (progress_percentage or 0) == 0:
            return StudentLearningStatus.NOT_STARTED
        return StudentLearningStatus.IN_PROGRESS

    raise ValueError(
        f"Unsupported enrollment status: {enrollment_status}"
    )


def get_teacher_my_courses_service(
    db: Session,
    current_user: User,
) -> TeacherMyCoursesResponse:

    teacher_profile = get_teacher_profile_by_user_id(
        db,
        current_user.id,
    )

    if teacher_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found.",
        )

    summary = get_teacher_dashboard_summary(
        db,
        teacher_profile.id,
    )

    courses = get_teacher_course_cards(
        db,
        teacher_profile.id,
    )

    summary_completion_rate = (
    round(
        (
            (summary.completed_students or 0)
            * 100
        )
        / summary.total_students
    )
    if summary.total_students
    else 0
    )

    course_cards = []

    for course in courses:
        completion_rate = (
            round(
                (
                    (course.completed_students or 0)
                    * 100
                )
                / course.total_students
            )
            if course.total_students
            else 0
        )

        course_cards.append(
            TeacherCourseCardResponse(
                course_id=course.course_id,
                title=course.title,
                thumbnail_url=resolve_secure_content_url(course.thumbnail_url),
                difficulty_level=course.difficulty_level.value,
                total_students=course.total_students or 0,
                completed_students=course.completed_students or 0,
                in_progress_students=course.in_progress_students or 0,
                not_started_students=course.not_started_students or 0,
                dropped_students=course.dropped_students or 0,
                average_progress=round(
                    course.average_progress or 0,
                ),
                completion_rate=completion_rate,
            )
        )

    return TeacherMyCoursesResponse(
        summary=TeacherDashboardSummaryResponse(
            total_courses=summary.total_courses or 0,
            total_students=summary.total_students or 0,
            completed_students=summary.completed_students or 0,
            average_progress=round(
                summary.average_progress or 0,
            ),
            completion_rate=summary_completion_rate, 
        ),
        courses=course_cards,
    )


def get_course_analytics_service(
    db: Session,
    current_user: User,
    course_id: str,
) -> CourseAnalyticsResponse:

    teacher_profile = get_teacher_profile_by_user_id(
        db,
        current_user.id,
    )

    if teacher_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found.",
        )

    summary = get_course_analytics_summary(
        db,
        teacher_profile.id,
        course_id,
    )

    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        )

    distribution = get_progress_distribution(
        db,
        course_id,
    )

    completion_rate = (
        round(
            (
                (summary.completed_students or 0)
                * 100
            )
            / summary.total_students
        )
        if summary.total_students
        else 0
    )

    return CourseAnalyticsResponse(
        course_id=summary.course_id,
        title=summary.title,
        description=summary.description,
        thumbnail_url=resolve_secure_content_url(summary.thumbnail_url),
        difficulty_level=summary.difficulty_level.value,
        last_updated=summary.updated_at,
        total_students=summary.total_students or 0,
        completed_students=summary.completed_students or 0,
        in_progress_students=summary.in_progress_students or 0,
        not_started_students=summary.not_started_students or 0,
        dropped_students=summary.dropped_students or 0,
        average_progress=round(
            summary.average_progress or 0,
        ),
        completion_rate=completion_rate,
        progress_distribution=ProgressDistributionResponse(
            progress_0_24=distribution.progress_0_24 or 0,
            progress_25_49=distribution.progress_25_49 or 0,
            progress_50_74=distribution.progress_50_74 or 0,
            progress_75_99=distribution.progress_75_99 or 0,
            progress_100=distribution.progress_100 or 0,
        ),
    )

def get_course_students_service(
    db: Session,
    current_user: User,
    course_id: str,
    search: str | None,
    status: StudentLearningStatus | None,
    page: int,
    page_size: int,
) -> CourseStudentsResponse:

    teacher_profile = get_teacher_profile_by_user_id(
    db,
    current_user.id,
    )

    if teacher_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found.",
        )

    total_records = get_course_students_count(
    db,
    teacher_profile.id,
    course_id,
    search,
    status,
    )

    students = get_course_students(
    db,
    teacher_profile.id,
    course_id,
    search,
    status,
    page,
    page_size,
    )

    student_list = []

    for student in students:

        student_list.append(
            StudentProgressResponse(
                student_id=student.student_id,
                registration_number=student.registration_number,
                student_name=student.student_name,
                email=student.email,
                status=_get_student_learning_status(
                    student.enrollment_status,
                    student.progress_percentage,
                ),
                progress_percentage=student.progress_percentage or 0,
                completed_lessons=student.completed_lessons or 0,
                total_lessons=student.total_lessons or 0,
                grade=student.grade,
                total_time_spent_seconds=_format_duration_hours(
                    student.total_time_spent_seconds,
                ),
                enrolled_at=student.enrolled_at.strftime("%b %d, %Y")
                            if student.enrolled_at
                            else "",
                last_accessed_at=_format_time_ago(
                                student.last_accessed_at,
                            ),
            )
        )

    return CourseStudentsResponse(
        total_records=total_records,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total_records / page_size)
        if page_size
        else 0,
        students=student_list,
    )


def export_course_students_csv_service(
    db: Session,
    current_user: User,
    course_id: str,
    search: str | None = None,
    status: StudentLearningStatus | None = None,
):

    teacher_profile = get_teacher_profile_by_user_id(
    db,
    current_user.id,
    )

    if teacher_profile is None:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found.",
        )

    course = get_course_analytics_summary(
    db,
    teacher_profile.id,
    course_id,
    )

    if course is None:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        )

    students = get_course_students_export(
    db,
    teacher_profile.id,
    course_id,
    search,
    status,
    )    

    buffer = StringIO()

    writer = csv.writer(buffer)

    writer.writerow(
    [
        "Registration Number",
        "Student Name",
        "Email",
        "Grade",
        "Status",
        "Progress (%)",
        "Lessons",
        "Time Spent (Hours)",
        "Enrolled",
        "Last Active",
    ]
)            


    for student in students:
      student_status = _get_student_learning_status(
                      student.enrollment_status,
                      student.progress_percentage,
                  )
      writer.writerow(
        [
            student.registration_number,
            student.student_name,
            student.email,
            student.grade,
            student_status.value.replace("_", " ").title(),
            student.progress_percentage or 0,
            f'="{student.completed_lessons or 0}/{student.total_lessons or 0}"',
            _format_duration_hours(
                student.total_time_spent_seconds,
            ),
            student.enrolled_at.strftime("%b %d, %Y")
            if student.enrolled_at
            else "",
            _format_time_ago(
                student.last_accessed_at,
            ),
        ]
    )


    buffer.seek(0)

    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition":
            (
                f'attachment; '
                f'filename="{course.title}_students.csv"'
            )
        },
    )
