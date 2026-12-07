"""compatibility merge for deleted alembic head

Revision ID: 8186d117ee32
Revises: 862a3d84b13d
Create Date: 2026-10-01 11:16:29.679718

"""
from typing import Sequence, Union


# revision identifiers, used by Alembic.
revision: str = "8186d117ee32"
down_revision: Union[str, Sequence[str], None] = "862a3d84b13d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Compatibility revision for databases already stamped at this ID."""
    pass


def downgrade() -> None:
    """No schema changes to undo."""
    pass
