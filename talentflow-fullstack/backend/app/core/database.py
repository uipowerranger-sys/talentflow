from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import settings

# Serverless instances are short-lived and numerous, so they open a connection per request
# (use the database's pooled connection URL) instead of keeping a pool each.
engine = (
    create_engine(settings.sqlalchemy_database_url, poolclass=NullPool)
    if settings.serverless
    else create_engine(settings.sqlalchemy_database_url, pool_pre_ping=True)
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
