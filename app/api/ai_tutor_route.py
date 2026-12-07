from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
 
from app.core.database import get_db
from app.core.dependencies import get_current_active_student
from app.models.student_profile_model import StudentProfile
from app.models.user_model import User
from app.schemas.ai_tutor_schema import (
    AskTutorRequest,
    AskTutorResponse,
    ConversationHistoryOut,
    ConversationListItem,
)
from app.services import ai_tutor_service
 
router = APIRouter(prefix="/ai-tutor", tags=["AI Tutor"])
 
 
def _get_student_profile(db: Session, current_user: User) -> StudentProfile:
    """
    get_current_active_student gives us the User; the AI conversation tables
    key off student_profile_id, so resolve that here.
    Adjust the filter field if your StudentProfile FK to User is named differently.
    """
    profile = (
        db.query(StudentProfile)
        .filter(StudentProfile.user_id == current_user.id)
        .first()
    )
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student profile not found for this user.",
        )
    return profile
 
 
@router.post("/ask", response_model=AskTutorResponse)
def ask_tutor(
    payload: AskTutorRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    """
    Student sends a question to the AI Tutor.
    - Starts a new conversation (needs subject_id + course_id) or continues
      an existing one (needs conversation_id) for follow-up questions.
    """
    student_profile = _get_student_profile(db, current_user)
 
    conversation, student_message, ai_message,follow_up_questions = ai_tutor_service.ask_tutor(
        db=db,
        student_profile_id=student_profile.id,
        payload=payload,
    )
    return AskTutorResponse(
        conversation=conversation,
        student_message=student_message,
        ai_message=ai_message,
        follow_up_questions=follow_up_questions,
    )
 
 
@router.get("/conversations", response_model=list[ConversationListItem])
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    """Chat history sidebar — list of the student's past AI Tutor conversations."""
    student_profile = _get_student_profile(db, current_user)
    return ai_tutor_service.list_conversations(db, student_profile.id)
 
 
@router.get("/conversations/{conversation_id}", response_model=ConversationHistoryOut)
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    """Full message history for one conversation, to support chat continuation."""
    student_profile = _get_student_profile(db, current_user)
    conversation, messages = ai_tutor_service.get_conversation_history(
        db=db,
        student_profile_id=student_profile.id,
        conversation_id=conversation_id,
    )
    return ConversationHistoryOut(conversation=conversation, messages=messages)


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_student),
):
    """Delete one of the student's own AI Tutor conversations (and its messages)."""
    student_profile = _get_student_profile(db, current_user)
    ai_tutor_service.delete_conversation(
        db=db,
        student_profile_id=student_profile.id,
        conversation_id=conversation_id,
    )
    return {"message": "Conversation deleted successfully."}