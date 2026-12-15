"""Bring the database up to date when the API starts (AUTO_MIGRATE, the default on Vercel).

Hosts such as Vercel have no release step to run `alembic upgrade head`, so each new instance
applies any pending migrations itself. A PostgreSQL advisory lock stops instances that start at
the same time from migrating concurrently; once the schema is current this is a quick no-op.
"""

import logging
from pathlib import Path

from sqlalchemy import text

from app.core.config import settings

logger = logging.getLogger(__name__)
BACKEND_DIR = Path(__file__).resolve().parent.parent
MIGRATION_LOCK_ID = 727_100_001


def upgrade_database() -> None:
    from alembic import command
    from alembic.config import Config

    from app.core.database import engine

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.attributes["configure_logger"] = False
    postgres = engine.dialect.name == "postgresql"
    with engine.connect() as connection:
        if postgres:
            connection.execute(text("SELECT pg_advisory_lock(:id)"), {"id": MIGRATION_LOCK_ID})
        try:
            command.upgrade(config, "head")
        finally:
            if postgres:
                connection.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": MIGRATION_LOCK_ID})


def prepare() -> None:
    if not settings.auto_migrate:
        return
    upgrade_database()
    from scripts import bootstrap_admin
    bootstrap_admin.main()
    logger.info("Database is up to date")
