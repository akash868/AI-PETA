import logging
import re
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.ai_conversation_model import AIConversation
from app.models.ai_message_model import AIMessage, MessageSender
from app.models.course_model import Course
from app.models.lesson_model import Lesson
from app.repository.student_course_access_repository import (
    get_assigned_course_summaries,
    get_assigned_courses_by_student_id,
    get_completed_lesson_ids,
    get_ordered_lessons_by_course_id,
    save_course_progress,
)
from app.models.student_interest_subjects import StudentInterestSubject
from app.models.subject_model import Subject
from app.schemas.ai_tutor_schema import AskTutorRequest,ConversationListItem 
from app.services.student_video_service import (
    answer_question_from_video,
    get_student_video_status,
)
from app.services.ai_course_knowledge_service import (
    COURSE_KNOWLEDGE_NOT_FOUND_MESSAGE,
    build_course_knowledge_prompt,
    retrieve_authorized_course_knowledge,
)
from app.services.gemini_service import (
    GeminiServiceError,
    build_context_prompt,
    build_system_instruction,
    check_answer_relevance,
    check_topic_relevance,
    generate_tutor_reply,
)

logger = logging.getLogger(__name__)

MAX_HISTORY_TURNS = 10  

NO_INTERESTS_MESSAGE = (
    "Please select at least one learning interest to start asking "
    "questions."
)

SCOPE_REDIRECT_MESSAGE = (
    "Your Learning Interests:\n\n{interests}\n\n"
    "Your Enrolled Courses:\n\n{courses}\n\n"
    "Please ask questions related to the topics or courses listed above."
    
)

COURSE_LIST_FOLLOW_UPS = [
    "What lesson should I take next?",
    "Which course has the most progress?",
    "Show my incomplete courses",
    "How can I plan today's study?",
]

NEXT_LESSON_FOLLOW_UPS = [
    "Show my enrolled courses",
    "Which course should I focus on?",
    "How do I finish this lesson?",
    "What should I study after that?",
]

COURSE_LIST_PATTERN = re.compile(
    r"\b("
    r"courses?\s+(am\s+i\s+)?(enrolled|assigned|taking|registered)\s+in|"
    r"(my|enrolled|assigned|registered)\s+courses?|"
    r"what\s+courses?\s+(do\s+i\s+have|am\s+i\s+enrolled\s+in)"
    r")\b",
    re.IGNORECASE,
)

NEXT_LESSON_PATTERN = re.compile(
    r"\b("
    r"what\s+lesson\s+should\s+i\s+(take|start|continue)\s+next|"
    r"(next|upcoming)\s+lesson|"
    r"lesson\s+.*\bnext\b|"
    r"continue\s+learning"
    r")\b",
    re.IGNORECASE,
)

LEARNING_INTEREST_PATTERN = re.compile(
    r"\b("
    r"(my|what\s+are\s+my|show\s+my|list\s+my)\s+learning\s+interests?|"
    r"(my|what\s+are\s+my|show\s+my|list\s+my)\s+interests?|"
    r"learning\s+interests?\s+(do\s+i\s+have|selected|chosen)"
    r")\b",
    re.IGNORECASE,
)


def _get_or_create_conversation(
    db: Session,
    student_profile_id: str,
    payload: AskTutorRequest,
) -> AIConversation:

    if payload.conversation_id:
        conversation = (
            db.query(AIConversation)
            .filter(
                AIConversation.id == payload.conversation_id,
                AIConversation.student_profile_id == student_profile_id,
            )
            .first()
        )
        if not conversation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
        return conversation

   
    conversation = AIConversation(
        student_profile_id=student_profile_id,
        title=payload.question[:255],
        is_active=True,
        video_upload_id=payload.video_id,
    )
    db.add(conversation)
    db.flush() 
    return conversation


def _get_recent_history(db: Session, conversation_id: str) -> list[dict]:
    recent = (
        db.query(AIMessage)
        .filter(AIMessage.conversation_id == conversation_id)
        .order_by(AIMessage.sequence_number.desc())
        .limit(MAX_HISTORY_TURNS)
        .all()
    )
    recent = list(reversed(recent))
    return [
        {
            "role": "student" if m.sender_type == MessageSender.STUDENT else "ai",
            "message": m.message,
        }
        for m in recent
    ]


