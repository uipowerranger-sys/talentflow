"""Add application stages, notifications, learning resources, mentoring, and HR-system sync runs."""

from alembic import op
import sqlalchemy as sa


revision = "0007_workflow_growth_sync"
down_revision = "0006_sso_hris_related"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("candidates", sa.Column("is_mentor", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("candidates", sa.Column("mentor_bio", sa.Text(), nullable=True))
    op.add_column("applications", sa.Column("hr_note", sa.Text(), nullable=True))
    op.add_column("applications", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_applications_status", "applications", ["status"])
    op.create_index("ix_applications_created_at", "applications", ["created_at"])
    op.add_column("application_status_history", sa.Column("note", sa.Text(), nullable=True))
    op.add_column("application_status_history", sa.Column("changed_by_user_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_status_history_changed_by", "application_status_history", "users", ["changed_by_user_id"], ["id"], ondelete="SET NULL")
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("link", sa.String(300), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_created_at", "notifications", ["created_at"])
    op.create_table(
        "learning_resources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("skill_id", sa.Integer(), sa.ForeignKey("skills.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("provider", sa.String(120), nullable=True),
        sa.Column("duration_hours", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_learning_resources_skill_id", "learning_resources", ["skill_id"])
    op.create_table(
        "mentorship_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("mentee_id", sa.Integer(), sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("mentor_id", sa.Integer(), sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("skill", sa.String(100), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_mentorship_requests_mentee_id", "mentorship_requests", ["mentee_id"])
    op.create_index("ix_mentorship_requests_mentor_id", "mentorship_requests", ["mentor_id"])
    op.create_index("ix_mentorship_requests_status", "mentorship_requests", ["status"])
    op.create_table(
        "hris_sync_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
    )
    op.create_index("ix_hris_sync_runs_started_at", "hris_sync_runs", ["started_at"])


def downgrade() -> None:
    op.drop_table("hris_sync_runs")
    op.drop_table("mentorship_requests")
    op.drop_table("learning_resources")
    op.drop_table("notifications")
    op.drop_constraint("fk_status_history_changed_by", "application_status_history", type_="foreignkey")
    op.drop_column("application_status_history", "changed_by_user_id")
    op.drop_column("application_status_history", "note")
    op.drop_index("ix_applications_created_at", table_name="applications")
    op.drop_index("ix_applications_status", table_name="applications")
    op.drop_column("applications", "updated_at")
    op.drop_column("applications", "hr_note")
    op.drop_column("candidates", "mentor_bio")
    op.drop_column("candidates", "is_mentor")
