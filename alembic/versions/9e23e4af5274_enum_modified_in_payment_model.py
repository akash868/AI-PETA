"""Enum modified in payment model.

Revision ID: 9e23e4af5274
Revises: ea35be27b7d5
Create Date: 2026-09-11 00:32:46.077012

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9e23e4af5274'
down_revision: Union[str, Sequence[str], None] = 'ea35be27b7d5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE payments
        MODIFY COLUMN payment_method
        ENUM('CARD', 'UPI', 'WALLET')
        NULL
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE payments
        MODIFY COLUMN payment_method
        ENUM('CARD', 'UPI')
        NULL
        """
    )
