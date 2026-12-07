"""Removed lesson_id from learning_path_item model.

Revision ID: 8e8506e3c8bf
Revises: e3e01475dd6a
Create Date: 2026-08-18 16:00:01.510427

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision: str = "8e8506e3c8bf"
down_revision: Union[str, Sequence[str], None] = "e3e01475dd6a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    # 1. Drop foreign key first
    op.drop_constraint(
        op.f("fk_learning_path_items_lesson_id"),
        "learning_path_items",
        type_="foreignkey",
    )

    # 2. Drop index after foreign key is removed
    op.drop_index(
        op.f("ix_learning_path_item_lesson"),
        table_name="learning_path_items",
    )

    # 3. Drop lesson_id column
    op.drop_column(
        "learning_path_items",
        "lesson_id",
    )


def downgrade() -> None:
    """Downgrade schema."""

    # 1. Add lesson_id column back
    op.add_column(
        "learning_path_items",
        sa.Column(
            "lesson_id",
            mysql.VARCHAR(length=36),
            nullable=False,
        ),
    )

    # 2. Recreate foreign key
    op.create_foreign_key(
        op.f("fk_learning_path_items_lesson_id"),
        "learning_path_items",
        "lessons",
        ["lesson_id"],
        ["id"],
    )

    # 3. Recreate index
    op.create_index(
        op.f("ix_learning_path_item_lesson"),
        "learning_path_items",
        ["lesson_id"],
        unique=False,
    )