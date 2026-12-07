"""Sprint 10 assignment table subject_id is mandatory

Revision ID: 921cec59351d
Revises: fe8b10b217e0
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


revision: str = "921cec59351d"
down_revision: Union[str, Sequence[str], None] = "fe8b10b217e0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()

    # --------------------------------------------------
    # 1. Check whether subject_id exists
    # --------------------------------------------------

    inspector = sa.inspect(connection)

    columns = {
        column["name"]: column
        for column in inspector.get_columns("assignments")
    }

    if "subject_id" not in columns:
        raise RuntimeError(
            "assignments.subject_id does not exist. "
            "Please apply the previous Sprint 10 migration first."
        )

    # --------------------------------------------------
    # 2. Backfill assignments using the first mapped subject
    # --------------------------------------------------

    connection.execute(
        sa.text("""
            UPDATE assignments AS a
            INNER JOIN (
                SELECT
                    course_id,
                    MIN(subject_id) AS subject_id
                FROM course_subjects
                GROUP BY course_id
            ) AS cs
                ON cs.course_id = a.course_id
            SET a.subject_id = cs.subject_id
            WHERE a.subject_id IS NULL
            OR TRIM(COALESCE(a.subject_id, '')) = ''
        """)
    )

    # --------------------------------------------------
    # 3. Check remaining assignments
    # --------------------------------------------------

    remaining_assignments = connection.execute(
        sa.text("""
            SELECT
                a.id,
                a.title,
                a.course_id,
                COUNT(DISTINCT cs.subject_id) AS subject_count,
                GROUP_CONCAT(DISTINCT cs.subject_id) AS subject_ids
            FROM assignments AS a
            LEFT JOIN course_subjects AS cs
                ON cs.course_id = a.course_id
            WHERE a.subject_id IS NULL
               OR TRIM(a.subject_id) = ''
            GROUP BY
                a.id,
                a.title,
                a.course_id
        """)
    ).mappings().all()

    if remaining_assignments:
        details = "\n".join(
            (
                f"Assignment: {row['title']} "
                f"(ID: {row['id']}), "
                f"Course ID: {row['course_id']}, "
                f"Mapped subjects: {row['subject_count']}, "
                f"Subject IDs: {row['subject_ids']}"
            )
            for row in remaining_assignments
        )

        raise RuntimeError(
            "Cannot make assignments.subject_id mandatory.\n"
            "Some assignments belong to courses with multiple "
            "subjects or have no matching course-subject mapping.\n"
            "Select the correct subject for these assignments:\n"
            f"{details}"
        )

    # --------------------------------------------------
    # 4. Validate subject belongs to the assignment course
    # --------------------------------------------------

    invalid_assignments = connection.execute(
        sa.text("""
            SELECT
                a.id,
                a.title,
                a.course_id,
                a.subject_id
            FROM assignments AS a
            LEFT JOIN course_subjects AS cs
                ON cs.course_id = a.course_id
               AND cs.subject_id = a.subject_id
            WHERE cs.subject_id IS NULL
        """)
    ).mappings().all()

    if invalid_assignments:
        details = "\n".join(
            (
                f"Assignment: {row['title']} "
                f"(ID: {row['id']}), "
                f"Course ID: {row['course_id']}, "
                f"Subject ID: {row['subject_id']}"
            )
            for row in invalid_assignments
        )

        raise RuntimeError(
            "Some assignments have subjects that are not mapped "
            "to their courses:\n"
            f"{details}"
        )

    # --------------------------------------------------
    # 5. Make subject_id NOT NULL
    # --------------------------------------------------

    if columns["subject_id"]["nullable"]:
        op.alter_column(
            "assignments",
            "subject_id",
            existing_type=mysql.VARCHAR(length=36),
            nullable=False,
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    columns = {
        column["name"]: column
        for column in inspector.get_columns("assignments")
    }

    if (
        "subject_id" in columns
        and not columns["subject_id"]["nullable"]
    ):
        op.alter_column(
            "assignments",
            "subject_id",
            existing_type=mysql.VARCHAR(length=36),
            nullable=True,
        )