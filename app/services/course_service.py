from datetime import datetime
from sqlalchemy import func, or_, String
from sqlalchemy.exc import SQLAlchemyError
from typing import Optional
from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session, joinedload

from app.models.subject_model import Subject
from app.core.enums import (
    CourseBuilderStatus,
    CourseLevel,
    LectureContentType,
)
from app.models.course_model import (
    Course,
    CourseStatus,
    # Aliased to keep it distinct from the CourseLevel/CourseDifficulty names
    # used by the schemas and core enums.
    CourseDifficulty as CourseModelDifficulty,
)
from app.models.user_model import User
from app.repository.course_repository import (
    create_course,
    get_course_by_id,
    get_course_review_by_id,
    get_courses_by_creator,
    get_subject_by_id,
    get_teacher_profile_by_user_id,
    update_course,
    get_category_by_id,
)

from app.schemas.course_schema import (
    CourseAdminListResponse,
    CourseResponse,
    CourseListResponse,
    CourseDetailResponse,
    CourseReviewResponse,
    ModuleReviewResponse,
    LessonReviewResponse,
    CreateCourseRequest,
    UpdateCourseRequest,
    MessageResponse,
    PublishCourseResponse,
    UnpublishCourseResponse,
    CourseBuilderListResponse,
    CourseBuilderReviewResponse,
    CourseBuilderReviewModuleResponse,
    CourseBuilderReviewLessonResponse,
    CourseBuilderSubmitResponse,
    CourseBuilderPublishResponse,
)
from app.models.course_subject_model import CourseSubject
from app.models.course_builder_model import CourseBuilder
from app.models.course_builder_section_model import CourseBuilderSection
from app.models.course_category_model import CourseCategory
from app.models.teacher_profile_model import TeacherProfile
from app.models.teacher_subject_model import TeacherSubject
from app.models.student_course_assessment_model import StudentCourseAssessment
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.course_progress_model import CourseProgress
from app.models.lesson_model import Lesson, LessonType
from app.models.lesson_content_model import LessonContent
from app.models.coursemodule_model import CourseModule
from app.utils.course_image_upload import (
    save_course_thumbnail,
)
from app.services.content_url_service import resolve_secure_content_url


def build_course_response(
    course: Course,
) -> CourseResponse:
    return CourseResponse(
        id=course.id,
        title=course.title,
        description=course.description,
        category_id=course.category_id,
        subject_ids=[
            course_subject.subject_id
            for course_subject in course.course_subjects
        ],
        thumbnail_url=resolve_secure_content_url(course.thumbnail_url),
        difficulty_level=course.difficulty_level,
        status=course.status.value,
        created_by=course.created_by,
    )


def build_course_detail_response(
    course: Course,
) -> CourseDetailResponse:
    return CourseDetailResponse(
        id=course.id,
        title=course.title,
        description=course.description,
        category_id=course.category_id,
        subject_ids=[
            course_subject.subject_id
            for course_subject in course.course_subjects
        ],
        thumbnail_url=resolve_secure_content_url(course.thumbnail_url),
        difficulty_level=course.difficulty_level,
        status=course.status.value,
        created_by=course.created_by,
        instructor_teacher_profile_id=course.instructor_teacher_profile_id,
    )


