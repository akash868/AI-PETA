from datetime import datetime

from pydantic import BaseModel


class AssignmentDeadlineResponse(BaseModel):
    assignment_id: str
    due_at: datetime
    remaining_seconds: int
    remaining_text: str
    # submitted_at: datetime | None = None
