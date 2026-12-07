"""add teacher notification types

ASSIGNMENT_SUBMITTED, ASSESSMENT_COMPLETED and STUDENT_ACTIVITY tell a teacher
what students did in their course.

Revision ID: a7c3e9f1b2d4
Revises: f1a2b3c4d5e6
Create Date: 2026-11-10 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "a7c3e9f1b2d4"
down_revision: Union[str, Sequence[str], None] = "f1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TYPES = (
    "'NEW_RECOMMENDATION', 'LEARNING_PATH_UPDATED', 'SKILL_GAP_UPDATED', "
    "'DIFFICULTY_UPDATED', 'QUIZ_FEEDBACK', 'LEARNING_ACTIVITY_REMINDER', "
    "'ASSIGNMENT_REMINDER', 'ASSIGNMENT_OVERDUE', "
    "'ASSIGNMENT_EVALUATION_RESULT', 'ASSIGNMENT_ASSIGNED', 'CLASS_SCHEDULED', 'CLASS_STARTING_SOON', "
    "'CLASS_STARTED', 'CLASS_CANCELLED', 'CLASS_RESCHEDULED', 'RECORDING_AVAILABLE', 'ASSIGNMENT_UPCOMING'"
)
_NEW = "'ASSIGNMENT_SUBMITTED', 'ASSESSMENT_COMPLETED', 'STUDENT_ACTIVITY'"


def upgrade() -> None:
    op.execute(
        "ALTER TABLE ai_notifications MODIFY COLUMN notification_type "
        f"ENUM({_TYPES}, {_NEW}) NOT NULL"
    )


def downgrade() -> None:
    op.execute(f"DELETE FROM ai_notifications WHERE notification_type IN ({_NEW})")
    op.execute(
        "ALTER TABLE ai_notifications MODIFY COLUMN notification_type "
        f"ENUM({_TYPES}) NOT NULL"
    )
