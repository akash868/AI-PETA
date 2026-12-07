from sqlalchemy.orm import Session

from app.models.course_builder_model import CourseBuilder


def update_course_builder_captions(
    db: Session,
    course_builder: CourseBuilder,
    caption_file_url: str,
    caption_language: str,
) -> CourseBuilder:
    course_builder.caption_file_url = caption_file_url
    course_builder.caption_language = caption_language
    course_builder.auto_generate_caption = False

    db.add(course_builder)

    return course_builder