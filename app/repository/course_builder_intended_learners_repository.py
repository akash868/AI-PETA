from sqlalchemy.orm import Session

from app.core.enums import (
    CourseBuilderStatus,
    CourseBuilderStep,
    LearningItemType,
)
from app.models.course_builder_learning_item_model import (
    CourseBuilderLearningItem,
)
from app.models.course_builder_model import CourseBuilder
from app.models.teacher_profile_model import TeacherProfile


def get_teacher_profile_by_user_id(
    db: Session,
    user_id: str,
) -> TeacherProfile | None:
    return (
        db.query(TeacherProfile)
        .filter(TeacherProfile.user_id == user_id)
        .first()
    )


def get_course_builder_by_id_and_teacher_id(
    db: Session,
    course_builder_id: str,
    teacher_profile_id: str,
) -> CourseBuilder | None:
    return (
        db.query(CourseBuilder)
        .filter(
            CourseBuilder.id == course_builder_id,
            CourseBuilder.teacher_profile_id == teacher_profile_id,
        )
        .first()
    )


def get_learning_items_by_builder_id(
    db: Session,
    course_builder_id: str,
) -> list[CourseBuilderLearningItem]:
    return (
        db.query(CourseBuilderLearningItem)
        .filter(
            CourseBuilderLearningItem.course_builder_id
            == course_builder_id
        )
        .order_by(
            CourseBuilderLearningItem.item_type.asc(),
            CourseBuilderLearningItem.display_order.asc(),
        )
        .all()
    )


def delete_intended_learner_items(
    db: Session,
    course_builder_id: str,
) -> None:
    intended_learner_types = [
        LearningItemType.LEARNING_OBJECTIVE,
        LearningItemType.PREREQUISITE,
        LearningItemType.LEARNING_OUTCOME,
    ]

    (
        db.query(CourseBuilderLearningItem)
        .filter(
            CourseBuilderLearningItem.course_builder_id
            == course_builder_id,
            CourseBuilderLearningItem.item_type.in_(
                intended_learner_types
            ),
        )
        .delete(synchronize_session=False)
    )


def create_learning_items(
    db: Session,
    course_builder_id: str,
    item_type: LearningItemType,
    contents: list[str],
) -> list[CourseBuilderLearningItem]:
    learning_items = []

    for index, content in enumerate(contents, start=1):
        learning_item = CourseBuilderLearningItem(
            course_builder_id=course_builder_id,
            item_type=item_type,
            content=content,
            display_order=index,
        )

        db.add(learning_item)
        learning_items.append(learning_item)

    return learning_items


def create_course_builder_draft(
    db: Session,
    teacher_profile_id: str,
) -> CourseBuilder:
    course_builder = CourseBuilder(
        teacher_profile_id=teacher_profile_id,
        course_id=None,
        status=CourseBuilderStatus.DRAFT,
        current_step=CourseBuilderStep.INTENDED_LEARNERS.value,
        progress_percentage=0,
        is_submitted=False,
        is_published=False,
    )

    db.add(course_builder)

    return course_builder