def _next_sequence_number(db: Session, conversation_id: str) -> int:
    last = (
        db.query(AIMessage.sequence_number)
        .filter(AIMessage.conversation_id == conversation_id)
        .order_by(AIMessage.sequence_number.desc())
        .first()
    )
    return (last[0] if last else 0) + 1


def _get_selected_subject_names(db: Session, student_profile_id: str) -> set[str]:
  
    rows = (
        db.query(Subject.name)
        .join(
            StudentInterestSubject,
            StudentInterestSubject.subject_id == Subject.id,
        )
        .filter(StudentInterestSubject.student_profile_id == student_profile_id)
        .all()
    )
    return {name for (name,) in rows if name}


def _check_learning_interest_scope(
    db: Session,
    student_profile_id: str,
    question: str,
    history: list[dict],
) -> tuple[str, set[str]]:
    
    selected_subjects = _get_selected_subject_names(db, student_profile_id)

    if not selected_subjects:
        return "no_interests", selected_subjects

    if check_topic_relevance(question, selected_subjects, history=history):
        return "ok", selected_subjects

    return "out_of_scope", selected_subjects


def _course_progress_rows(db: Session, student_profile_id: str) -> list[dict]:
    courses = get_assigned_courses_by_student_id(db, student_profile_id)
    rows: list[dict] = []

    for course in courses:
        ordered_lessons = get_ordered_lessons_by_course_id(db, course.id)
        completed_lesson_ids = get_completed_lesson_ids(
            db,
            student_profile_id,
            course.id,
        )
        progress = save_course_progress(
            db,
            student_profile_id,
            course.id,
            ordered_lessons,
            completed_lesson_ids,
        )
        next_lesson = next(
            (
                lesson
                for lesson in ordered_lessons
                if lesson.id == progress.next_lesson_id
            ),
            None,
        )

        rows.append(
            {
                "course": course,
                "progress": progress,
                "next_lesson": next_lesson,
            }
        )

    return rows


def _format_course_list_reply(rows: list[dict]) -> str:
    if not rows:
        return "You are not enrolled in any published courses yet."

    lines = ["You are enrolled in:"]
    for index, row in enumerate(rows, start=1):
        lines.append(
            f"{index}. {row['title']} - {row['progress_percentage']}% "
            f"complete ({row['completed_lessons']}/"
            f"{row['total_lessons']} lessons)"
        )

    return "\n\n".join([lines[0], "\n".join(lines[1:])])


def _format_next_lesson_reply(rows: list[dict]) -> str:
    if not rows:
        return "You are not enrolled in any published courses yet."

    next_rows = [row for row in rows if row["next_lesson"] is not None]
    if not next_rows:
        return "You have completed all available lessons in your enrolled courses."

    lines = ["Your next lesson to take:"]
    for index, row in enumerate(next_rows[:3], start=1):
        course = row["course"]
        progress = row["progress"]
        lesson = row["next_lesson"]
        lines.append(
            f"{index}. {lesson.lesson_title} in {course.title} "
            f"({progress.progress_percentage}% complete)"
        )

    return "\n\n".join([lines[0], "\n".join(lines[1:])])


def _format_learning_interests_reply(selected_subjects: set[str]) -> str:
    if not selected_subjects:
        return "You have not selected any learning interests yet."

    interests = "\n".join(
        f"{index}. {subject}"
        for index, subject in enumerate(sorted(selected_subjects), start=1)
    )
    return f"Your learning interests are:\n\n{interests}"


def _format_scope_redirect_reply(
    db: Session,
    student_profile_id: str,
    selected_subjects: set[str],
) -> str:
    interests_display = "\n".join(
        f"{index}. {subject}"
        for index, subject in enumerate(sorted(selected_subjects), start=1)
    )
    courses = get_assigned_course_summaries(db, student_profile_id)

    if courses:
        courses_display = "\n".join(
            f"{index}. {course['title']} - "
            f"{course['progress_percentage']}% complete "
            f"({course['completed_lessons']}/{course['total_lessons']} lessons)"
            for index, course in enumerate(courses, start=1)
        )
    else:
        courses_display = "No enrolled courses found."

    return SCOPE_REDIRECT_MESSAGE.format(
        interests=interests_display,
        courses=courses_display,
    )


