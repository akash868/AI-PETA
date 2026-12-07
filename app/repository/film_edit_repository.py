from sqlalchemy.orm import Session
from app.models.course_builder_model import CourseBuilder


class FilmEditRepository:
    """
    Repository for Film & Edit operations related to CourseBuilder.
    """

    @staticmethod
    def get_course_builder(db: Session, course_builder_id: str) -> CourseBuilder | None:
        """
        Retrieves the CourseBuilder by its own primary key (course_builder_id).
        """
        return db.query(CourseBuilder).filter(CourseBuilder.id == course_builder_id).first()

    @staticmethod
    def update_film_edit(
        db: Session, 
        course_builder: CourseBuilder, 
        update_data: dict
    ) -> CourseBuilder:
        """
        Updates the CourseBuilder with the given data.
        """
        for key, value in update_data.items():
            setattr(course_builder, key, value)
        
        db.commit()
        db.refresh(course_builder)
        return course_builder
