from datetime import datetime

from pydantic import BaseModel, Field

from app.models.ai_message_model import MessageSender



class AskTutorRequest(BaseModel):
    
    question: str = Field(
        ...,
        min_length=3,
        max_length=2000,  
        description="Student's question for the AI Tutor",
    )

    conversation_id: str | None = Field(
        default=None,
        description=(
            "Pass the conversation id from a previous /ask response to "
            "continue that conversation with full history. Omit to start "
            "a new conversation."
        ),
    )
    subject_id: str | None = None
    course_id: str | None = None
    module_id: str | None = None
    lesson_id: str | None = None
    video_id: str | None = Field(
        default=None,
        description="Processed student video id to answer against.",
    )



class AIMessageOut(BaseModel):
    id: str
    conversation_id: str
    sender_type: MessageSender
    message: str
    sequence_number: int
    token_count: int | None = None
    response_time_ms: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class AIConversationOut(BaseModel):
    id: str
    student_profile_id: str
   
    subject_id: str | None = None
    course_id: str | None = None
    module_id: str | None = None
    lesson_id: str | None = None
    video_upload_id: str | None = None
    title: str
    is_active: bool
    last_message_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class AskTutorResponse(BaseModel):
   
    conversation: AIConversationOut
    student_message: AIMessageOut
    ai_message: AIMessageOut
    follow_up_questions: list[str]


class ConversationListItem(BaseModel):
    id: str
    title: str
   
    subject_id: str | None = None
    course_id: str | None = None
    video_upload_id: str | None = None
    last_message_at: datetime | None = None
    model_config = {"from_attributes": True}
    ai_message: AIMessageOut



class ConversationHistoryOut(BaseModel):
    conversation: AIConversationOut
    messages: list[AIMessageOut]
