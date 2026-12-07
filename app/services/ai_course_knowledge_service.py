from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.models.course_model import Course, CourseStatus
from app.models.coursemodule_model import CourseModule
from app.models.entitlement_model import Entitlement, EntitlementStatus
from app.models.lesson_content_model import LessonContent
from app.models.lesson_model import Lesson, LessonType
from app.services.learning_material_reader import (
    extract_pdf_pages,
    lesson_content_file_path,
)

logger = logging.getLogger(__name__)

COURSE_KNOWLEDGE_NOT_FOUND_MESSAGE = (
    "I couldn't find this information in your available learning content."
)

COURSE_CONTEXT_PATTERN = re.compile(
    r"\b("
    r"according\s+to\s+(my|the)\s+course|"
    r"my\s+course|course\s+(content|material|lesson|module|syllabus)|"
    r"lesson|module|pdf|document|notes?|study\s+material|"
    r"video|transcript|page\s+\d+|what\s+does\s+.*\s+say"
    r")\b",
    re.IGNORECASE,
)

STOP_WORDS = {
    "about",
    "according",
    "after",
    "also",
    "and",
    "are",
    "because",
    "before",
    "course",
    "does",
    "from",
    "give",
    "how",
    "into",
    "lesson",
    "module",
    "pdf",
    "say",
    "the",
    "this",
    "video",
    "was",
    "what",
    "when",
    "where",
    "which",
    "with",
    "your",
}


@dataclass(frozen=True)
class CourseKnowledgeSnippet:
    text: str
    course_id: str
    course_title: str
    source_type: str
    module_id: str | None = None
    module_name: str | None = None
    lesson_id: str | None = None
    lesson_title: str | None = None
    page_number: int | None = None
    file_name: str | None = None
    score: float = 0


@dataclass(frozen=True)
class CourseKnowledgeResult:
    has_authorized_courses: bool
    is_course_specific_question: bool
    snippets: list[CourseKnowledgeSnippet]


def retrieve_authorized_course_knowledge(
    db: Session,
    student_profile_id: str,
    question: str,
    course_id: str | None = None,
    module_id: str | None = None,
    lesson_id: str | None = None,
    limit: int = 6,
) -> CourseKnowledgeResult:
    courses = _get_authorized_courses(
        db=db,
        student_profile_id=student_profile_id,
        course_id=course_id,
    )
    has_authorized_courses = bool(courses)
    is_specific = bool(course_id or module_id or lesson_id) or bool(
        COURSE_CONTEXT_PATTERN.search(question)
    )

    candidates: list[CourseKnowledgeSnippet] = []
    for course in courses:
        if _title_mentioned(question, course.title) or _course_token_mentioned(
            question,
            course.title,
        ):
            is_specific = True

        candidates.extend(
            _course_candidates(
                course=course,
                question=question,
                module_id=module_id,
                lesson_id=lesson_id,
            )
        )

    scored = [
        snippet
        for snippet in (
            _score_snippet(snippet, question)
            for snippet in candidates
        )
        if snippet.score > 0
    ]

    if not scored and (course_id or module_id or lesson_id):
        scored = [
            _score_snippet(snippet, question, default_score=1)
            for snippet in candidates[:limit]
        ]

    scored.sort(key=lambda item: item.score, reverse=True)
    return CourseKnowledgeResult(
        has_authorized_courses=has_authorized_courses,
        is_course_specific_question=is_specific,
        snippets=scored[:limit],
    )


def build_course_knowledge_prompt(
    question: str,
    snippets: list[CourseKnowledgeSnippet],
    history: list[dict] | None = None,
) -> tuple[str, str]:
    context_blocks = []
    for index, snippet in enumerate(snippets, start=1):
        source = _format_source(snippet)
        context_blocks.append(
            f"[Source {index}: {source}]\n{snippet.text.strip()}"
        )

    history_block = ""
    if history:
        turns = "\n".join(
            f"{'Student' if turn['role'] == 'student' else 'AI Tutor'}: "
            f"{turn['message']}"
            for turn in history
        )
        history_block = f"\nConversation History:\n{turns}\n"

    context_text = "\n\n".join(context_blocks)
    prompt = (
        "Authorized learning context:\n"
        f"{context_text}\n"
        f"{history_block}\n"
        f"Student question: {question}\n"
        "AI Tutor:"
    )

    system_instruction = (
        "You are an AI Study Assistant inside an education platform.\n"
        "Answer using only the authorized learning context supplied in the "
        "prompt. Do not use outside knowledge for course-specific questions. "
        "If the answer is not present in the supplied context, say exactly "
        f'"{COURSE_KNOWLEDGE_NOT_FOUND_MESSAGE}"\n'
        "When useful source metadata exists, mention the course, module, "
        "lesson, PDF page, or video source. Never invent source names or page "
        "numbers.\n"
        "Return ONLY valid JSON using this structure:\n"
        "{\n"
        '  "answer": "<complete answer>",\n'
        '  "follow_up_questions": ["...", "...", "...", "..."]\n'
        "}"
    )
    return prompt, system_instruction


