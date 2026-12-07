from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_student
from app.models.user_model import User
from app.schemas.learning_path_schema import (
    LearningPathResponse,
    LessonContentSchema,
    MarkLessonCompleteRequest,
    MarkLessonCompleteResponse,
    ModuleLessonsResponse,
    TopicModulesResponse,
)
from app.services import learning_path_service

router = APIRouter(prefix="/learning-path", tags=["Learning Path"])


@router.get("/", response_model=LearningPathResponse)
def get_my_learning_path(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):

    return learning_path_service.get_personalized_learning_path(
        db=db, student_id=current_user.student_profile.id
    )


@router.get("/topics/{topic_id}/modules", response_model=TopicModulesResponse)
def get_topic_modules(
    topic_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):

    return learning_path_service.get_topic_modules(
        db=db,
        topic_id=topic_id,
        student_profile_id=current_user.student_profile.id,
    )


@router.get("/lessons/{lesson_id}", response_model=LessonContentSchema)
def get_lesson_content(
    lesson_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):

    return learning_path_service.get_lesson_content(db=db, lesson_id=lesson_id)


@router.get("/modules/{module_id}/lessons", response_model=ModuleLessonsResponse)
def get_module_lessons(
    module_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):

    return learning_path_service.get_lessons_by_module(
        db=db,
        module_id=module_id,
        student_profile_id=current_user.student_profile.id,
    )


@router.post(
    "/modules/{module_id}/lessons/{lesson_id}/complete",
    response_model=MarkLessonCompleteResponse,
)
def complete_lesson(
    module_id: str,
    lesson_id: str,
    payload: MarkLessonCompleteRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):

    payload = payload or MarkLessonCompleteRequest()
    return learning_path_service.mark_lesson_complete(
        db=db,
        module_id=module_id,
        lesson_id=lesson_id,
        student_profile_id=current_user.student_profile.id,
        watch_percentage=payload.watch_percentage,
        time_spent_seconds=payload.time_spent_seconds,
    )