def create_course_service(
    db: Session,
    current_user: User,
    payload: CreateCourseRequest,
    thumbnail: Optional[UploadFile],
) -> CourseResponse:

    try:
        # Validate primary category
        category = get_category_by_id(
            db,
            payload.category_id,
        )

        if category is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Category not found.",
            )

        teacher_profile_id = None

        if (
            current_user.role
            and current_user.role.name.lower() == "teacher"
        ):
            teacher_profile = get_teacher_profile_by_user_id(
                db,
                current_user.id,
            )

            if teacher_profile is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Teacher profile not found.",
                )

            teacher_profile_id = teacher_profile.id

        course = Course(
            created_by=current_user.id,
            instructor_teacher_profile_id=teacher_profile_id,
            category_id=payload.category_id,
            title=payload.title,
            description=payload.description,
            difficulty_level=payload.difficulty_level,
            status=CourseStatus.DRAFT,
            is_active=True,
        )

        new_course = create_course(
            db,
            course,
        )

        if payload.subject_ids:
            for subject_id in payload.subject_ids:

                subject = get_subject_by_id(
                    db,
                    subject_id,
                )

                if subject is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Subject {subject_id} not found.",
                    )

                db.add(
                    CourseSubject(
                        course_id=new_course.id,
                        subject_id=subject_id,
                    )
                )

        db.commit()
        db.refresh(new_course)
        if thumbnail is not None:
            new_course.thumbnail_url = save_course_thumbnail(
                thumbnail,
                new_course.id,
            )

        update_course(
            db,
            new_course,
        )
        return build_course_response(
            new_course,
        )

    except HTTPException:
        db.rollback()
        raise

    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create course."
        ) from e


def get_my_courses_service(
    search: Optional[str],
    db: Session,
    current_user: User,
):
    query = (
        db.query(Course)
        .options(
            joinedload(Course.course_subjects)
        )
    )
    if current_user.role.name.lower() != "admin":
        query = query.filter(
            Course.created_by == current_user.id
        )

    if search and search.strip():
        search = search.strip()

        query = (
            query.outerjoin(
                CourseSubject,
                CourseSubject.course_id == Course.id,
            )
            .outerjoin(
                Subject,
                Subject.id == CourseSubject.subject_id,
            )
            .filter(
                or_(
                    Course.title.ilike(f"%{search}%"),
                    Subject.name.ilike(f"%{search}%"),
                    Course.status.ilike(f"%{search}%"),
                )
            )
            .distinct()
        )

    courses = (
        query.order_by(Course.created_at.desc())
        .all()
    )

    response = []

    if current_user.role.name.lower() == "admin":
        for course in courses:
            course_response = CourseAdminListResponse.model_validate(course)
            course_response.students = 25
            course_response.subject_ids = [
                cs.subject_id
                for cs in course.course_subjects
            ]
            response.append(course_response)
    else:
        for course in courses:
            course_response = CourseListResponse.model_validate(course)
            course_response.subject_ids = [
                cs.subject_id
                for cs in course.course_subjects
            ]
            response.append(course_response)

    return response

def get_course_details_service(
    db: Session,
    current_user: User,
    course_id: str,
):
    course = get_course_by_id(
        db,
        course_id,
    )

    if course is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        )

    return build_course_detail_response(
        course,
    )

def get_course_review_service(
    db: Session,
    current_user: User,
    course_id: str,
):
    course = get_course_review_by_id(
        db,
        course_id,
    )

    if course is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        )

    if (
        course.created_by != current_user.id
        and current_user.role.name.lower() != "admin"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to review this course.",
        )

    return CourseReviewResponse(
        id=course.id,
        title=course.title,
        description=course.description,
        category_id=course.category_id,
        # category_name=course.category.name if course.category else None,
        thumbnail_url=resolve_secure_content_url(course.thumbnail_url),
        difficulty_level=course.difficulty_level,
        status=course.status.value,
        # subject_name=course.subject.name if course.subject else "",
        modules=[
            ModuleReviewResponse(
                id=module.id,
                module_name=module.module_name,
                description=module.description,
                display_order=module.display_order,
                lessons=[
                    LessonReviewResponse(
                        id=lesson.id,
                        lesson_title=lesson.lesson_title,
                        lesson_type=lesson.lesson_type.value,
                        # duration_minutes=lesson.duration_minutes,
                        display_order=lesson.display_order,
                    )
                    for lesson in sorted(
                        module.lessons,
                        key=lambda x: x.display_order,
                    )
                ],
            )
            for module in sorted(
                course.modules,
                key=lambda x: x.display_order,
            )
        ],
    )

