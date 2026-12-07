"""add s3 metadata to student videos

Revision ID: e8f2a6b9c1d4
Revises: d2a4c7f9b8e1
Create Date: 2026-09-02 00:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision: str = "e8f2a6b9c1d4"
down_revision: Union[str, Sequence[str], None] = "d2a4c7f9b8e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    existing_columns = {
        column["name"]
        for column in inspector.get_columns("student_video_uploads")
    }

    op.execute(
        "ALTER TABLE student_video_uploads "
        "MODIFY COLUMN status ENUM('UPLOADING','UPLOADED','PENDING','PROCESSING','COMPLETED','FAILED') "
        "NOT NULL"
    )
    if "storage_provider" not in existing_columns:
        op.add_column(
            "student_video_uploads",
            sa.Column("storage_provider", sa.String(length=20), nullable=False, server_default="s3"),
        )
        op.alter_column("student_video_uploads", "storage_provider", server_default=None)
    if "s3_bucket" not in existing_columns:
        op.add_column(
            "student_video_uploads",
            sa.Column("s3_bucket", sa.String(length=255), nullable=True),
        )
    if "s3_object_key" not in existing_columns:
        op.add_column(
            "student_video_uploads",
            sa.Column("s3_object_key", sa.String(length=1024), nullable=True),
        )


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    existing_columns = {
        column["name"]
        for column in inspector.get_columns("student_video_uploads")
    }
    existing_indexes = {
        index["name"]
        for index in inspector.get_indexes("student_video_uploads")
    }
    if "ix_student_video_upload_s3_object" in existing_indexes:
        op.drop_index("ix_student_video_upload_s3_object", table_name="student_video_uploads")
    if "s3_object_key" in existing_columns:
        op.drop_column("student_video_uploads", "s3_object_key")
    if "s3_bucket" in existing_columns:
        op.drop_column("student_video_uploads", "s3_bucket")
    if "storage_provider" in existing_columns:
        op.drop_column("student_video_uploads", "storage_provider")
    op.execute(
        "ALTER TABLE student_video_uploads "
        "MODIFY COLUMN status ENUM('PENDING','PROCESSING','COMPLETED','FAILED') NOT NULL"
    )