def _get_authorized_courses(
    db: Session,
    student_profile_id: str,
    course_id: str | None = None,
) -> list[Course]:
    now = datetime.utcnow()
    query = (
        db.query(Course)
        # Students can only query content of courses they have purchased.
        .join(
            Entitlement,
            Entitlement.course_id == Course.id,
        )
        .options(
            joinedload(Course.modules)
            .joinedload(CourseModule.lessons)
            .joinedload(Lesson.lesson_content)
        )
        .filter(
            Entitlement.student_id == student_profile_id,
            Entitlement.status == EntitlementStatus.ACTIVE,
            Entitlement.access_start_at <= now,
            or_(
                Entitlement.access_expires_at.is_(None),
                Entitlement.access_expires_at >= now,
            ),
            Course.is_active.is_(True),
            Course.status == CourseStatus.PUBLISHED,
        )
    )
    if course_id:
        query = query.filter(Course.id == course_id)
    return query.order_by(Course.title.asc()).all()


def _course_candidates(
    course: Course,
    question: str,
    module_id: str | None = None,
    lesson_id: str | None = None,
) -> list[CourseKnowledgeSnippet]:
    snippets: list[CourseKnowledgeSnippet] = []
    if course.description:
        snippets.extend(
            _make_text_snippets(
                text=f"{course.title}\n{course.description}",
                course=course,
                source_type="course",
            )
        )

    for module in sorted(course.modules, key=lambda item: item.display_order):
        if module_id and module.id != module_id:
            continue

        if module.description:
            snippets.extend(
                _make_text_snippets(
                    text=f"{module.module_name}\n{module.description}",
                    course=course,
                    module=module,
                    source_type="module",
                )
            )

        for lesson in sorted(module.lessons, key=lambda item: item.display_order):
            if lesson_id and lesson.id != lesson_id:
                continue
            snippets.extend(_lesson_candidates(course, module, lesson))

    return snippets


def _lesson_candidates(
    course: Course,
    module: CourseModule,
    lesson: Lesson,
) -> list[CourseKnowledgeSnippet]:
    snippets: list[CourseKnowledgeSnippet] = []
    lesson_header = f"{lesson.lesson_title}\n{lesson.lesson_description or ''}".strip()
    if lesson_header:
        snippets.extend(
            _make_text_snippets(
                text=lesson_header,
                course=course,
                module=module,
                lesson=lesson,
                source_type="lesson",
            )
        )

    content = lesson.lesson_content
    if content is None:
        return snippets

    if content.text_content:
        snippets.extend(
            _make_text_snippets(
                text=content.text_content,
                course=course,
                module=module,
                lesson=lesson,
                source_type="lesson_text",
                file_name=content.original_file_name,
            )
        )
        return snippets

    if _is_pdf_content(lesson, content) and content.content_url:
        snippets.extend(_pdf_snippets(course, module, lesson, content))
    elif lesson.lesson_type == LessonType.VIDEO:
        video_text = (
            "This lesson has a video learning resource. "
            "No processed course video transcript is available yet."
        )
        snippets.extend(
            _make_text_snippets(
                text=video_text,
                course=course,
                module=module,
                lesson=lesson,
                source_type="video",
                file_name=content.original_file_name,
            )
        )

    return snippets


def _pdf_snippets(
    course: Course,
    module: CourseModule,
    lesson: Lesson,
    content: LessonContent,
) -> list[CourseKnowledgeSnippet]:
    snippets: list[CourseKnowledgeSnippet] = []
    try:
        with lesson_content_file_path(content) as path:
            if path is None:
                return snippets
            pages = extract_pdf_pages(path)
        for page in pages:
            snippets.extend(
                _make_text_snippets(
                    text=page.text,
                    course=course,
                    module=module,
                    lesson=lesson,
                    source_type="pdf",
                    page_number=page.page_number,
                    file_name=content.original_file_name,
                )
            )
    except Exception:
        logger.exception("Could not extract PDF lesson content for lesson=%s", lesson.id)
    return snippets


