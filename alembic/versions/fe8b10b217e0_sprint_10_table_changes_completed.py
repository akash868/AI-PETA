"""Sprint 10 table changes completed (defensive / re-runnable).

Revision ID: fe8b10b217e0
Revises: b8d4f0a2c3e5

This migration checks the live MySQL schema before creating or altering objects.
It is designed to recover safely when MySQL has applied some DDL statements
before a previous Alembic run failed.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision: str = "fe8b10b217e0"
down_revision: Union[str, Sequence[str], None] = "b8d4f0a2c3e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspector():
    # Create a fresh inspector after DDL because inspector results can be cached.
    return sa.inspect(op.get_bind())


def _table_exists(table_name: str) -> bool:
    return _inspector().has_table(table_name)


def _column_info(table_name: str, column_name: str):
    for column in _inspector().get_columns(table_name):
        if column["name"] == column_name:
            return column
    return None


def _index_exists(table_name: str, index_name: str) -> bool:
    return any(
        index.get("name") == index_name
        for index in _inspector().get_indexes(table_name)
    )


def _ensure_index(table_name: str, index_name: str, columns: list[str], unique: bool = False) -> None:
    if not _index_exists(table_name, index_name):
        op.create_index(op.f(index_name), table_name, columns, unique=unique)


def _find_foreign_key(table_name: str, columns: list[str], referred_table: str):
    for fk in _inspector().get_foreign_keys(table_name):
        if (
            fk.get("constrained_columns") == columns
            and fk.get("referred_table") == referred_table
        ):
            return fk
    return None


def _ensure_foreign_key(
    name: str,
    source_table: str,
    source_columns: list[str],
    referred_table: str,
    referred_columns: list[str],
    ondelete: str | None = None,
) -> None:
    if _find_foreign_key(source_table, source_columns, referred_table):
        return
    options = {"ondelete": ondelete} if ondelete else {}
    op.create_foreign_key(
        op.f(name),
        source_table,
        referred_table,
        source_columns,
        referred_columns,
        **options,
    )


def _has_unique(table_name: str, name: str, columns: list[str]) -> bool:
    for constraint in _inspector().get_unique_constraints(table_name):
        if constraint.get("name") == name or constraint.get("column_names") == columns:
            return True
    return False


def _ensure_unique(table_name: str, name: str, columns: list[str]) -> None:
    if not _has_unique(table_name, name, columns):
        op.create_unique_constraint(op.f(name), table_name, columns)


def _has_check(table_name: str, name: str) -> bool:
    return any(
        constraint.get("name") == name
        for constraint in _inspector().get_check_constraints(table_name)
    )


def _ensure_check(table_name: str, name: str, condition: str) -> None:
    if not _has_check(table_name, name):
        op.create_check_constraint(op.f(name), table_name, condition)


def _ensure_enum_values(table_name: str, column_name: str, required_values: list[str]) -> None:
    """Append missing values to an existing MySQL ENUM, preserving all current values."""
    column = _column_info(table_name, column_name)
    if column is None:
        raise RuntimeError(f"Required column {table_name}.{column_name} does not exist.")

    current_type = column["type"]
    current_values = list(getattr(current_type, "enums", []) or [])
    if not current_values:
        raise RuntimeError(
            f"{table_name}.{column_name} is not reflected as an ENUM; "
            "inspect the actual database column before continuing."
        )

    missing_values = [value for value in required_values if value not in current_values]
    if not missing_values:
        return

    new_values = current_values + missing_values
    op.alter_column(
        table_name,
        column_name,
        existing_type=current_type,
        type_=mysql.ENUM(*new_values),
        existing_nullable=column["nullable"],
    )


def _ensure_teacher_feedback_table() -> None:
    if not _table_exists("teacher_feedback"):
        op.create_table(
            "teacher_feedback",
            sa.Column("student_profile_id", sa.String(length=36), nullable=False),
            sa.Column("teacher_profile_id", sa.String(length=36), nullable=False),
            sa.Column("subject_id", sa.String(length=36), nullable=True),
            sa.Column("feedback_text", sa.Text(), nullable=False),
            sa.Column(
                "sentiment",
                sa.Enum("POSITIVE", "NEUTRAL", "NEEDS_ATTENTION", name="feedbacksentiment"),
                nullable=True,
            ),
            sa.Column("is_visible_to_parent", sa.Boolean(), nullable=False),
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["student_profile_id"], ["student_profiles.id"],
                name=op.f("fk_teacher_feedback_student_profile_id"), ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["subject_id"], ["subjects.id"],
                name=op.f("fk_teacher_feedback_subject_id"), ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["teacher_profile_id"], ["teacher_profiles.id"],
                name=op.f("fk_teacher_feedback_teacher_profile_id"),
            ),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_teacher_feedback")),
        )

    # Ensure constraints too, in case the table existed before this migration.
    _ensure_foreign_key(
        "fk_teacher_feedback_student_profile_id", "teacher_feedback",
        ["student_profile_id"], "student_profiles", ["id"], ondelete="CASCADE",
    )
    _ensure_foreign_key(
        "fk_teacher_feedback_subject_id", "teacher_feedback",
        ["subject_id"], "subjects", ["id"], ondelete="SET NULL",
    )
    _ensure_foreign_key(
        "fk_teacher_feedback_teacher_profile_id", "teacher_feedback",
        ["teacher_profile_id"], "teacher_profiles", ["id"],
    )

    _ensure_index("teacher_feedback", "ix_teacher_feedback_student_created", ["student_profile_id", "created_at"])
    _ensure_index("teacher_feedback", "ix_teacher_feedback_student_profile_id", ["student_profile_id"])
    _ensure_index("teacher_feedback", "ix_teacher_feedback_subject_id", ["subject_id"])
    _ensure_index("teacher_feedback", "ix_teacher_feedback_teacher", ["teacher_profile_id"])
    _ensure_index("teacher_feedback", "ix_teacher_feedback_teacher_profile_id", ["teacher_profile_id"])


def _ensure_student_reports_table() -> None:
    if not _table_exists("student_reports"):
        op.create_table(
            "student_reports",
            sa.Column("student_profile_id", sa.String(length=36), nullable=False),
            sa.Column(
                "report_type",
                sa.Enum("LEARNING_PROGRESS", "PERFORMANCE", "ATTENDANCE", "ASSESSMENT", name="studentreporttype"),
                nullable=False,
            ),
            sa.Column("period_start", sa.Date(), nullable=False),
            sa.Column("period_end", sa.Date(), nullable=False),
            sa.Column("period_label", sa.String(length=100), nullable=True),
            sa.Column("generated_at", sa.DateTime(), nullable=True),
            sa.Column("status", sa.Enum("GENERATING", "READY", "FAILED", name="studentreportstatus"), nullable=False),
            sa.Column("file_attachment_id", sa.String(length=36), nullable=True),
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
            sa.CheckConstraint(
                "period_end >= period_start",
                name=op.f("ck_student_reports_ck_student_report_period"),
            ),
            sa.ForeignKeyConstraint(
                ["file_attachment_id"], ["file_attachments.id"],
                name=op.f("fk_student_reports_file_attachment_id"), ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["student_profile_id"], ["student_profiles.id"],
                name=op.f("fk_student_reports_student_profile_id"), ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_student_reports")),
            sa.UniqueConstraint(
                "file_attachment_id", name=op.f("uq_student_reports_file_attachment_id"),
            ),
        )

    _ensure_foreign_key(
        "fk_student_reports_file_attachment_id", "student_reports",
        ["file_attachment_id"], "file_attachments", ["id"], ondelete="SET NULL",
    )
    _ensure_foreign_key(
        "fk_student_reports_student_profile_id", "student_reports",
        ["student_profile_id"], "student_profiles", ["id"], ondelete="CASCADE",
    )
    _ensure_unique(
        "student_reports", "uq_student_reports_file_attachment_id", ["file_attachment_id"],
    )
    _ensure_check(
        "student_reports", "ck_student_reports_ck_student_report_period",
        "period_end >= period_start",
    )

    _ensure_index("student_reports", "ix_student_report_student_generated", ["student_profile_id", "generated_at"])
    _ensure_index("student_reports", "ix_student_report_type_status", ["report_type", "status"])
    _ensure_index("student_reports", "ix_student_reports_student_profile_id", ["student_profile_id"])


def _ensure_assignment_subject() -> None:
    subject_column = _column_info("assignments", "subject_id")
    if subject_column is None:
        # Nullable during migration so existing assignments can be backfilled safely.
        op.add_column(
            "assignments",
            sa.Column("subject_id", sa.String(length=36), nullable=True),
        )
    elif not subject_column["nullable"]:
        # Recover a previous partial run that added the column as NOT NULL.
        op.alter_column(
            "assignments",
            "subject_id",
            existing_type=subject_column["type"],
            nullable=True,
            existing_nullable=False,
        )

    # Existing records from the failed run contain empty strings. Convert only
    # empty values to NULL; never guess a subject for historical assignments.
    op.execute(
        sa.text(
            "UPDATE assignments "
            "SET subject_id = NULL "
            "WHERE subject_id IS NOT NULL AND TRIM(subject_id) = ''"
        )
    )

    invalid_count = op.get_bind().execute(
        sa.text(
            "SELECT COUNT(*) "
            "FROM assignments a "
            "LEFT JOIN subjects s ON s.id = a.subject_id "
            "WHERE a.subject_id IS NOT NULL AND s.id IS NULL"
        )
    ).scalar_one()
    if invalid_count:
        raise RuntimeError(
            f"Cannot create assignments.subject_id foreign key: {invalid_count} "
            "assignment(s) contain a non-empty subject_id that does not exist "
            "in subjects. Correct those IDs before rerunning this migration."
        )

    _ensure_index("assignments", "ix_assignments_subject_id", ["subject_id"])
    _ensure_foreign_key(
        "fk_assignments_subject_id", "assignments",
        ["subject_id"], "subjects", ["id"],
    )


def upgrade() -> None:
    # 1. New feedback/report tables and their indexes/constraints.
    _ensure_teacher_feedback_table()
    _ensure_student_reports_table()

    # 2. Append enum values only when they are missing. Existing enum values
    #    are read from MySQL and preserved in their current order.
    _ensure_enum_values(
        "ai_notifications",
        "notification_type",
        ["LEARNING_REPORT_GENERATED"],
    )

    # 3. Add/reconcile the assignment subject column, index and foreign key.
    _ensure_assignment_subject()

    # 4. Add STUDENT_REPORT to the existing file attachment scope enum.
    _ensure_enum_values(
        "file_attachments",
        "scope",
        ["STUDENT_REPORT"],
    )


def downgrade() -> None:
    """Best-effort guarded downgrade.

    Enum values are intentionally retained: removing an enum value can make
    existing rows invalid or cause data loss. The table/column objects created
    by this revision are dropped only when present.
    """
    if _table_exists("assignments"):
        fk = _find_foreign_key("assignments", ["subject_id"], "subjects")
        if fk and fk.get("name"):
            op.drop_constraint(fk["name"], "assignments", type_="foreignkey")
        if _index_exists("assignments", "ix_assignments_subject_id"):
            op.drop_index("ix_assignments_subject_id", table_name="assignments")
        if _column_info("assignments", "subject_id") is not None:
            op.drop_column("assignments", "subject_id")

    if _table_exists("student_reports"):
        op.drop_table("student_reports")

    if _table_exists("teacher_feedback"):
        op.drop_table("teacher_feedback")
