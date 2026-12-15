"""Add SSO subject, HR-system employee fields, and related-skill match results."""

from alembic import op
import sqlalchemy as sa


revision = "0006_sso_hris_related"
down_revision = "0005_job_catalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("sso_subject", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("employee_number", sa.String(length=80), nullable=True))
    op.add_column("users", sa.Column("department", sa.String(length=120), nullable=True))
    op.create_unique_constraint("uq_users_sso_subject", "users", ["sso_subject"])
    op.create_unique_constraint("uq_users_employee_number", "users", ["employee_number"])
    op.add_column("match_results", sa.Column("related_skills", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("match_results", "related_skills")
    op.drop_constraint("uq_users_employee_number", "users", type_="unique")
    op.drop_constraint("uq_users_sso_subject", "users", type_="unique")
    op.drop_column("users", "department")
    op.drop_column("users", "employee_number")
    op.drop_column("users", "sso_subject")