def _make_text_snippets(
    text: str,
    course: Course,
    source_type: str,
    module: CourseModule | None = None,
    lesson: Lesson | None = None,
    page_number: int | None = None,
    file_name: str | None = None,
) -> list[CourseKnowledgeSnippet]:
    chunks = _chunk_text(text)
    return [
        CourseKnowledgeSnippet(
            text=chunk,
            course_id=course.id,
            course_title=course.title,
            module_id=module.id if module else None,
            module_name=module.module_name if module else None,
            lesson_id=lesson.id if lesson else None,
            lesson_title=lesson.lesson_title if lesson else None,
            source_type=source_type,
            page_number=page_number,
            file_name=file_name,
        )
        for chunk in chunks
    ]


def _chunk_text(text: str, chunk_size: int = 1200, overlap: int = 180) -> list[str]:
    normalized = re.sub(r"\s+", " ", text or "").strip()
    if not normalized:
        return []
    if len(normalized) <= chunk_size:
        return [normalized]

    chunks = []
    start = 0
    while start < len(normalized):
        end = min(start + chunk_size, len(normalized))
        chunks.append(normalized[start:end].strip())
        if end == len(normalized):
            break
        start = max(0, end - overlap)
    return [chunk for chunk in chunks if chunk]


def _score_snippet(
    snippet: CourseKnowledgeSnippet,
    question: str,
    default_score: float = 0,
) -> CourseKnowledgeSnippet:
    query_tokens = _tokens(question)
    text_tokens = _tokens(
        " ".join(
            value
            for value in [
                snippet.text,
                snippet.course_title,
                snippet.module_name,
                snippet.lesson_title,
                snippet.file_name,
            ]
            if value
        )
    )
    matches = query_tokens.intersection(text_tokens)
    score = float(len(matches)) or default_score

    lowered_question = question.lower()
    if snippet.course_title and snippet.course_title.lower() in lowered_question:
        score += 4
    if snippet.module_name and snippet.module_name.lower() in lowered_question:
        score += 3
    if snippet.lesson_title and snippet.lesson_title.lower() in lowered_question:
        score += 3

    requested_page = _requested_page(question)
    if requested_page is not None:
        if snippet.page_number == requested_page:
            score += 6
        elif snippet.source_type == "pdf":
            score -= 1

    if "pdf" in lowered_question and snippet.source_type == "pdf":
        score += 2
    if "video" in lowered_question and snippet.source_type == "video":
        score += 2

    return CourseKnowledgeSnippet(
        text=snippet.text,
        course_id=snippet.course_id,
        course_title=snippet.course_title,
        module_id=snippet.module_id,
        module_name=snippet.module_name,
        lesson_id=snippet.lesson_id,
        lesson_title=snippet.lesson_title,
        source_type=snippet.source_type,
        page_number=snippet.page_number,
        file_name=snippet.file_name,
        score=score,
    )


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-zA-Z0-9]+", text.lower())
        if len(token) >= 3 and token not in STOP_WORDS
    }


def _requested_page(question: str) -> int | None:
    match = re.search(r"\bpage\s+(\d+)\b", question, re.IGNORECASE)
    if not match:
        return None
    return int(match.group(1))


def _title_mentioned(question: str, title: str | None) -> bool:
    if not title:
        return False
    title = title.strip().lower()
    return bool(title and title in question.lower())


def _course_token_mentioned(question: str, title: str | None) -> bool:
    if "course" not in question.lower() or not title:
        return False
    return bool(_tokens(question).intersection(_tokens(title)))


def _is_pdf_content(lesson: Lesson, content: LessonContent) -> bool:
    mime_type = (content.mime_type or "").lower()
    file_name = (content.original_file_name or content.content_url or "").lower()
    return (
        lesson.lesson_type == LessonType.PDF
        or mime_type == "application/pdf"
        or file_name.endswith(".pdf")
    )


def _format_source(snippet: CourseKnowledgeSnippet) -> str:
    parts = [f"Course: {snippet.course_title}"]
    if snippet.module_name:
        parts.append(f"Module: {snippet.module_name}")
    if snippet.lesson_title:
        parts.append(f"Lesson: {snippet.lesson_title}")
    parts.append(f"Source type: {snippet.source_type}")
    if snippet.file_name:
        parts.append(f"File: {snippet.file_name}")
    if snippet.page_number is not None:
        parts.append(f"Page: {snippet.page_number}")
    return "; ".join(parts)
