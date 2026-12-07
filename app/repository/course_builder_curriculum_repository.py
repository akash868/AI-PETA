from sqlalchemy.orm import Session

from app.models.course_builder_model import CourseBuilder
from app.models.course_builder_section_model import CourseBuilderSection
from app.models.course_builder_lecture_model import CourseBuilderLecture
from app.models.course_builder_lecture_content_model import CourseBuilderLectureContent


def get_course_builder_by_id(course_builder_id: str,db: Session):
    return (
        db.query(CourseBuilder).filter(CourseBuilder.id == course_builder_id).first())

def section_title_exists(section_title: str,course_builder_id: str,db: Session):
    return (
        db.query(CourseBuilderSection).filter(CourseBuilderSection.course_builder_id == course_builder_id,
         CourseBuilderSection.section_title == section_title).first())

def get_last_section(course_builder_id: str,db: Session):
    return (
        db.query(CourseBuilderSection).filter(CourseBuilderSection.course_builder_id == course_builder_id).order_by(CourseBuilderSection.display_order.desc()).first()
        )

def get_section_by_id(section_id: str,db: Session):
    return (
        db.query(CourseBuilderSection).filter(CourseBuilderSection.id == section_id).first()
        )

def section_title_exists_for_update(section_title: str,course_builder_id: str,section_id: str,db: Session):
    return (
        db.query(CourseBuilderSection).filter(CourseBuilderSection.course_builder_id == course_builder_id,
        CourseBuilderSection.section_title == section_title,
        CourseBuilderSection.id != section_id).first()
        )

def reorder_sections_after_delete(course_builder_id: str,deleted_order: int,db: Session,):
    (
        db.query(CourseBuilderSection)
        .filter(
            CourseBuilderSection.course_builder_id == course_builder_id,
            CourseBuilderSection.display_order > deleted_order,
        )
        .update(
            {
                CourseBuilderSection.display_order:
                CourseBuilderSection.display_order - 1
            },
            synchronize_session=False,
        )
    )

def get_last_lecture(section_id: str,db: Session):
    return (
        db.query(CourseBuilderLecture).filter(CourseBuilderLecture.section_id == section_id).order_by(CourseBuilderLecture.display_order.desc()).first()
    )

def lecture_title_exists(section_id: str,lecture_title: str,db: Session):
    return (
        db.query(CourseBuilderLecture).filter(CourseBuilderLecture.section_id == section_id,CourseBuilderLecture.lecture_title == lecture_title).first()
    )

def get_lecture_by_id(lecture_id: str,db: Session):
    return (db.query(CourseBuilderLecture).filter(CourseBuilderLecture.id == lecture_id).first()
    )

def lecture_title_exists_for_update(section_id: str,lecture_title: str,lecture_id: str,db: Session):
    return (
        db.query(CourseBuilderLecture).filter(CourseBuilderLecture.section_id == section_id,CourseBuilderLecture.lecture_title == lecture_title,CourseBuilderLecture.id != lecture_id).first()
    )

def reorder_lectures_after_delete(section_id: str,deleted_order: int,db: Session,):
    (
        db.query(CourseBuilderLecture)
        .filter(
            CourseBuilderLecture.section_id == section_id,
            CourseBuilderLecture.display_order > deleted_order,
        )
        .update(
            {
                CourseBuilderLecture.display_order:
                CourseBuilderLecture.display_order - 1
            },
            synchronize_session=False,
        )
    )

def get_lecture_content_by_lecture_id(lecture_id: str,db: Session):
    return (
        db.query(CourseBuilderLectureContent)
        .filter(CourseBuilderLectureContent.lecture_id == lecture_id)
        .first()
    )