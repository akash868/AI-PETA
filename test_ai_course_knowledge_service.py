from app.models.course_model import Course, CourseDifficulty, CourseStatus
from app.models.coursemodule_model import CourseModule
from app.models.lesson_content_model import LessonContent
from app.models.lesson_model import Lesson, LessonType
from app.services import ai_course_knowledge_service as service
from app.services.learning_material_reader import ExtractedPage


def _course_with_text_content() -> Course:
    course = Course(
        id="course-1",
        created_by="user-1",
        category_id="category-1",
        title="Python Fundamentals",
        description="Learn Python basics, data types, and variables.",
        difficulty_level=CourseDifficulty.BEGINNER,
        status=CourseStatus.PUBLISHED,
        is_active=True,
    )
    module = CourseModule(
        id="module-1",
        course_id="course-1",
        module_name="Python Basics",
        description="Core syntax and variables.",
        display_order=1,
    )
    lesson = Lesson(
        id="lesson-1",
        module_id="module-1",
        lesson_title="Variables",
        lesson_description="Variables store reusable values in Python.",
        lesson_type=LessonType.TEXT,
        duration_seconds=0,
        display_order=1,
        is_preview=False,
    )
    lesson.lesson_content = LessonContent(
        id="content-1",
        lesson_id="lesson-1",
        text_content=(
            "Python variables are names that refer to values. "
            "They make programs easier to read and reuse."
        ),
    )
    module.lessons = [lesson]
    course.modules = [module]
    return course


def test_retrieves_snippets_from_authorized_course(monkeypatch):
    monkeypatch.setattr(
        service,
        "_get_authorized_courses",
        lambda **_: [_course_with_text_content()],
    )

    result = service.retrieve_authorized_course_knowledge(
        db=None,
        student_profile_id="student-1",
        question="According to my Python course, what are variables?",
    )

    assert result.has_authorized_courses is True
    assert result.is_course_specific_question is True
    assert result.snippets
    assert result.snippets[0].course_id == "course-1"
    assert "variables" in result.snippets[0].text.lower()


def test_course_specific_question_without_access_fails_closed(monkeypatch):
    monkeypatch.setattr(
        service,
        "_get_authorized_courses",
        lambda **_: [],
    )

    result = service.retrieve_authorized_course_knowledge(
        db=None,
        student_profile_id="student-1",
        question="Explain the course syllabus.",
    )

    assert result.has_authorized_courses is False
    assert result.is_course_specific_question is True
    assert result.snippets == []


def test_prompt_requires_authorized_context_only():
    snippet = service.CourseKnowledgeSnippet(
        text="Decorators wrap a Python function with extra behavior.",
        course_id="course-1",
        course_title="Python Fundamentals",
        source_type="lesson_text",
    )

    _, system_instruction = service.build_course_knowledge_prompt(
        question="What are decorators?",
        snippets=[snippet],
    )

    assert "only the authorized learning context" in system_instruction
    assert "Do not use outside knowledge" in system_instruction
    assert service.COURSE_KNOWLEDGE_NOT_FOUND_MESSAGE in system_instruction


def test_extracts_pdf_text_from_lesson_content(monkeypatch):
    course = _course_with_text_content()
    module = course.modules[0]
    lesson = module.lessons[0]
    lesson.lesson_type = LessonType.PDF
    lesson.lesson_content = LessonContent(
        id="content-1",
        lesson_id="lesson-1",
        content_url="s3://bucket/lessons/lesson-1/documents/notes.pdf",
        original_file_name="notes.pdf",
        mime_type="application/pdf",
    )

    class _FakeLessonContentPath:
        def __enter__(self):
            return "downloaded.pdf"

        def __exit__(self, *_):
            return None

    monkeypatch.setattr(
        service,
        "lesson_content_file_path",
        lambda _: _FakeLessonContentPath(),
    )
    monkeypatch.setattr(
        service,
        "extract_pdf_pages",
        lambda _: [ExtractedPage(page_number=2, text="Supervised learning uses labeled data.")],
    )

    snippets = service._lesson_candidates(course, module, lesson)

    assert snippets
    pdf_snippets = [snippet for snippet in snippets if snippet.source_type == "pdf"]
    assert pdf_snippets
    assert pdf_snippets[0].page_number == 2
    assert pdf_snippets[0].file_name == "notes.pdf"