def update_course_service(
    db: Session,
    current_user: User,
    course_id: str,
    payload: UpdateCourseRequest,
    thumbnail: Optional[UploadFile] = None
):
    course = get_course_by_id(
        db,
        course_id,
    )
    
    if (
    course.created_by != current_user.id
    and current_user.role.name.lower() != "admin"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to update this course.",
        )
        
    if course is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        )

    if payload.title is not None:
        course.title = payload.title

    if payload.description is not None:
        course.description = payload.description

    if payload.category_id is not None:
        category = get_category_by_id(
            db,
            payload.category_id,
        )

        if category is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Category not found.",
            )

        course.category_id = payload.category_id
        
    if payload.subject_ids is not None:
     
        (
            db.query(CourseSubject)
            .filter(CourseSubject.course_id == course.id)
            .delete(synchronize_session=False)
        )

        if payload.subject_ids:

            # Validate all subjects
            for subject_id in payload.subject_ids:

                subject = get_subject_by_id(
                    db,
                    subject_id,
                )

                if subject is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Subject {subject_id} not found.",
                    )

            # Insert new mappings
            for subject_id in set(payload.subject_ids):

                db.add(
                    CourseSubject(
                        course_id=course.id,
                        subject_id=subject_id,
                    )
                )
            
    if payload.difficulty_level is not None:
        course.difficulty_level = payload.difficulty_level

    # Only Admin can change course status
    if payload.status is not None:

        # if current_user.role.name.lower() != "admin":
        #     raise HTTPException(
        #         status_code=status.HTTP_403_FORBIDDEN,
        #         detail="Only Admin can publish or unpublish courses.",
        #     )

        course.status = payload.status

        if payload.status == CourseStatus.PUBLISHED:
            course.published_at = datetime.utcnow()

        elif payload.status == CourseStatus.UNPUBLISHED:
            course.published_at = None
    
    if thumbnail is not None:
        course.thumbnail_url = save_course_thumbnail(
            thumbnail,
            course.id,
        )
        
    course.updated_at = datetime.utcnow()

    course = update_course(
        db,
        course,
    )

    return build_course_response(
        course,
    )


def save_draft_service(
    db: Session,
    current_user: User,
    course_id: str,
):
    course = get_course_by_id(
        db,
        course_id,
    )

    if course is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        )

    course.status = CourseStatus.DRAFT

    update_course(
        db,
        course,
    )

    return MessageResponse(
        message="Course saved as draft successfully."
    )

def publish_course_service(
    db: Session,
    current_user: User,
    course_id: str,
):
    course = get_course_by_id(
        db,
        course_id,
    )

    if course is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        )

    # Only the course owner or admin can publish
    if (
        course.created_by != current_user.id
        and current_user.role.name.lower() != "admin"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to publish this course.",
        )

    if course.status == CourseStatus.PUBLISHED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course is already published.",
        )

    # if len(course.modules) == 0:
    #     raise HTTPException(
    #         status_code=status.HTTP_400_BAD_REQUEST,
    #         detail="Cannot publish a course without modules.",
    #     )

    course.status = CourseStatus.PUBLISHED
    course.published_at = datetime.utcnow()
    course.updated_at = datetime.utcnow()

    update_course(
        db,
        course,
    )

    return PublishCourseResponse(
        message="Course published successfully."
    )

def unpublish_course_service(
    db: Session,
    current_user: User,
    course_id: str,
):
    course = get_course_by_id(
        db,
        course_id,
    )

    if course is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        )

    if (
        course.created_by != current_user.id
        and current_user.role.name.lower() != "admin"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to unpublish this course.",
        )

    if course.status != CourseStatus.PUBLISHED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only published courses can be unpublished.",
        )

    course.status = CourseStatus.UNPUBLISHED
    course.published_at = None

    update_course(
        db,
        course,
    )

    return UnpublishCourseResponse(
        message="Course unpublished successfully."
    )

