from sqlalchemy.orm import Session

from app.models.course_builder_model import CourseBuilder


def update_course_structure(
    db: Session,
    course_builder: CourseBuilder,
    update_data: dict,
) -> CourseBuilder:
    for field_name, value in update_data.items():
        setattr(course_builder, field_name, value)

    db.add(course_builder)

    return course_builder