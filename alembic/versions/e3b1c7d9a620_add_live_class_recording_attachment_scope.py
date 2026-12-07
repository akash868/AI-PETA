"""Allow S3 file attachments for live class recordings.

Revision ID: e3b1c7d9a620
Revises: d2f8b6c4e1a7
"""
from alembic import op
import sqlalchemy as sa

revision = "e3b1c7d9a620"
down_revision = "809d0851a674"
branch_labels = None
depends_on = None

SCOPES = (
    "PROFILE_PHOTO", "COURSE_THUMBNAIL", "COURSE_RESOURCE", "MODULE_RESOURCE",
    "LESSON_FILE", "ASSESSMENT_ATTACHMENT", "ASSESSMENT_SUBMISSION",
    "QUIZ_ATTACHMENT", "CERTIFICATE",
)


def upgrade():
    op.alter_column(
        "file_attachments", "scope",
        existing_type=sa.Enum(*SCOPES),
        type_=sa.Enum(*SCOPES, "LIVE_CLASS_RECORDING"),
        existing_nullable=False,
    )


def downgrade():
    # Removing an enum value in use would invalidate existing recording files.
    in_use = op.get_bind().execute(sa.text(
        "SELECT COUNT(*) FROM file_attachments WHERE scope = 'LIVE_CLASS_RECORDING'"
    )).scalar()
    if in_use:
        raise RuntimeError("Cannot remove recording scope while recording attachments exist.")
    op.alter_column(
        "file_attachments", "scope",
        existing_type=sa.Enum(*SCOPES, "LIVE_CLASS_RECORDING"),
        type_=sa.Enum(*SCOPES),
        existing_nullable=False,
    )
