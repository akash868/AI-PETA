"""add feedback_sent_at to assignment_evaluations

Revision ID: a7c3e91f2b10
Revises: 8186d117ee32
Create Date: 2026-10-06 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "a7c3e91f2b10"
down_revision: Union[str, Sequence[str], None] = "8186d117ee32"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "assignment_evaluations",
        sa.Column("feedback_sent_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("assignment_evaluations", "feedback_sent_at")
