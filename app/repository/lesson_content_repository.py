from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.course_model import Course
from app.models.coursemodule_model import CourseModule
from app.models.lesson_content_model import LessonContent
from app.models.lesson_model import Lesson


class LessonRepository:

    def __init__(self, db: Session):
        self.db = db

    # CREATE

    def create_lesson(self, lesson: Lesson) -> Lesson:
        self.db.add(lesson)
        self.db.flush()
        self.db.refresh(lesson)
        return lesson

    def create_lesson_content(
        self,
        lesson_content: LessonContent
    ) -> LessonContent:

        self.db.add(lesson_content)
        self.db.flush()
        self.db.refresh(lesson_content)

        return lesson_content

    # GET

    def get_lesson_by_id(
        self,
        lesson_id: str
    ) -> Optional[Lesson]:

        return (
            self.db.query(Lesson)
            .options(
                joinedload(Lesson.lesson_content),
                joinedload(Lesson.module)
            )
            .filter(
                Lesson.id == lesson_id
            )
            .first()
        )

    def get_teacher_lesson(
        self,
        lesson_id: str,
        teacher_profile_id: str
    ) -> Optional[Lesson]:

        return (
            self.db.query(Lesson)
            .join(CourseModule)
            .join(Course)
            .options(
                joinedload(Lesson.lesson_content)
            )
            .filter(
                Lesson.id == lesson_id,
                Course.instructor_teacher_profile_id == teacher_profile_id
            )
            .first()
        )

    def get_teacher_lessons(
        self,
        teacher_profile_id: str
    ) -> list[Lesson]:

        return (
            self.db.query(Lesson)
            .join(CourseModule)
            .join(Course)
            .options(
                joinedload(Lesson.lesson_content)
            )
            .filter(
                Course.instructor_teacher_profile_id == teacher_profile_id
            )
            .order_by(
                Lesson.display_order.asc()
            )
            .all()
        )

    # DUPLICATE TITLE

    def title_exists(
        self,
        module_id: str,
        lesson_title: str,
        exclude_lesson_id: Optional[str] = None
    ) -> bool:

        query = (
            self.db.query(Lesson)
            .filter(
                Lesson.module_id == module_id,
                func.lower(Lesson.lesson_title)
                == lesson_title.lower()
            )
        )

        if exclude_lesson_id:
            query = query.filter(
                Lesson.id != exclude_lesson_id
            )

        return self.db.query(query.exists()).scalar()

    def get_lesson_in_module(
        self,
        lesson_id: str,
        module_id: str,
    ) -> Optional[Lesson]:
        """Return the lesson if it exists inside the given module, else None."""
        return (
            self.db.query(Lesson)
            .options(joinedload(Lesson.lesson_content))
            .filter(
                Lesson.id == lesson_id,
                Lesson.module_id == module_id,
            )
            .first()
        )

    # DISPLAY ORDER
    
    def get_next_display_order(
        self,
        module_id: str
    ) -> int:

        max_order = (
            self.db.query(
                func.max(Lesson.display_order)
            )
            .filter(
                Lesson.module_id == module_id
            )
            .scalar()
        )

        if max_order is None:
            return 1

        return max_order + 1

    # UPDATE

    def update_lesson(
        self,
        lesson: Lesson
    ) -> Lesson:

        self.db.add(lesson)
        self.db.flush()
        self.db.refresh(lesson)

        return lesson

    def update_lesson_content(
        self,
        lesson_content: LessonContent
    ) -> LessonContent:

        self.db.add(lesson_content)
        self.db.flush()
        self.db.refresh(lesson_content)

        return lesson_content

    # DELETE

    def delete_lesson_content(
        self,
        lesson_content: LessonContent
    ) -> None:

        self.db.delete(lesson_content)

    def delete_lesson(
        self,
        lesson: Lesson
    ) -> None:

        self.db.delete(lesson)

    # MODULE VALIDATION

    def module_exists(
        self,
        module_id: str,
        teacher_profile_id: str
    ) -> bool:

        module = (
            self.db.query(CourseModule)
            .join(Course)
            .filter(
                CourseModule.id == module_id,
                Course.instructor_teacher_profile_id == teacher_profile_id
            )
            .first()
        )

        return module is not None

    # COMMIT / ROLLBACK

    def commit(self):
        self.db.commit()

    def rollback(self):
        self.db.rollback()