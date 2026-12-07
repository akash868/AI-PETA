from fastapi import HTTPException

from sqlalchemy import asc, desc, func
from sqlalchemy.orm import Session

from typing import Optional

from app.models.course_builder_learning_item_model import (
    CourseBuilderLearningItem
)

from app.models.course_model import (
    Course,
    CourseStatus
)

from app.models.course_builder_model import (
    CourseBuilder
)

from app.models.student_course_assessment_model import (
    StudentCourseAssessment
)

from app.models.teacher_profile_model import (
    TeacherProfile
)

from app.models.coursemodule_model import (
    CourseModule
)

from app.models.lesson_model import (
    Lesson
)

from app.models.lesson_progress_model import (
    LessonProgress
)

from app.models.assessment_model import (
    Assessment,
    AssessmentType
)


# ============================================================
# INSTRUCTOR
# ============================================================

def format_instructor(teacher_profile):

    if teacher_profile is None:
        return None

    user = getattr(
        teacher_profile,
        "user",
        None
    )

    return {
        "id": str(teacher_profile.id),

        "name": (
            getattr(user, "full_name", None)
            or getattr(
                teacher_profile,
                "full_name",
                None
            )
            or ""
        ),

        "bio": getattr(
            teacher_profile,
            "bio",
            None
        ),

        "profile_image": (
            getattr(
                teacher_profile,
                "profile_image_url",
                None
            )
            or getattr(
                user,
                "profile_image_url",
                None
            )
        )
    }


# ============================================================
# PRICING
# ============================================================

def get_pricing_details(course_builder):

    """
    Returns:

        pricing_type
        price

    Example:

        custom_price = 19.99
        pricing_type = CUSTOM

    returns:

        {
            "pricing_type": "CUSTOM",
            "price": 19.99
        }

    Also supports existing data where pricing_type
    contains the actual amount, for example:

        "$19.99"

    In that case:

        {
            "pricing_type": "$19.99",
            "price": 19.99
        }
    """

    if course_builder is None:

        return {
            "pricing_type": None,
            "price": 0.0
        }

    # --------------------------------------------------------
    # Get pricing type
    # --------------------------------------------------------

    pricing_type = getattr(
        course_builder,
        "pricing_type",
        None
    )

    if pricing_type is not None:

        pricing_type_value = (
            pricing_type.value
            if hasattr(
                pricing_type,
                "value"
            )
            else str(pricing_type)
        )

    else:

        pricing_type_value = None

    # --------------------------------------------------------
    # Get custom price
    # --------------------------------------------------------

    custom_price = getattr(
        course_builder,
        "custom_price",
        None
    )

    # --------------------------------------------------------
    # If custom_price exists, use it
    # --------------------------------------------------------

    if custom_price is not None:

        try:

            price = float(
                custom_price
            )

            return {
                "pricing_type": pricing_type_value,
                "price": price
            }

        except (
            TypeError,
            ValueError
        ):

            pass

    # --------------------------------------------------------
    # Existing database data may contain:
    #
    # pricing_type = "$19.99"
    # --------------------------------------------------------

    if pricing_type_value:

        price_text = (
            pricing_type_value
            .strip()
        )

        try:

            cleaned_price = (
                price_text
                .replace("$", "")
                .replace("₹", "")
                .replace("€", "")
                .replace("£", "")
                .replace(",", "")
                .strip()
            )

            price = float(
                cleaned_price
            )

            return {
                "pricing_type": pricing_type_value,
                "price": price
            }

        except (
            TypeError,
            ValueError
        ):

            pass

    # --------------------------------------------------------
    # FREE / no price
    # --------------------------------------------------------

    return {
        "pricing_type": pricing_type_value,
        "price": 0.0
    }


# ============================================================
# COURSE CARD FORMAT
# ============================================================

