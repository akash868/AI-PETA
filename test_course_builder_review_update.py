"""Self-check for update_course_builder_review_service: the create/update/delete
branching and the cross-builder id scoping. Run: python test_course_builder_review_update.py"""

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine

from app.schemas import course_schema

# This test arrived in 7b34e5db, but update_course_builder_review_service and
# its schemas were never committed on any branch. Skip instead of breaking
# collection for the whole suite; it runs again once the feature lands.
if not hasattr(course_schema, "CourseBuilderReviewUpdateRequest"):
    pytest.skip("course builder review update is not implemented yet", allow_module_level=True)
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.core.enums import LectureContentType
from app.models.course_builder_model import CourseBuilder
from app.models.course_builder_lecture_model import CourseBuilderLecture
from app.models.course_builder_section_model import CourseBuilderSection
from app.models.course_category_model import CourseCategory
from app.schemas.course_schema import (
    CourseBuilderReviewLessonUpdate,
    CourseBuilderReviewUpdateRequest,
)
from app.services import course_service


def _seed(db, builder_id, section_id, lecture_id):
    db.add(
        CourseBuilder(
            id=builder_id,
            teacher_profile_id="tp-1",
            course_title="Old",
            category_id="cat-1",
        )
    )
    db.add(
        CourseBuilderSection(
            id=section_id,
            course_builder_id=builder_id,
            section_title="Module 1",
            display_order=1,
        )
    )
    db.add(
        CourseBuilderLecture(
            id=lecture_id,
            section_id=section_id,
            lecture_title="Old lesson",
            lecture_type=LectureContentType.VIDEO,
            display_order=1,
        )
    )


def main():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()

    db.add(CourseCategory(id="cat-1", name="Maths"))
    db.add(CourseCategory(id="cat-2", name="Science"))
    _seed(db, "b1", "s1", "l1")
    _seed(db, "b2", "s2", "l2")  # a second builder, to prove ids are scoped
    db.commit()

    admin = object()
    # Access control is covered by _ensure_course_builder_access elsewhere; this
    # check is about the save logic, so admit everyone.
    course_service._ensure_course_builder_access = lambda *a, **k: None

    def save(**kwargs):
        payload = CourseBuilderReviewUpdateRequest(
            title="New title",
            description="New description",
            category_id="cat-2",
            **kwargs,
        )
        return course_service.update_course_builder_review_service(
            db, admin, "b1", payload
        )

    # Update an existing lesson + the course fields, and add a brand new lesson.
    result = save(
        lessons=[
            CourseBuilderReviewLessonUpdate(
                id="l1", section_id="s1", lesson_title="Renamed", display_order=1
            ),
            CourseBuilderReviewLessonUpdate(
                id=None, section_id="s1", lesson_title="Added", display_order=2
            ),
        ]
    )
    assert result.title == "New title", result.title
    assert result.category_id == "cat-2", result.category_id
    titles = [lesson.lesson_title for lesson in result.modules[0].lessons]
    assert titles == ["Renamed", "Added"], titles

    # A lesson id from another builder must be rejected, not silently edited.
    try:
        save(
            lessons=[
                CourseBuilderReviewLessonUpdate(
                    id="l2", section_id="s1", lesson_title="Hijack", display_order=1
                )
            ]
        )
        raise AssertionError("cross-builder lesson id was accepted")
    except HTTPException as exc:
        assert exc.status_code == 404, exc.status_code
    db.rollback()

    # Likewise a section id from another builder.
    try:
        save(
            lessons=[
                CourseBuilderReviewLessonUpdate(
                    id=None, section_id="s2", lesson_title="Hijack", display_order=1
                )
            ]
        )
        raise AssertionError("cross-builder section id was accepted")
    except HTTPException as exc:
        assert exc.status_code == 404, exc.status_code
    db.rollback()

    # An unknown category is rejected before anything is written.
    try:
        course_service.update_course_builder_review_service(
            db,
            admin,
            "b1",
            CourseBuilderReviewUpdateRequest(
                title="t", description="d", category_id="nope"
            ),
        )
        raise AssertionError("unknown category was accepted")
    except HTTPException as exc:
        assert exc.status_code == 400, exc.status_code
    db.rollback()

    # Deleting drops the lesson and leaves the other builder untouched.
    result = save(deleted_lesson_ids=["l1"])
    remaining = [lesson.lesson_title for lesson in result.modules[0].lessons]
    assert remaining == ["Added"], remaining
    assert db.get(CourseBuilderLecture, "l2") is not None, "other builder was touched"

    print("OK")


if __name__ == "__main__":
    main()