def get_my_course_builders_service(
    search: Optional[str],
    db: Session,
    current_user: User,
):
    query = (
        db.query(CourseBuilder)
        .options(
            joinedload(CourseBuilder.category),
            joinedload(CourseBuilder.learning_items),
        )
    )

    # ----------------------------------------------------------
    # Teacher ownership
    # ----------------------------------------------------------

    if current_user.role.name.lower() != "admin":
        teacher_profile = get_teacher_profile_by_user_id(
            db,
            current_user.id,
        )

        if teacher_profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Teacher profile not found.",
            )

        query = query.filter(
            CourseBuilder.teacher_profile_id == teacher_profile.id
        )

    # ----------------------------------------------------------
    # Search
    # ----------------------------------------------------------

    if search and search.strip():
        search = search.strip()

        # The status column stores enum *names* ("UNDER_REVIEW") while the UI
        # shows the labels ("Under Review"), so an ilike on the raw column never
        # matched what the user typed. Match the label, filter by the member.
        matched_statuses = [
            member
            for member in CourseBuilderStatus
            if search.lower() in member.value.lower()
        ]

        conditions = [
            CourseBuilder.course_title.ilike(f"%{search}%"),
            CourseBuilder.course_subtitle.ilike(f"%{search}%"),
            CourseBuilder.language.ilike(f"%{search}%"),
            CourseBuilder.category.has(
                CourseCategory.name.ilike(f"%{search}%")
            ),
            # The Subjects column renders the owning teacher's subjects, so the
            # search has to look there for "subject name" to mean anything.
            CourseBuilder.teacher_profile.has(
                TeacherProfile.subjects.any(
                    TeacherSubject.subject.has(
                        Subject.name.ilike(f"%{search}%")
                    )
                )
            ),
        ]

        if matched_statuses:
            conditions.append(CourseBuilder.status.in_(matched_statuses))

        query = query.filter(or_(*conditions))

    # ----------------------------------------------------------
    # Get builders
    # ----------------------------------------------------------

    course_builders = (
        query
        .order_by(CourseBuilder.created_at.desc())
        .all()
    )
    course_ids = [
        builder.course_id
        for builder in course_builders
        if builder.course_id
    ]
    student_counts = _get_builder_student_counts(
        db,
        course_ids,
    )

    response = []

    for builder in course_builders:
        builder_response = (
            CourseBuilderListResponse.model_validate(
                builder
            )
        )
        builder_response.students = student_counts.get(
            builder.course_id,
            0,
        )
        response.append(builder_response)

    return response


def _get_builder_student_counts(
    db: Session,
    course_ids: list[str],
) -> dict[str, int]:
    if not course_ids:
        return {}

    try:
        return {
            course_id: int(count or 0)
            for course_id, count in (
                db.query(
                    StudentCourseAssessment.course_id,
                    func.count(
                        StudentCourseAssessment.id
                    ),
                )
                .filter(
                    StudentCourseAssessment.course_id.in_(
                        course_ids
                    )
                )
                .group_by(
                    StudentCourseAssessment.course_id
                )
                .all()
            )
        }
    except SQLAlchemyError:
        db.rollback()

    now = datetime.utcnow()

    try:
        return {
            course_id: int(count or 0)
            for course_id, count in (
                db.query(
                    Entitlement.course_id,
                    func.count(
                        func.distinct(Entitlement.student_id)
                    ),
                )
                .filter(
                    Entitlement.course_id.in_(course_ids),
                    Entitlement.status == EntitlementStatus.ACTIVE,
                    Entitlement.access_start_at <= now,
                    or_(
                        Entitlement.access_expires_at.is_(None),
                        Entitlement.access_expires_at >= now,
                    ),
                )
                .group_by(Entitlement.course_id)
                .all()
            )
        }
    except SQLAlchemyError:
        db.rollback()
        return {}


def _is_admin(current_user: User) -> bool:
    return current_user.role.name.lower() == "admin"


def _get_course_builder_for_review(
    db: Session,
    course_builder_id: str,
) -> CourseBuilder | None:
    return (
        db.query(CourseBuilder)
        .options(
            joinedload(CourseBuilder.teacher_profile),
            joinedload(CourseBuilder.sections).joinedload(
                CourseBuilderSection.lectures
            ),
        )
        .filter(CourseBuilder.id == course_builder_id)
        .first()
    )