def format_course(
    course,
    course_builder
):

    instructor_name = None

    instructor = getattr(
        course,
        "instructor",
        None
    )

    if instructor:

        user = getattr(
            instructor,
            "user",
            None
        )

        if user:

            instructor_name = getattr(
                user,
                "full_name",
                None
            )

        if not instructor_name:

            instructor_name = getattr(
                instructor,
                "full_name",
                None
            )

    # Get pricing
    pricing = get_pricing_details(
        course_builder
    )

    return {

        "id": str(course.id),

        "title": course.title,

        "description": course.description,

        "thumbnail_url": course.thumbnail_url,

        "difficulty_level": (
            course.difficulty_level.value
            if course.difficulty_level
            else None
        ),

        "subject_name": None,

        "category_id": (
            str(course.category_id)
            if course.category_id
            else None
        ),

        "duration": (
            course_builder.estimated_duration
            if course_builder
            else None
        ),

        "pricing_type": pricing[
            "pricing_type"
        ],

        "price": pricing[
            "price"
        ],

        "rating": 4.6,

        "review_count": 2341,

        "instructor_name": instructor_name
    }


# ============================================================
# PUBLISHED COURSES QUERY
# ============================================================

def get_published_courses_query(
    db: Session
):

    return (
        db.query(
            Course,
            CourseBuilder
        )
        .outerjoin(
            CourseBuilder,
            Course.id
            == CourseBuilder.course_id
        )
        .filter(
            Course.status
            == CourseStatus.PUBLISHED,

            Course.is_active
            == True
        )
    )


# ============================================================
# GET ALL COURSES
# ============================================================

def get_all_courses(
    db: Session,
    current_user
):

    query = get_published_courses_query(
        db
    )

    courses = query.all()

    return [
        format_course(
            course,
            course_builder
        )

        for course, course_builder
        in courses
    ]


# ============================================================
# SEARCH COURSES
# ============================================================

def search_courses(
    db: Session,
    search: str,
    current_user
):

    courses = (
        get_published_courses_query(
            db
        )
        .filter(
            Course.title.ilike(
                f"%{search}%"
            )
        )
        .all()
    )

    return [
        format_course(
            course,
            course_builder
        )

        for course, course_builder
        in courses
    ]


# ============================================================
# FILTER COURSES
# ============================================================

def filter_courses(
    db: Session,
    current_user,
    category_id: Optional[str] = None,
    level: Optional[str] = None,
    duration: Optional[str] = None,
    sort_by: Optional[str] = "recommended"
):

    query = get_published_courses_query(
        db
    )

    # --------------------------------------------------------
    # Category
    # --------------------------------------------------------

    if category_id:

        query = query.filter(
            Course.category_id
            == category_id
        )

    # --------------------------------------------------------
    # Level
    # --------------------------------------------------------

    if level:

        query = query.filter(
            Course.difficulty_level
            == level.upper()
        )

    # --------------------------------------------------------
    # Duration
    # --------------------------------------------------------

    if duration:

        query = query.filter(
            CourseBuilder.estimated_duration
            == duration
        )

    # --------------------------------------------------------
    # Sorting
    # --------------------------------------------------------

    if sort_by == "title_asc":

        query = query.order_by(
            asc(Course.title)
        )

    elif sort_by == "title_desc":

        query = query.order_by(
            desc(Course.title)
        )

    elif sort_by == "price_low":

        query = query.order_by(
            asc(
                CourseBuilder.custom_price
            )
        )

    elif sort_by == "price_high":

        query = query.order_by(
            desc(
                CourseBuilder.custom_price
            )
        )

    elif sort_by == "recommended":

        query = query.order_by(
            desc(Course.published_at)
        )

    courses = query.all()

    return [
        format_course(
            course,
            course_builder
        )

        for course, course_builder
        in courses
    ]


# ============================================================
# COURSE DETAILS
# ============================================================

