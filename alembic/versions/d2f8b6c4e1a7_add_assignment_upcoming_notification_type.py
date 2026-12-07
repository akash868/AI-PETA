"""add ASSIGNMENT_UPCOMING notification type

The upcoming-deadline notifications used a type missing from the enum, so
that endpoint failed before sending anything.

Revision ID: d2f8b6c4e1a7
Revises: c7e1a9d3f5b2
Create Date: 2026-10-09 17:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "d2f8b6c4e1a7"
down_revision: Union[str, Sequence[str], None] = "c7e1a9d3f5b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TYPES = (
    "'NEW_RECOMMENDATION', 'LEARNING_PATH_UPDATED', 'SKILL_GAP_UPDATED', "
    "'DIFFICULTY_UPDATED', 'QUIZ_FEEDBACK', 'LEARNING_ACTIVITY_REMINDER', "
    "'ASSIGNMENT_REMINDER', 'ASSIGNMENT_OVERDUE', "
    "'ASSIGNMENT_EVALUATION_RESULT', 'ASSIGNMENT_ASSIGNED', 'CLASS_SCHEDULED', 'CLASS_STARTING_SOON', 'CLASS_STARTED', 'CLASS_CANCELLED', 'CLASS_RESCHEDULED', 'RECORDING_AVAILABLE'"
)


def upgrade() -> None:
    op.execute(
        "ALTER TABLE ai_notifications MODIFY COLUMN notification_type "
        f"ENUM({_TYPES}, 'ASSIGNMENT_UPCOMING') NOT NULL"
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM ai_notifications "
        "WHERE notification_type = 'ASSIGNMENT_UPCOMING'"
    )
    op.execute(
        "ALTER TABLE ai_notifications MODIFY COLUMN notification_type "
        f"ENUM({_TYPES}) NOT NULL"
    )
