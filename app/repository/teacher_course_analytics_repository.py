from sqlalchemy import (
    and_,
    case,
    func,
    or_,
)
from sqlalchemy.orm import Session

from app.models.course_model import Course
from app.models.course_progress_model import CourseProgress
from app.models.coursemodule_model import CourseModule
from app.models.lesson_model import Lesson
from app.models.lesson_progress_model import LessonProgress
from app.models.student_course_assessment_model import (
    EnrollmentStatus,
    StudentCourseAssessment,
)
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User
from app.schemas.teacher_course_analytics_schema import (
    StudentLearningStatus,
)


def get_teacher_course_cards(
    db: Session,
    teacher_profile_id: str,
):
    return (
        db.query(
            Course.id.label("course_id"),
            Course.title,
            Course.thumbnail_url,
            Course.difficulty_level,

            func.count(
                StudentCourseAssessment.id,
            ).label("total_students"),

            func.coalesce(
                func.sum(
                    case(
                        (
                            StudentCourseAssessment.enrollment_status
                            == EnrollmentStatus.COMPLETED,
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("completed_students"),

            func.coalesce(
                func.sum(
                    case(
                        (
                            (
                                StudentCourseAssessment.enrollment_status
                                == EnrollmentStatus.ACTIVE
                            )
                            & (
                                CourseProgress.progress_percentage > 0
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("in_progress_students"),

            func.coalesce(
                func.sum(
                    case(
                        (
                            (
                                StudentCourseAssessment.enrollment_status
                                == EnrollmentStatus.ACTIVE
                            )
                            & (
                                CourseProgress.progress_percentage == 0
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("not_started_students"),

            func.coalesce(
                func.sum(
                    case(
                        (
                            StudentCourseAssessment.enrollment_status
                            == EnrollmentStatus.DROPPED,
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("dropped_students"),

            func.coalesce(
                func.avg(
                    CourseProgress.progress_percentage,
                ),
                0,
            ).label("average_progress"),
        )
        .outerjoin(
            StudentCourseAssessment,
            StudentCourseAssessment.course_id == Course.id,
        )
        .outerjoin(
            CourseProgress,
            (
                CourseProgress.course_id
                == StudentCourseAssessment.course_id
            )
            & (
                CourseProgress.student_profile_id
                == StudentCourseAssessment.student_profile_id
            ),
        )
        .filter(
            Course.instructor_teacher_profile_id
            == teacher_profile_id,
            Course.is_active.is_(True),
        )
        .group_by(
            Course.id,
            Course.title,
            Course.thumbnail_url,
            Course.difficulty_level,
        )
        .order_by(
            Course.title.asc(),
        )
        .all()
    )


def get_teacher_dashboard_summary(
    db: Session,
    teacher_profile_id: str,
):
    return (
        db.query(
            func.count(
                func.distinct(Course.id),
            ).label("total_courses"),

            func.count(
                StudentCourseAssessment.id,
            ).label("total_students"),

            func.coalesce(
                func.sum(
                    case(
                        (
                            StudentCourseAssessment.enrollment_status
                            == EnrollmentStatus.COMPLETED,
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("completed_students"),

            func.coalesce(
                func.avg(
                    CourseProgress.progress_percentage,
                ),
                0,
            ).label("average_progress"),
        )
        .outerjoin(
            StudentCourseAssessment,
            StudentCourseAssessment.course_id == Course.id,
        )
        .outerjoin(
            CourseProgress,
            (
                CourseProgress.course_id == Course.id
            )
            & (
                CourseProgress.student_profile_id
                == StudentCourseAssessment.student_profile_id
            ),
        )
        .filter(
            Course.instructor_teacher_profile_id
            == teacher_profile_id,
            Course.is_active.is_(True),
        )
        .first()
    )


def get_course_analytics_summary(
    db: Session,
    teacher_profile_id: str,
    course_id: str,
):
    return (
        db.query(
            Course.id.label("course_id"),
            Course.title,
            Course.description,
            Course.thumbnail_url,
            Course.difficulty_level,
            Course.updated_at,

            func.count(
                StudentCourseAssessment.id,
            ).label("total_students"),

            func.coalesce(
                func.sum(
                    case(
                        (
                            StudentCourseAssessment.enrollment_status
                            == EnrollmentStatus.COMPLETED,
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("completed_students"),

            func.coalesce(
                func.sum(
                    case(
                        (
                            (
                                StudentCourseAssessment.enrollment_status
                                == EnrollmentStatus.ACTIVE
                            )
                            & (
                                CourseProgress.progress_percentage > 0
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("in_progress_students"),

            func.coalesce(
                func.sum(
                    case(
                        (
                            (
                                StudentCourseAssessment.enrollment_status
                                == EnrollmentStatus.ACTIVE
                            )
                            & (
                                CourseProgress.progress_percentage == 0
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("not_started_students"),

            func.coalesce(
                func.sum(
                    case(
                        (
                            StudentCourseAssessment.enrollment_status
                            == EnrollmentStatus.DROPPED,
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("dropped_students"),

            func.coalesce(
                func.avg(
                    CourseProgress.progress_percentage,
                ),
                0,
            ).label("average_progress"),
        )
        .outerjoin(
            StudentCourseAssessment,
            StudentCourseAssessment.course_id == Course.id,
        )
        .outerjoin(
            CourseProgress,
            (
                CourseProgress.course_id
                == StudentCourseAssessment.course_id
            )
            & (
                CourseProgress.student_profile_id
                == StudentCourseAssessment.student_profile_id
            ),
        )
        .filter(
            Course.id == course_id,
            Course.instructor_teacher_profile_id
            == teacher_profile_id,
            Course.is_active.is_(True),
        )
        .group_by(
            Course.id,
            Course.title,
            Course.description,
            Course.thumbnail_url,
            Course.difficulty_level,
            Course.updated_at,
        )
        .first()
    )

def get_progress_distribution(
    db: Session,
    course_id: str,
):
    return (
        db.query(
            func.coalesce(
                func.sum(
                    case(
                        (
                            CourseProgress.progress_percentage.between(
                                0,
                                24,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("progress_0_24"),

            func.coalesce(
                func.sum(
                    case(
                        (
                            CourseProgress.progress_percentage.between(
                                25,
                                49,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("progress_25_49"),

            func.coalesce(
                func.sum(
                    case(
                        (
                            CourseProgress.progress_percentage.between(
                                50,
                                74,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("progress_50_74"),

            func.coalesce(
                func.sum(
                    case(
                        (
                            CourseProgress.progress_percentage.between(
                                75,
                                99,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("progress_75_99"),

            func.coalesce(
                func.sum(
                    case(
                        (
                            CourseProgress.progress_percentage
                            == 100,
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("progress_100"),
        )
        .filter(
            CourseProgress.course_id == course_id,
        )
        .first()
    )



def get_course_students_count(
    db: Session,
    teacher_profile_id: str,
    course_id: str,
    search: str | None,
    status: StudentLearningStatus | None,
) -> int:

    query = (
        db.query(StudentCourseAssessment.id)
        .join(
            Course,
            Course.id == StudentCourseAssessment.course_id,
        )
        .join(
            StudentProfile,
            StudentProfile.id
            == StudentCourseAssessment.student_profile_id,
        )
        .join(
            User,
            User.id == StudentProfile.user_id,
        )
        .outerjoin(
            CourseProgress,
            and_(
                CourseProgress.course_id
                == StudentCourseAssessment.course_id,
                CourseProgress.student_profile_id
                == StudentCourseAssessment.student_profile_id,
            ),
        )
        .filter(
            Course.id == course_id,
            Course.instructor_teacher_profile_id
            == teacher_profile_id,
        )
    )

    if search:
        query = query.filter(
            or_(
                User.full_name.ilike(f"%{search}%"),
                User.registration_number.ilike(f"%{search}%"),
            )
        )

    if status == StudentLearningStatus.COMPLETED:
        query = query.filter(
            StudentCourseAssessment.enrollment_status
            == EnrollmentStatus.COMPLETED,
        )

    elif status == StudentLearningStatus.DROPPED:
        query = query.filter(
            StudentCourseAssessment.enrollment_status
            == EnrollmentStatus.DROPPED,
        )

    elif status == StudentLearningStatus.NOT_STARTED:
        query = query.filter(
            StudentCourseAssessment.enrollment_status
            == EnrollmentStatus.ACTIVE,
            CourseProgress.progress_percentage == 0,
        )

    elif status == StudentLearningStatus.IN_PROGRESS:
        query = query.filter(
            StudentCourseAssessment.enrollment_status
            == EnrollmentStatus.ACTIVE,
            CourseProgress.progress_percentage > 0,
        )

    return query.count()


def get_course_students(
    db: Session,
    teacher_profile_id: str,
    course_id: str,
    search: str | None,
    status: StudentLearningStatus | None,
    page: int,
    page_size: int,
):

    offset = (page - 1) * page_size

    lesson_progress_summary = (
    db.query(
        LessonProgress.student_profile_id.label(
            "student_profile_id",
        ),
        CourseModule.course_id.label("course_id"),
        func.coalesce(
            func.sum(
                LessonProgress.time_spent_seconds,
            ),
            0,
        ).label("total_time_spent_seconds"),
        func.max(
            LessonProgress.last_accessed_at,
        ).label("last_accessed_at"),
    )
    .join(
        Lesson,
        Lesson.id == LessonProgress.lesson_id,
    )
    .join(
        CourseModule,
        CourseModule.id == Lesson.module_id,
    )
    .group_by(
        LessonProgress.student_profile_id,
        CourseModule.course_id,
    )
    .subquery()
)

    query = (
        db.query(
            StudentProfile.id.label("student_id"),
            User.registration_number,
            User.full_name.label("student_name"),
            User.email,
            StudentProfile.grade,

            StudentCourseAssessment.created_at.label(
                "enrolled_at",
            ),

            StudentCourseAssessment.enrollment_status,

            CourseProgress.progress_percentage,
            CourseProgress.completed_lessons,
            CourseProgress.total_lessons,

            func.coalesce(
                lesson_progress_summary.c.total_time_spent_seconds,
                0,
            ).label("total_time_spent_seconds"),

            lesson_progress_summary.c.last_accessed_at.label(
                "last_accessed_at",
            ),
        )
        .join(
            Course,
            Course.id == StudentCourseAssessment.course_id,
        )
        .join(
            StudentProfile,
            StudentProfile.id
            == StudentCourseAssessment.student_profile_id,
        )
        .join(
            User,
            User.id == StudentProfile.user_id,
        )
        .outerjoin(
            CourseProgress,
            and_(
                CourseProgress.course_id
                == StudentCourseAssessment.course_id,
                CourseProgress.student_profile_id
                == StudentCourseAssessment.student_profile_id,
            ),
        )
        .outerjoin(
            lesson_progress_summary,
            and_(
                lesson_progress_summary.c.student_profile_id
                == StudentCourseAssessment.student_profile_id,
                lesson_progress_summary.c.course_id
                == StudentCourseAssessment.course_id,
            ),
        )
        .filter(
            Course.id == course_id,
            Course.instructor_teacher_profile_id
            == teacher_profile_id,
            Course.is_active.is_(True),
        )
    )

    if search:
        query = query.filter(
            or_(
                User.full_name.ilike(f"%{search}%"),
                User.registration_number.ilike(f"%{search}%"),
            )
        )

    if status == StudentLearningStatus.COMPLETED:
        query = query.filter(
            StudentCourseAssessment.enrollment_status
            == EnrollmentStatus.COMPLETED,
        )

    elif status == StudentLearningStatus.DROPPED:
        query = query.filter(
            StudentCourseAssessment.enrollment_status
            == EnrollmentStatus.DROPPED,
        )

    elif status == StudentLearningStatus.NOT_STARTED:
        query = query.filter(
            StudentCourseAssessment.enrollment_status
            == EnrollmentStatus.ACTIVE,
            CourseProgress.progress_percentage == 0,
        )

    elif status == StudentLearningStatus.IN_PROGRESS:
        query = query.filter(
            StudentCourseAssessment.enrollment_status
            == EnrollmentStatus.ACTIVE,
            CourseProgress.progress_percentage > 0,
        )

    return (
        query.group_by(
            StudentProfile.id,
            User.registration_number,
            User.full_name,
            User.email,
            StudentProfile.grade,
            StudentCourseAssessment.created_at,
            StudentCourseAssessment.enrollment_status,
            CourseProgress.progress_percentage,
            CourseProgress.completed_lessons,
            CourseProgress.total_lessons,
            lesson_progress_summary.c.total_time_spent_seconds,
            lesson_progress_summary.c.last_accessed_at,
        )
        .order_by(User.full_name.asc())
        .offset(offset)
        .limit(page_size)
        .all()
    )

def get_course_students_export(
    db: Session,
    teacher_profile_id: str,
    course_id: str,
    search: str | None = None,
    status: StudentLearningStatus | None = None,
):
    return get_course_students(
        db=db,
        teacher_profile_id=teacher_profile_id,
        course_id=course_id,
        search=search,
        status=status,
        page=1,
        page_size=1000000,
    )