def get_course_details(
    db: Session,
    course_id: str,
    current_user
):

    course_data = (
        db.query(
            Course,
            CourseBuilder
        )
        .outerjoin(
            CourseBuilder,
            Course.id
            == CourseBuilder.course_id
        )
        .filter(
            Course.id == course_id,

            Course.status
            == CourseStatus.PUBLISHED,

            Course.is_active
            == True
        )
        .first()
    )

    if course_data is None:

        raise HTTPException(
            status_code=404,
            detail="Course not found."
        )

    course, course_builder = course_data

    # ========================================================
    # ENROLLED COUNT
    # ========================================================

    enrolled_count = (
        db.query(
            func.count(
                StudentCourseAssessment.id
            )
        )
        .filter(
            StudentCourseAssessment.course_id
            == course.id
        )
        .scalar()
    )

    # ========================================================
    # PRICING
    # ========================================================

    pricing = get_pricing_details(
        course_builder
    )

    # ========================================================
    # LEARNING ITEMS
    # ========================================================

    learning_items = []

    # ========================================================
    # PREREQUISITES
    # ========================================================

    prerequisites = []

    if course_builder:

        learning_items_data = (
            db.query(
                CourseBuilderLearningItem
            )
            .filter(
                CourseBuilderLearningItem
                .course_builder_id
                == course_builder.id
            )
            .order_by(
                CourseBuilderLearningItem.display_order
            )
            .all()
        )

        for item in learning_items_data:

            item_type = getattr(
                item,
                "item_type",
                None
            )

            if item_type is not None:

                item_type_value = (
                    item_type.value
                    if hasattr(
                        item_type,
                        "value"
                    )
                    else str(item_type)
                )

            else:

                item_type_value = ""

            # ------------------------------------------------
            # PREREQUISITE
            # ------------------------------------------------

            if (
                item_type_value.upper()
                == "PREREQUISITE"
            ):

                if item.content:

                    prerequisites.append(
                        item.content
                    )

                continue

            # ------------------------------------------------
            # LEARNING ITEM
            # ------------------------------------------------

            learning_items.append(
                {
                    "id": str(item.id),

                    "item_type": (
                        item_type_value
                    ),

                    "content": item.content,

                    "display_order": (
                        item.display_order
                    )
                }
            )

    # ========================================================
    # INSTRUCTOR
    # ========================================================

    instructor = None

    if (
        course.instructor_teacher_profile_id
    ):

        teacher_profile = (
            db.query(
                TeacherProfile
            )
            .filter(
                TeacherProfile.id
                == course.instructor_teacher_profile_id
            )
            .first()
        )

        instructor = format_instructor(
            teacher_profile
        )

    # ========================================================
    # COURSE DETAILS RESPONSE
    # ========================================================

    return {

        "id": str(course.id),

        "title": course.title,

        "description": course.description,

        "thumbnail_url": course.thumbnail_url,

        "difficulty_level": (
            course.difficulty_level.value
            if course.difficulty_level
            else None
        ),

        "subject_name": None,

        "duration": (
            course_builder.estimated_duration
            if course_builder
            else None
        ),

        # IMPORTANT
        "pricing_type": (
            pricing["pricing_type"]
        ),

        # IMPORTANT
        "price": (
            pricing["price"]
        ),

        "rating": 4.6,

        "review_count": 2341,

        "enrolled_count": (
            enrolled_count or 0
        ),

        "learning_items": (
            learning_items
        ),

        "prerequisites": (
            prerequisites
        ),

        "instructor": instructor
    }


# ============================================================
# FORMAT DURATION
# ============================================================

def format_duration(
    seconds: int | None
):

    if not seconds:

        return "0 min"

    hours = seconds // 3600

    minutes = (
        seconds % 3600
    ) // 60

    if hours > 0 and minutes > 0:

        return (
            f"{hours}h "
            f"{minutes}m"
        )

    elif hours > 0:

        return f"{hours}h"

    else:

        return f"{minutes} min"


# ============================================================
# COURSE CURRICULUM
# ============================================================