def _get_direct_student_reply(
    db: Session,
    student_profile_id: str,
    question: str,
) -> tuple[str, list[str]] | None:
    if LEARNING_INTEREST_PATTERN.search(question):
        return (
            _format_learning_interests_reply(
                _get_selected_subject_names(db, student_profile_id)
            ),
            [
                "What should I study next?",
                "Which course matches my interests?",
                "Explain a topic from my interests",
                "Show my enrolled courses",
            ],
        )

    if COURSE_LIST_PATTERN.search(question):
        return (
            _format_course_list_reply(
                get_assigned_course_summaries(db, student_profile_id)
            ),
            COURSE_LIST_FOLLOW_UPS,
        )

    if NEXT_LESSON_PATTERN.search(question):
        return (
            _format_next_lesson_reply(
                _course_progress_rows(db, student_profile_id)
            ),
            NEXT_LESSON_FOLLOW_UPS,
        )

    return None


def ask_tutor(
    db: Session,
    student_profile_id: str,
    payload: AskTutorRequest,
) -> tuple[AIConversation, AIMessage, AIMessage, list[str]]:
    
    conversation = _get_or_create_conversation(db, student_profile_id, payload)

    history = _get_recent_history(db, conversation.id)

   
    effective_question = payload.question

    if (
        payload.video_id
        and conversation.video_upload_id
        and payload.video_id != conversation.video_upload_id
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This conversation is already associated with another video.",
        )

    active_video_id = payload.video_id or conversation.video_upload_id
    if active_video_id:
        get_student_video_status(db, student_profile_id, active_video_id)
        if conversation.video_upload_id is None:
            conversation.video_upload_id = active_video_id


    student_seq = _next_sequence_number(db, conversation.id)
    student_message = AIMessage(
        conversation_id=conversation.id,
        sender_type=MessageSender.STUDENT,
        message=payload.question,
        sequence_number=student_seq,
    )
    db.add(student_message)
    db.flush()

   
    direct_reply = None
    if not active_video_id:
        direct_reply = _get_direct_student_reply(
            db,
            student_profile_id,
            effective_question,
        )

    if direct_reply:
        reply_text, follow_up_questions = direct_reply
        token_count = None
        response_time_ms = None
    elif active_video_id:
        (
            reply_text,
            follow_up_questions,
            token_count,
            response_time_ms,
        ) = answer_question_from_video(
            db=db,
            student_profile_id=student_profile_id,
            video_id=active_video_id,
            question=effective_question,
            history=history,
        )
    else:
        course_knowledge = retrieve_authorized_course_knowledge(
            db=db,
            student_profile_id=student_profile_id,
            question=effective_question,
            course_id=payload.course_id,
            module_id=payload.module_id,
            lesson_id=payload.lesson_id,
        )

        if course_knowledge.is_course_specific_question and course_knowledge.snippets:
            prompt, system_instruction = build_course_knowledge_prompt(
                question=effective_question,
                snippets=course_knowledge.snippets,
                history=history,
            )
            try:
                response_data, token_count, response_time_ms = generate_tutor_reply(
                    prompt,
                    system_instruction,
                    "application/json",
                )
            except GeminiServiceError as exc:
                logger.warning("Course-aware AI Tutor generation failed: %s", exc)
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Unable to generate a course answer right now.",
                ) from exc

            reply_text = (
                response_data.get("answer")
                or COURSE_KNOWLEDGE_NOT_FOUND_MESSAGE
            )
            follow_up_questions = response_data.get("follow_up_questions", [])
            if not isinstance(follow_up_questions, list):
                follow_up_questions = []
            follow_up_questions = follow_up_questions[:4]
        elif course_knowledge.is_course_specific_question:
            reply_text = COURSE_KNOWLEDGE_NOT_FOUND_MESSAGE
            follow_up_questions = []
            token_count = None
            response_time_ms = None
        else:
            scope_status, selected_subjects = _check_learning_interest_scope(
                db, student_profile_id, effective_question, history=history
            )

            if scope_status == "no_interests":
                reply_text = NO_INTERESTS_MESSAGE
                follow_up_questions = []
                token_count = None
                response_time_ms = None
            elif scope_status == "out_of_scope":
                reply_text = _format_scope_redirect_reply(
                    db,
                    student_profile_id,
                    selected_subjects,
                )
                follow_up_questions = []
                token_count = None
                response_time_ms = None
            else:
                course = (
                    db.query(Course).filter(Course.id == payload.course_id).first()
                    if payload.course_id
                    else None
                )
                lesson = (
                    db.query(Lesson).filter(Lesson.id == payload.lesson_id).first()
                    if payload.lesson_id
                    else None
                )

                prompt = build_context_prompt(
                    question=effective_question,
                    course_title=getattr(course, "title", None),
                    lesson_title=getattr(lesson, "title", None),
                    history=history,
                )

                system_instruction = build_system_instruction(
                    effective_question,
                    has_history=bool(history),
                )
                response_mime_type = "application/json"

                try:
                    response_data, token_count, response_time_ms = generate_tutor_reply(
                        prompt,
                        system_instruction,
                        response_mime_type,
                    )

                    reply_text = response_data["answer"]

                    follow_up_questions = response_data.get(
                        "follow_up_questions",
                        []
                    )

               
                    if not check_answer_relevance(reply_text, selected_subjects):
                        logger.warning(
                            "Generated answer failed the answer-relevance "
                            "double-check for conversation=%s; falling back to "
                            "scope redirect instead of sending it.",
                            conversation.id,
                        )
                        reply_text = _format_scope_redirect_reply(
                            db,
                            student_profile_id,
                            selected_subjects,
                        )
                        follow_up_questions = []
                        token_count = None
                        response_time_ms = None
                except GeminiServiceError as exc:
                    logger.warning("AI Tutor could not generate a response: %s", exc)
                    reply_text = _format_scope_redirect_reply(
                        db,
                        student_profile_id,
                        selected_subjects,
                    )
                    follow_up_questions = []
                    token_count = None
                    response_time_ms = None

    ai_message = AIMessage(
        conversation_id=conversation.id,
        sender_type=MessageSender.AI,
        message=reply_text,
        sequence_number=student_seq + 1,
        token_count=token_count,
        response_time_ms=response_time_ms,
    )
    db.add(ai_message)

    conversation.last_message_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(conversation)
    db.refresh(student_message)
    db.refresh(ai_message)

    logger.info(
        "AI Tutor interaction logged: conversation=%s student_profile=%s",
        conversation.id,
        student_profile_id,
    )

    return conversation, student_message, ai_message, follow_up_questions


