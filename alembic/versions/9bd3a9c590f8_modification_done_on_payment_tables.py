"""Modification done on payment tables.

Revision ID: 9bd3a9c590f8
Revises: 9e23e4af5274
Create Date: 2026-09-11 06:22:12.261856

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9bd3a9c590f8'
down_revision: Union[str, Sequence[str], None] = '9e23e4af5274'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'assessments',
        sa.Column(
            'late_submission_date',
            sa.DateTime(),
            nullable=True,
        ),
    )

    op.execute("""
        ALTER TABLE assessment_submissions
        MODIFY COLUMN status
        ENUM(
            'IN_PROGRESS',
            'SUBMITTED',
            'EVALUATING',
            'GRADED',
            'FAILED',
            'AUTO_SUBMITTED',
            'LATE_SUBMITTED'
        )
        NOT NULL
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE assessment_submissions
        MODIFY COLUMN status
        ENUM(
            'IN_PROGRESS',
            'SUBMITTED',
            'EVALUATING',
            'GRADED',
            'FAILED',
            'AUTO_SUBMITTED'
        )
        NOT NULL
    """)

    op.drop_column(
        'assessments',
        'late_submission_date',
    )
