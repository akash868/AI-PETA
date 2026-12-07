"""add assignment notification types

Revision ID: c4c5451107fc
Revises: 48c3020cd225
Create Date: 2026-09-28 16:48:24.886006

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4c5451107fc'
down_revision: Union[str, Sequence[str], None] = '48c3020cd225'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():

    op.execute(
        """
        ALTER TABLE ai_notifications
        MODIFY COLUMN notification_type
        ENUM(
            'NEW_RECOMMENDATION',
            'LEARNING_PATH_UPDATED',
            'SKILL_GAP_UPDATED',
            'DIFFICULTY_UPDATED',
            'QUIZ_FEEDBACK',
            'LEARNING_ACTIVITY_REMINDER',
            'ASSIGNMENT_REMINDER',
            'ASSIGNMENT_OVERDUE',
            'ASSIGNMENT_EVALUATION_RESULT'
        )
        NOT NULL
        """
    )


def downgrade():

    op.alter_column(
        "ai_notifications",
        "notification_type",
        existing_type=sa.Enum(
            "NEW_RECOMMENDATION",
            "LEARNING_PATH_UPDATED",
            "SKILL_GAP_UPDATED",
            "DIFFICULTY_UPDATED",
            "QUIZ_FEEDBACK",
            "LEARNING_ACTIVITY_REMINDER",
            "ASSIGNMENT_REMINDER",
            "ASSIGNMENT_OVERDUE",
            "ASSIGNMENT_EVALUATION_RESULT",
            name="ainotificationtype",
        ),
        type_=sa.Enum(
            "NEW_RECOMMENDATION",
            "LEARNING_PATH_UPDATED",
            "SKILL_GAP_UPDATED",
            "DIFFICULTY_UPDATED",
            "QUIZ_FEEDBACK",
            "LEARNING_ACTIVITY_REMINDER",
            name="ainotificationtype",
        ),
        existing_nullable=False,
    )
