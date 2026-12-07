"""Restore student_course_assignments table name.

Sprint 6 edited the original migrations to create the table as
``student_course_assessments``, but the model (and every pre-existing
database) uses ``student_course_assignments``. Fresh databases therefore
got the wrong name and /teacher/my-courses failed with 1146.

Rename only when the wrong name exists, so existing databases are untouched.

Revision ID: f1a2b3c4d5e6
Revises: 0ecee5f5853a
Create Date: 2026-11-06
"""

from alembic import op
import sqlalchemy as sa


revision = "f1a2b3c4d5e6"
down_revision = "e3b1c7d9a620"
branch_labels = None
depends_on = None

OLD = "student_course_assessments"
NEW = "student_course_assignments"


def _tables():
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    tables = _tables()
    if OLD in tables and NEW not in tables:
        op.rename_table(OLD, NEW)


def downgrade() -> None:
    # ponytail: can't tell which databases were renamed here; leave the name.
    pass
