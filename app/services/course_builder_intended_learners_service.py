from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.enums import (
    CourseBuilderStatus,
    CourseBuilderStep,
    CourseLevel,
    LearningItemType,
)
from app.models.course_builder_model import CourseBuilder
from app.models.course_model import Course, CourseDifficulty, CourseStatus
from app.models.user_model import User
from app.repository.course_builder_intended_learners_repository import (
    create_course_builder_draft,
    create_learning_items,
    delete_intended_learner_items,
    get_course_builder_by_id_and_teacher_id,
    get_learning_items_by_builder_id,
    get_teacher_profile_by_user_id,
)
from app.schemas.course_builder_intended_learners_schema import (
    CourseBuilderDraftResponse,
    IntendedLearnersResponse,
    IntendedLearnersUpdateRequest,
)
from app.services.course_builder_step_progress_service import mark_step_completed_and_update_progress


def get_teacher_profile_id(
    db: Session,
    current_user: User,
) -> str:
    teacher_profile = get_teacher_profile_by_user_id(
        db,
        current_user.id,
    )

    if teacher_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher profile not found.",
        )

    return teacher_profile.id


def get_owned_course_builder(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> CourseBuilder:
    teacher_profile_id = get_teacher_profile_id(
        db,
        current_user,
    )

    course_builder = get_course_builder_by_id_and_teacher_id(
        db,
        course_builder_id,
        teacher_profile_id,
    )

    if course_builder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course builder draft not found.",
        )

    return course_builder


def build_intended_learners_response(
    course_builder: CourseBuilder,
    learning_items: list,
) -> IntendedLearnersResponse:
    learning_objectives = []
    prerequisites = []
    learning_outcomes = []

    for item in learning_items:
        if item.item_type == LearningItemType.LEARNING_OBJECTIVE:
            learning_objectives.append(item.content)

        elif item.item_type == LearningItemType.PREREQUISITE:
            prerequisites.append(item.content)

        elif item.item_type == LearningItemType.LEARNING_OUTCOME:
            learning_outcomes.append(item.content)

    return IntendedLearnersResponse(
        course_builder_id=course_builder.id,
        learning_objectives=learning_objectives,
        prerequisites=prerequisites,
        learning_outcomes=learning_outcomes,
        current_step=course_builder.current_step,
        progress_percentage=course_builder.progress_percentage or 0,
    )


def get_intended_learners_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
) -> IntendedLearnersResponse:
    course_builder = get_owned_course_builder(
        db,
        current_user,
        course_builder_id,
    )

    learning_items = get_learning_items_by_builder_id(
        db,
        course_builder.id,
    )

    return build_intended_learners_response(
        course_builder,
        learning_items,
    )


def update_intended_learners_service(
    db: Session,
    current_user: User,
    course_builder_id: str,
    payload: IntendedLearnersUpdateRequest,
) -> IntendedLearnersResponse:
    course_builder = get_owned_course_builder(
        db,
        current_user,
        course_builder_id,
    )

    try:
        # This PATCH replaces all existing intended-learner items.
        delete_intended_learner_items(
            db,
            course_builder.id,
        )

        create_learning_items(
            db,
            course_builder.id,
            LearningItemType.LEARNING_OBJECTIVE,
            payload.learning_objectives,
        )

        create_learning_items(
            db,
            course_builder.id,
            LearningItemType.PREREQUISITE,
            payload.prerequisites,
        )

        create_learning_items(
            db,
            course_builder.id,
            LearningItemType.LEARNING_OUTCOME,
            payload.learning_outcomes,
        )

        mark_step_completed_and_update_progress(
            db,
            course_builder,
            CourseBuilderStep.INTENDED_LEARNERS,
        )

        db.commit()
        db.refresh(course_builder)

    except Exception:
        db.rollback()
        raise

    learning_items = get_learning_items_by_builder_id(
        db,
        course_builder.id,
    )

    return build_intended_learners_response(
        course_builder,
        learning_items,
    )


def create_course_builder_draft_service(
    db: Session,
    current_user: User,
) -> CourseBuilderDraftResponse:
    teacher_profile_id = get_teacher_profile_id(
        db,
        current_user,
    )

    try:
        course_builder = create_course_builder_draft(
            db,
            teacher_profile_id,
        )

        db.commit()
        db.refresh(course_builder)

    except Exception:
        db.rollback()
        raise

    return CourseBuilderDraftResponse(
        id=course_builder.id,
        status=course_builder.status.value,
        current_step=course_builder.current_step,
        progress_percentage=course_builder.progress_percentage or 0,
        is_submitted=course_builder.is_submitted,
        is_published=course_builder.is_published,
    )


def _map_course_difficulty_to_builder_level(
    difficulty: CourseDifficulty | None,
) -> CourseLevel:
    if difficulty == CourseDifficulty.INTERMEDIATE:
        return CourseLevel.INTERMEDIATE

    if difficulty == CourseDifficulty.ADVANCED:
        return CourseLevel.EXPERT

    return CourseLevel.BEGINNER


def get_or_create_builder_from_course_service(
    db: Session,
    current_user: User,
    course_id: str,
) -> CourseBuilderDraftResponse:
    teacher_profile_id = get_teacher_profile_id(
        db,
        current_user,
    )

    course = (
        db.query(Course)
        .filter(Course.id == course_id)
        .first()
    )

    if course is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        )

    if (
        course.created_by != current_user.id
        and course.instructor_teacher_profile_id != teacher_profile_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to edit this course.",
        )

    course_builder = (
        db.query(CourseBuilder)
        .filter(CourseBuilder.course_id == course.id)
        .first()
    )

    if course_builder is None:
        course_builder = CourseBuilder(
            teacher_profile_id=teacher_profile_id,
            course_id=course.id,
            course_title=course.title,
            course_description=course.description,
            category_id=course.category_id,
            thumbnail_url=course.thumbnail_url,
            level=_map_course_difficulty_to_builder_level(
                course.difficulty_level
            ),
            status=(
                CourseBuilderStatus.PUBLISHED
                if course.status == CourseStatus.PUBLISHED
                else CourseBuilderStatus.DRAFT
            ),
            current_step=CourseBuilderStep.LANDING_PAGE.value,
            progress_percentage=0,
            is_submitted=course.status == CourseStatus.PUBLISHED,
            is_published=course.status == CourseStatus.PUBLISHED,
            published_at=course.published_at,
        )
        db.add(course_builder)
        db.commit()
        db.refresh(course_builder)

    elif course_builder.teacher_profile_id != teacher_profile_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to edit this course.",
        )

    return CourseBuilderDraftResponse(
        id=course_builder.id,
        status=course_builder.status.value,
        current_step=course_builder.current_step,
        progress_percentage=course_builder.progress_percentage or 0,
        is_submitted=course_builder.is_submitted,
        is_published=course_builder.is_published,
    )
