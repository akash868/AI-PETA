"""add target_route to ai_notifications

The exact page a notification opens, resolved server-side when it is created.

Revision ID: b8d4f0a2c3e5
Revises: a7c3e9f1b2d4
Create Date: 2026-11-10 14:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = "b8d4f0a2c3e5"
down_revision: Union[str, Sequence[str], None] = "a613f931ff83"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "ai_notifications",
        sa.Column("target_route", sa.String(length=512), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("ai_notifications", "target_route")
