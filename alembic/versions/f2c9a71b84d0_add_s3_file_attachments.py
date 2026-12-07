"""add s3 file attachments

Revision ID: f2c9a71b84d0
Revises: e8f2a6b9c1d4, 8e8506e3c8bf
Create Date: 2026-09-03 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision: str = "f2c9a71b84d0"
down_revision: Union[str, Sequence[str], None] = (
    "e8f2a6b9c1d4",
    "8e8506e3c8bf",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


scope_enum = sa.Enum(
    "PROFILE_PHOTO",
    "COURSE_THUMBNAIL",
    "COURSE_RESOURCE",
    "MODULE_RESOURCE",
    "LESSON_FILE",
    "ASSESSMENT_ATTACHMENT",
    "ASSESSMENT_SUBMISSION",
    "QUIZ_ATTACHMENT",
    "CERTIFICATE",
    name="fileattachmentscope",
)
file_type_enum = sa.Enum(
    "VIDEO",
    "DOCUMENT",
    "IMAGE",
    "AUDIO",
    name="uploadedfiletype",
)


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    if "file_attachments" in inspector.get_table_names():
        return

    op.create_table(
        "file_attachments",
        sa.Column("scope", scope_enum, nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("course_id", sa.String(length=36), nullable=True),
        sa.Column("module_id", sa.String(length=36), nullable=True),
        sa.Column("lesson_id", sa.String(length=36), nullable=True),
        sa.Column("student_profile_id", sa.String(length=36), nullable=True),
        sa.Column("uploaded_by", sa.String(length=36), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("original_file_name", sa.String(length=255), nullable=False),
        sa.Column("file_type", file_type_enum, nullable=False),
        sa.Column("mime_type", sa.String(length=150), nullable=False),
        sa.Column("s3_bucket", sa.String(length=255), nullable=False),
        sa.Column("s3_key", sa.String(length=768), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["lesson_id"], ["lessons.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["module_id"], ["course_modules.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_profile_id"], ["student_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("s3_key", name="uq_file_attachment_s3_key"),
    )
    op.create_index("ix_file_attachment_course_id", "file_attachments", ["course_id"], unique=False)
    op.create_index("ix_file_attachment_lesson_id", "file_attachments", ["lesson_id"], unique=False)
    op.create_index("ix_file_attachment_lesson_type", "file_attachments", ["lesson_id", "file_type"], unique=False)
    op.create_index("ix_file_attachment_module_id", "file_attachments", ["module_id"], unique=False)
    op.create_index("ix_file_attachment_owner_id", "file_attachments", ["owner_id"], unique=False)
    op.create_index("ix_file_attachment_scope", "file_attachments", ["scope"], unique=False)
    op.create_index("ix_file_attachment_scope_owner", "file_attachments", ["scope", "owner_id"], unique=False)
    op.create_index("ix_file_attachment_student_profile_id", "file_attachments", ["student_profile_id"], unique=False)
    op.create_index("ix_file_attachment_uploaded_by", "file_attachments", ["uploaded_by"], unique=False)


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    if "file_attachments" not in inspector.get_table_names():
        return

    op.drop_index("ix_file_attachment_uploaded_by", table_name="file_attachments")
    op.drop_index("ix_file_attachment_student_profile_id", table_name="file_attachments")
    op.drop_index("ix_file_attachment_scope_owner", table_name="file_attachments")
    op.drop_index("ix_file_attachment_scope", table_name="file_attachments")
    op.drop_index("ix_file_attachment_owner_id", table_name="file_attachments")
    op.drop_index("ix_file_attachment_module_id", table_name="file_attachments")
    op.drop_index("ix_file_attachment_lesson_type", table_name="file_attachments")
    op.drop_index("ix_file_attachment_lesson_id", table_name="file_attachments")
    op.drop_index("ix_file_attachment_course_id", table_name="file_attachments")
    op.drop_table("file_attachments")
