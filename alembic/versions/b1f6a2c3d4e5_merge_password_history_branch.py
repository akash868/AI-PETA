"""merge password history branch

Revision ID: b1f6a2c3d4e5
Revises: 8e8506e3c8bf, 7f2a9d1b4c6e
Create Date: 2026-08-24 00:00:00.000000

"""
from typing import Sequence, Union


# revision identifiers, used by Alembic.
revision: str = "b1f6a2c3d4e5"
down_revision: Union[str, Sequence[str], None] = (
    "8e8506e3c8bf",
    "7f2a9d1b4c6e",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Merge schema branches."""
    pass


def downgrade() -> None:
    """Unmerge schema branches."""
    pass