def _ensure_course_builder_access(
    db: Session,
    current_user: User,
    course_builder: CourseBuilder,
) -> None:
    if _is_admin(current_user):
        return

    teacher_profile = get_teacher_profile_by_user_id(
        db,
        current_user.id,
    )

    if (
        teacher_profile is None
        or course_builder.teacher_profile_id != teacher_profile.id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this course builder.",
        )


def _map_builder_level_to_course_difficulty(
    level: CourseLevel | None,
) -> CourseModelDifficulty:
    if level == CourseLevel.INTERMEDIATE:
        return CourseModelDifficulty.INTERMEDIATE

    if level == CourseLevel.EXPERT:
        return CourseModelDifficulty.ADVANCED

    return CourseModelDifficulty.BEGINNER


def _map_builder_lecture_type(
    lecture_type: LectureContentType,
) -> LessonType:
    if lecture_type == LectureContentType.PDF:
        return LessonType.PDF

    if lecture_type == LectureContentType.VIDEO:
        return LessonType.VIDEO

    return LessonType.TEXT


def _clear_published_course_modules(
    db: Session,
    course: Course,
) -> None:
    lesson_ids: list[str] = [
        lesson.id
        for module in course.modules
        for lesson in module.lessons
    ]
    lesson_id_set = set(lesson_ids)

    if lesson_ids:
        course_progress_records = (
            db.query(CourseProgress)
            .filter(
                or_(
                    CourseProgress.last_accessed_lesson_id.in_(lesson_ids),
                    CourseProgress.next_lesson_id.in_(lesson_ids),
                )
            )
            .all()
        )

        for progress in course_progress_records:
            if progress.last_accessed_lesson_id in lesson_id_set:
                progress.last_accessed_lesson_id = None
            if progress.next_lesson_id in lesson_id_set:
                progress.next_lesson_id = None

    for module in list(course.modules):
        for activity in list(module.learning_activities):
            activity.module_id = None

        for module_topic in list(module.module_topics):
            db.delete(module_topic)

        for lesson in list(module.lessons):
            for recommendation in list(lesson.ai_recommendations):
                recommendation.lesson_id = None

        db.delete(module)

    db.flush()


def get_course_builder_review_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> CourseBuilderReviewResponse:
    course_builder = _get_course_builder_for_review(
        db,
        course_builder_id,
    )

    if course_builder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course builder not found.",
        )

    _ensure_course_builder_access(
        db,
        current_user,
        course_builder,
    )

    sections = sorted(
        course_builder.sections,
        key=lambda section: section.display_order,
    )

    return CourseBuilderReviewResponse(
        id=course_builder.id,
        course_id=course_builder.course_id,
        title=course_builder.course_title,
        description=course_builder.course_description,
        category_id=course_builder.category_id,
        thumbnail_url=resolve_secure_content_url(course_builder.thumbnail_url),
        difficulty_level=(
            course_builder.level.value
            if course_builder.level
            else None
        ),
        status=course_builder.status.value,
        modules=[
            CourseBuilderReviewModuleResponse(
                id=section.id,
                module_name=section.section_title,
                description=section.section_description,
                display_order=section.display_order,
                lessons=[
                    CourseBuilderReviewLessonResponse(
                        id=lecture.id,
                        lesson_title=lecture.lecture_title,
                        lesson_type=lecture.lecture_type.value,
                        display_order=lecture.display_order,
                    )
                    for lecture in sorted(
                        section.lectures,
                        key=lambda item: item.display_order,
                    )
                ],
            )
            for section in sections
        ],
    )


def delete_course_builder_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> MessageResponse:
    course_builder = (
        db.query(CourseBuilder)
        .filter(CourseBuilder.id == course_builder_id)
        .first()
    )

    if course_builder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course builder not found.",
        )

    _ensure_course_builder_access(
        db,
        current_user,
        course_builder,
    )

    if course_builder.status != CourseBuilderStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only draft courses can be deleted.",
        )

    try:
        db.delete(course_builder)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete course builder.",
        ) from exc

    return MessageResponse(
        message="Course builder deleted successfully."
    )


