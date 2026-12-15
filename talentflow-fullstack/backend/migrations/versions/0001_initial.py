"""Create the initial TalentFlow schema."""
from alembic import op
from sqlalchemy import ForeignKey, MetaData, Table, UniqueConstraint

from app.models import Base

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def _initial_metadata() -> MetaData:
    metadata = MetaData()
    later_tables = {"saved_jobs", "message_threads", "messages", "job_categories", "notifications", "learning_resources", "mentorship_requests", "hris_sync_runs", "stored_files"}
    later_columns = {"users": {"full_name", "sso_subject", "employee_number", "department"}, "jobs": {"created_by_user_id"},
                     "candidate_skills": {"source"}, "match_results": {"related_skills"},
                     "candidates": {"is_mentor", "mentor_bio"}, "applications": {"hr_note", "updated_at"},
                     "application_status_history": {"note", "changed_by_user_id"}}
    later_indexes = {("applications", "status"), ("applications", "created_at")}
    for table in Base.metadata.sorted_tables:
        if table.name in later_tables:
            continue
        excluded = later_columns.get(table.name, set())
        columns = []
        for column in table.columns:
            if column.name in excluded:
                continue
            copy = column._copy()
            if (table.name, column.name) in later_indexes:
                copy.index = None
            if not copy.foreign_keys:
                for key in column.foreign_keys:
                    copy.append_foreign_key(ForeignKey(key.target_fullname, ondelete=key.ondelete, name=key.name))
            columns.append(copy)
        constraints = [UniqueConstraint(*[column.name for column in constraint.columns], name=constraint.name)
                       for constraint in table.constraints
                       if isinstance(constraint, UniqueConstraint)
                       and not (len(constraint.columns) == 1 and next(iter(constraint.columns)).unique)
                       and not {column.name for column in constraint.columns} & excluded]
        Table(table.name, metadata, *columns, *constraints)
    return metadata


def upgrade() -> None:
    _initial_metadata().create_all(bind=op.get_bind())


def downgrade() -> None:
    _initial_metadata().drop_all(bind=op.get_bind())
