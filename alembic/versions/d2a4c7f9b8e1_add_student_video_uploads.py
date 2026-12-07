"""add student video uploads

Revision ID: d2a4c7f9b8e1
Revises: b1f6a2c3d4e5
Create Date: 2026-09-02 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d2a4c7f9b8e1"
down_revision: Union[str, Sequence[str], None] = "b1f6a2c3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "student_video_uploads",
        sa.Column("student_profile_id", sa.String(length=36), nullable=False),
        sa.Column("original_file_name", sa.String(length=255), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("mime_type", sa.String(length=120), nullable=True),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "PROCESSING",
                "COMPLETED",
                "FAILED",
                name="videoprocessingstatus",
            ),
            nullable=False,
        ),
        sa.Column("processing_error", sa.Text(), nullable=True),
        sa.Column("transcript_path", sa.String(length=500), nullable=True),
        sa.Column("extracted_text", sa.Text(), nullable=True),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["student_profile_id"],
            ["student_profiles.id"],
            name=op.f("fk_student_video_uploads_student_profile_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student_video_uploads")),
    )
    op.create_index(
        "ix_student_video_upload_status",
        "student_video_uploads",
        ["status"],
        unique=False,
    )
    op.create_index(
        "ix_student_video_upload_student",
        "student_video_uploads",
        ["student_profile_id"],
        unique=False,
    )
    op.add_column(
        "ai_conversations",
        sa.Column("video_upload_id", sa.String(length=36), nullable=True),
    )
    op.create_foreign_key(
        op.f("fk_ai_conversations_video_upload_id"),
        "ai_conversations",
        "student_video_uploads",
        ["video_upload_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_ai_conversations_video_upload_id"),
        "ai_conversations",
        type_="foreignkey",
    )
    op.drop_column("ai_conversations", "video_upload_id")
    op.drop_index("ix_student_video_upload_student", table_name="student_video_uploads")
    op.drop_index("ix_student_video_upload_status", table_name="student_video_uploads")
    op.drop_table("student_video_uploads")
    sa.Enum(name="videoprocessingstatus").drop(op.get_bind(), checkfirst=True)