def submit_course_builder_for_review_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> CourseBuilderSubmitResponse:
    course_builder = _get_course_builder_for_review(
        db,
        course_builder_id,
    )

    if course_builder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course builder not found.",
        )

    _ensure_course_builder_access(
        db,
        current_user,
        course_builder,
    )

    if not course_builder.course_title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course title is required before submitting for review.",
        )

    if not course_builder.course_description:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course description is required before submitting for review.",
        )

    if not course_builder.category_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course category is required before submitting for review.",
        )

    course_builder.status = CourseBuilderStatus.UNDER_REVIEW
    course_builder.is_submitted = True
    course_builder.submitted_at = datetime.utcnow()
    course_builder.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(course_builder)

    return CourseBuilderSubmitResponse(
        message="Course submitted for review successfully.",
        course_builder_id=course_builder.id,
        status=course_builder.status.value,
    )


def publish_course_builder_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> CourseBuilderPublishResponse:
    course_builder = _get_course_builder_for_review(
        db,
        course_builder_id,
    )

    if course_builder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course builder not found.",
        )

    if not _is_admin(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an admin can publish reviewed course builders.",
        )

    if not course_builder.course_title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course title is required before publishing.",
        )

    if not course_builder.course_description:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course description is required before publishing.",
        )

    if not course_builder.category_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course category is required before publishing.",
        )

    teacher_profile = course_builder.teacher_profile

    if teacher_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found.",
        )

    course = (
        db.query(Course)
        .options(joinedload(Course.modules).joinedload(CourseModule.lessons))
        .filter(Course.id == course_builder.course_id)
        .first()
        if course_builder.course_id
        else None
    )

    published_at = datetime.utcnow()

    if course is None:
        course = Course(
            created_by=teacher_profile.user_id,
            instructor_teacher_profile_id=teacher_profile.id,
            category_id=course_builder.category_id,
            title=course_builder.course_title,
            description=course_builder.course_description,
            thumbnail_url=course_builder.thumbnail_url,
            difficulty_level=_map_builder_level_to_course_difficulty(
                course_builder.level
            ),
            status=CourseStatus.PUBLISHED,
            published_at=published_at,
            is_active=True,
        )
        db.add(course)
        db.flush()
        course_builder.course_id = course.id
    else:
        course.category_id = course_builder.category_id
        course.title = course_builder.course_title
        course.description = course_builder.course_description
        course.thumbnail_url = course_builder.thumbnail_url
        course.difficulty_level = _map_builder_level_to_course_difficulty(
            course_builder.level
        )
        course.status = CourseStatus.PUBLISHED
        course.published_at = published_at
        course.updated_at = published_at

        _clear_published_course_modules(db, course)

    for section in sorted(
        course_builder.sections,
        key=lambda item: item.display_order,
    ):
        module = CourseModule(
            course_id=course.id,
            module_name=section.section_title,
            description=section.section_description,
            display_order=section.display_order,
        )
        db.add(module)
        db.flush()

        for lecture in sorted(
            section.lectures,
            key=lambda item: item.display_order,
        ):
            lesson = Lesson(
                module_id=module.id,
                lesson_title=lecture.lecture_title,
                lesson_description=lecture.lecture_description,
                lesson_type=_map_builder_lecture_type(
                    lecture.lecture_type
                ),
                duration_seconds=lecture.duration_seconds,
                display_order=lecture.display_order,
                is_preview=lecture.is_preview,
            )
            db.add(lesson)
            db.flush()

            if lecture.content:
                db.add(
                    LessonContent(
                        lesson_id=lesson.id,
                        content_url=lecture.content.content_url,
                        text_content=lecture.content.text_content,
                        original_file_name=lecture.content.original_file_name,
                        file_size=lecture.content.file_size,
                        mime_type=lecture.content.mime_type,
                        page_count=lecture.content.page_count,
                    )
                )

    course_builder.status = CourseBuilderStatus.PUBLISHED
    course_builder.is_published = True
    course_builder.published_at = published_at
    course_builder.updated_at = published_at

    db.commit()
    db.refresh(course)
    db.refresh(course_builder)

    return CourseBuilderPublishResponse(
        message="Course published successfully.",
        course_id=course.id,
    )
