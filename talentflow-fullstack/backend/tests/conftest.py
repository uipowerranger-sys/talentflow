import os

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-that-is-long-enough-123")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models import Base, Candidate, CandidateSkill, Job, JobCategory, JobSkill, Resume, Skill, User


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def make_user(db, email, role="employee", name="Test User", active=True):
    user = User(email=email, full_name=name, password_hash=hash_password("password-1234"), role=role, is_active=active)
    db.add(user)
    db.flush()
    if role == "employee":
        db.add(Candidate(user_id=user.id, full_name=name))
    db.commit()
    return user


def auth(user):
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


def make_job(db, hr, title, skills, category="Engineering", experience_min=0, education=None):
    if db.query(JobCategory).filter_by(name=category).first() is None:
        db.add(JobCategory(name=category))
    job = Job(title=title, category=category, experience_min=experience_min, experience_max=experience_min + 5,
              description="A sufficiently long job description.", created_by_user_id=hr.id, education_required=education)
    db.add(job)
    db.flush()
    for name in skills:
        skill = db.query(Skill).filter_by(name=name).first() or Skill(name=name)
        db.add(skill)
        db.flush()
        db.add(JobSkill(job_id=job.id, skill_id=skill.id, required=True))
    db.commit()
    return job


def give_resume_skills(db, user, skills, years=0.0, education=None, desired_role=None):
    candidate = db.query(Candidate).filter_by(user_id=user.id).one()
    candidate.years_experience = years
    candidate.highest_education = education
    candidate.desired_role = desired_role
    db.add(Resume(candidate_id=candidate.id, original_filename="cv.pdf", storage_key=f"key-{user.id}", content_type="application/pdf", status="completed"))
    for name in skills:
        skill = db.query(Skill).filter_by(name=name).first() or Skill(name=name)
        db.add(skill)
        db.flush()
        db.add(CandidateSkill(candidate_id=candidate.id, skill_id=skill.id, source="resume"))
    db.commit()
    return candidate


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    from app import ratelimit
    ratelimit.reset_local()
    yield