def get_course_curriculum(
    db: Session,
    course_id: str,
    current_user
):

    course = (
        db.query(Course)
        .filter(
            Course.id == course_id
        )
        .first()
    )

    if not course:

        raise HTTPException(
            status_code=404,
            detail="Course not found."
        )

    modules = (
        db.query(
            CourseModule
        )
        .filter(
            CourseModule.course_id
            == course_id
        )
        .order_by(
            CourseModule.display_order
        )
        .all()
    )

    modules_data = []

    total_course_lessons = 0

    # All lessons and this user's progress rows in two queries, instead of
    # one query per module plus one per lesson.
    lessons_by_module = {}

    if modules:
        for lesson in (
            db.query(Lesson)
            .filter(
                Lesson.module_id.in_(
                    [module.id for module in modules]
                )
            )
            .order_by(
                Lesson.module_id,
                Lesson.display_order,
            )
        ):
            lessons_by_module.setdefault(lesson.module_id, []).append(lesson)

    progress_by_lesson = {}

    all_lesson_ids = [
        lesson.id
        for module_lessons in lessons_by_module.values()
        for lesson in module_lessons
    ]

    if all_lesson_ids:
        for progress in (
            db.query(LessonProgress)
            .filter(
                LessonProgress.lesson_id.in_(all_lesson_ids),
                LessonProgress.student_profile_id == current_user.id,
            )
        ):
            progress_by_lesson.setdefault(progress.lesson_id, progress)

    for module in modules:

        lessons = lessons_by_module.get(module.id, [])

        lessons_data = []

        total_module_duration_seconds = 0

        completed_lessons = 0

        for lesson in lessons:

            if lesson.duration_seconds:

                total_module_duration_seconds += (
                    lesson.duration_seconds
                )

            is_completed = False

            lesson_progress = progress_by_lesson.get(lesson.id)

            if (
                lesson_progress
                and lesson_progress.is_completed
            ):

                is_completed = True

                completed_lessons += 1

            lesson_type = getattr(
                lesson,
                "lesson_type",
                None
            )

            if lesson_type is not None:

                lesson_type_value = (
                    lesson_type.value
                    if hasattr(
                        lesson_type,
                        "value"
                    )
                    else str(lesson_type)
                )

            else:

                lesson_type_value = ""

            lessons_data.append(
                {
                    "id": str(lesson.id),

                    "title": (
                        lesson.lesson_title
                    ),

                    "lesson_type": (
                        lesson_type_value
                    ),

                    "duration": format_duration(
                        lesson.duration_seconds
                    ),

                    "is_completed": (
                        is_completed
                    )
                }
            )

        total_module_lessons = len(
            lessons
        )

        total_course_lessons += (
            total_module_lessons
        )

        progress_text = (
            f"{completed_lessons}/"
            f"{total_module_lessons} done"
        )

        modules_data.append(
            {
                "id": str(module.id),

                "module_name": (
                    module.module_name
                ),

                "total_lessons": (
                    total_module_lessons
                ),

                "total_duration": (
                    format_duration(
                        total_module_duration_seconds
                    )
                ),

                "completed_lessons": (
                    completed_lessons
                ),

                "progress_text": (
                    progress_text
                ),

                "lessons": (
                    lessons_data
                )
            }
        )

    return {

        "course_id": str(
            course_id
        ),

        "total_modules": len(
            modules
        ),

        "total_lessons": (
            total_course_lessons
        ),

        "modules": modules_data
    }


# ============================================================
# COURSE AssessmentS
# ============================================================

