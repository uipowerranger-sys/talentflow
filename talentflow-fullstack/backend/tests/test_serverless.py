"""Pieces that let the API run on serverless hosts such as Vercel."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.core.database as database
from app import jobs
from app.core.config import settings
from app.models import Base
from app.storage import ResumeStorage


def test_background_work_runs_inline_without_redis(monkeypatch):
    monkeypatch.setattr(settings, "redis_url", "")
    calls = []
    jobs.enqueue(calls.append, "done")
    assert calls == ["done"]


def test_resume_files_can_live_in_the_database(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine, expire_on_commit=False))
    monkeypatch.setattr(settings, "resume_storage", "database")
    monkeypatch.setattr(settings, "azure_storage_connection_string", "")
    storage = ResumeStorage()
    key = storage.save("cv.PDF", b"%PDF-1.4 resume", "application/pdf")
    assert key.endswith(".pdf") and storage.read(key) == b"%PDF-1.4 resume"
    storage.delete(key)
    try:
        storage.read(key)
        raise AssertionError("deleted file was still readable")
    except FileNotFoundError:
        pass


def test_cron_sync_requires_the_cron_secret(client, monkeypatch):
    monkeypatch.setattr(settings, "cron_secret", "")
    assert client.get("/api/cron/hris-sync").status_code == 401
    monkeypatch.setattr(settings, "cron_secret", "s3cret")
    assert client.get("/api/cron/hris-sync", headers={"Authorization": "Bearer wrong"}).status_code == 401
    monkeypatch.setattr(settings, "hris_provider", "")
    response = client.get("/api/cron/hris-sync", headers={"Authorization": "Bearer s3cret"})
    assert response.status_code == 200 and response.json()["status"] == "skipped"