def get_conversation_history(
    db: Session,
    student_profile_id: str,
    conversation_id: str,
) -> tuple[AIConversation, list[AIMessage]]:
    conversation = (
        db.query(AIConversation)
        .filter(
            AIConversation.id == conversation_id,
            AIConversation.student_profile_id == student_profile_id,
        )
        .first()
    )
    if not conversation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )

    messages = (
        db.query(AIMessage)
        .filter(AIMessage.conversation_id == conversation_id)
        .order_by(AIMessage.sequence_number.asc())
        .all()
    )
    return conversation, messages

def delete_conversation(
    db: Session,
    student_profile_id: str,
    conversation_id: str,
) -> None:
   
    conversation = (
        db.query(AIConversation)
        .filter(
            AIConversation.id == conversation_id,
            AIConversation.student_profile_id == student_profile_id,
        )
        .first()
    )
    if not conversation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
 
    db.delete(conversation)
    db.commit()

def list_conversations(

    db: Session,

    student_profile_id: str,

):
 
    conversations = (

        db.query(AIConversation)

        .filter(

            AIConversation.student_profile_id == student_profile_id

        )

        .order_by(

            AIConversation.last_message_at.desc()

        )

        .all()

    )
 
    # Each conversation's latest AI reply in one query, instead of one
    # query per conversation.
    latest_ai_by_conversation = {}

    if conversations:
        latest = (
            db.query(
                AIMessage.conversation_id,
                func.max(AIMessage.sequence_number).label("sequence_number"),
            )
            .filter(
                AIMessage.conversation_id.in_([c.id for c in conversations]),
                AIMessage.sender_type == MessageSender.AI,
            )
            .group_by(AIMessage.conversation_id)
            .subquery()
        )

        for message in (
            db.query(AIMessage)
            .join(
                latest,
                (AIMessage.conversation_id == latest.c.conversation_id)
                & (AIMessage.sequence_number == latest.c.sequence_number),
            )
            .filter(AIMessage.sender_type == MessageSender.AI)
        ):
            latest_ai_by_conversation.setdefault(message.conversation_id, message)

    result = []

    for conversation in conversations:

        last_ai_message = latest_ai_by_conversation.get(conversation.id)

        result.append(
 
            ConversationListItem(
 
                id=conversation.id,
 
                title=conversation.title,

                subject_id=None,
 
                course_id=None,

                video_upload_id=conversation.video_upload_id,
 
                last_message_at=conversation.last_message_at,
 
                ai_message=last_ai_message,
 
            )
 
        )
 
    return result