def get_course_assessments(
    db: Session,
    course_id: str,
    current_user
):

    course = (
        db.query(Course)
        .filter(
            Course.id == course_id,

            Course.status
            == CourseStatus.PUBLISHED,

            Course.is_active
            == True
        )
        .first()
    )

    if course is None:

        raise HTTPException(
            status_code=404,
            detail="Course not found."
        )

    # IMPORTANT:
    #
    # No status filter here.
    #
    # Therefore:
    #
    # DRAFT       -> included
    # PUBLISHED   -> included
    #
    assessments = (
        db.query(
            Assessment
        )
        .filter(
            Assessment.course_id
            == course_id
        )
        .order_by(
            Assessment.due_date.asc()
        )
        .all()
    )

    assessment_list = []

    for assessment in assessments:

        assessment_list.append(
            {
                "id": str(
                    assessment.id
                ),

                "title": (
                    assessment.title
                ),

                "due_date": (
                    assessment.due_date
                ),

                "total_marks": (
                    float(
                        assessment.total_marks
                    )
                    if assessment.total_marks
                    is not None
                    else 0.0
                )
            }
        )

    return {

        "course_id": str(
            course.id
        ),

        "total_assessments": len(
            assessments
        ),

        "assessments": (
            assessment_list
        )
    }


# ============================================================
# COURSE OVERVIEW
# ============================================================

def get_course_overview_details(
    db: Session,
    course_id: str,
    current_user
):

    course = (
        db.query(Course)
        .filter(
            Course.id == course_id
        )
        .first()
    )

    if not course:

        raise HTTPException(
            status_code=404,
            detail="Course not found."
        )

    # ========================================================
    # MODULES
    # ========================================================

    total_modules = (
        db.query(
            CourseModule
        )
        .filter(
            CourseModule.course_id
            == course_id
        )
        .count()
    )

    # ========================================================
    # LESSONS
    # ========================================================

    total_lessons = (
        db.query(
            Lesson
        )
        .join(
            CourseModule
        )
        .filter(
            CourseModule.course_id
            == course_id
        )
        .count()
    )

    # ========================================================
    # AssessmentS
    # ========================================================

    # DRAFT + PUBLISHED
    total_assessments = (
        db.query(
            Assessment
        )
        .filter(
            Assessment.course_id
            == course_id
        )
        .count()
    )

    # ========================================================
    # QUIZZES
    # ========================================================

    # DRAFT + PUBLISHED
    total_quizzes = (
        db.query(
            Assessment
        )
        .filter(
            Assessment.course_id
            == course_id,

            Assessment.assessment_type
            == AssessmentType.QUIZ
        )
        .count()
    )

    return {

        "total_modules": (
            total_modules
        ),

        "total_lessons": (
            total_lessons
        ),

        "total_assessments": (
            total_assessments
        ),

        "total_quizzes": (
            total_quizzes
        ),

        "language": "English",

        "difficulty_level": (
            course.difficulty_level.value
            if course.difficulty_level
            else None
        ),

        "last_updated": (
            course.updated_at
        )
    }


# ============================================================
# COURSE QUIZZES
# ============================================================

def get_course_quizzes(
    db: Session,
    course_id: str,
    current_user
):

    course = (
        db.query(Course)
        .filter(
            Course.id == course_id,

            Course.status
            == CourseStatus.PUBLISHED,

            Course.is_active
            == True
        )
        .first()
    )

    if course is None:

        raise HTTPException(
            status_code=404,
            detail="Course not found."
        )

    # IMPORTANT:
    #
    # No AssessmentStatus filter.
    #
    # All QUIZ Assessments are returned.
    #
    quizzes = (
        db.query(
            Assessment
        )
        .filter(
            Assessment.course_id
            == course_id,

            Assessment.assessment_type
            == AssessmentType.QUIZ
        )
        .order_by(
            Assessment.due_date.asc()
        )
        .all()
    )

    quiz_list = []

    for quiz in quizzes:

        quiz_list.append(
            {
                "id": str(
                    quiz.id
                ),

                "title": (
                    quiz.title
                ),

                "due_date": (
                    quiz.due_date
                ),

                "total_marks": (
                    float(
                        quiz.total_marks
                    )
                    if quiz.total_marks
                    is not None
                    else None
                )
            }
        )

    return {

        "course_id": str(
            course.id
        ),

        "total_quizzes": len(
            quizzes
        ),

        "quizzes": (
            quiz_list
        )
    }