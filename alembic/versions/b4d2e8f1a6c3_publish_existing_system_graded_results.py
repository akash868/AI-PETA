"""publish existing system-graded assessment results

Students now only see PUBLISHED results. System-graded results were always
created as PENDING (and shown anyway), so publish them to keep them visible.
Manually evaluated results stay as they are: hidden until the teacher publishes.

Revision ID: b4d2e8f1a6c3
Revises: a7c3e91f2b10
Create Date: 2026-10-09 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "b4d2e8f1a6c3"
down_revision: Union[str, Sequence[str], None] = "a4046a44d340"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE assessment_results
        SET status = 'PUBLISHED'
        WHERE submission_id IN (
            SELECT s.id
            FROM assessment_submissions s
            JOIN assessments a ON a.id = s.assessment_id
            WHERE a.evaluation_method = 'SYSTEM'
        )
        """
    )


def downgrade() -> None:
    # ponytail: data-only backfill; PENDING vs PUBLISHED was ignored before.
    pass
