"""add assignment_id to ai_notifications

Links assignment reminders to their assignment so the teacher's submissions
page can show "Reminded" after a reload.

Revision ID: c7e1a9d3f5b2
Revises: b4d2e8f1a6c3
Create Date: 2026-10-09 15:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "c7e1a9d3f5b2"
down_revision: Union[str, Sequence[str], None] = "b4d2e8f1a6c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "ai_notifications",
        sa.Column("assignment_id", sa.String(length=36), nullable=True),
    )
    op.create_index(
        "ix_ai_notifications_assignment_id",
        "ai_notifications",
        ["assignment_id"],
    )
    op.create_foreign_key(
        "fk_ai_notifications_assignment_id",
        "ai_notifications",
        "assignments",
        ["assignment_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_ai_notifications_assignment_id",
        "ai_notifications",
        type_="foreignkey",
    )
    op.drop_index(
        "ix_ai_notifications_assignment_id",
        table_name="ai_notifications",
    )
    op.drop_column("ai_notifications", "assignment_id")
