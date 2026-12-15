"""Store resume files in the database for hosts without a persistent disk."""

import sqlalchemy as sa
from alembic import op

revision = "0008_stored_files"
down_revision = "0007_workflow_growth_sync"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stored_files",
        sa.Column("key", sa.String(length=80), primary_key=True),
        sa.Column("content_type", sa.String(length=120), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("stored_files")
