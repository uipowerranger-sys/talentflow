import io

from docx import Document

from app import services
from app.models import Candidate, Resume, Skill
from app.storage import resume_storage
from tests.conftest import make_user

RESUME = """Ana Rao - ana@example.com - +1 555 010 2000
Professional Summary
Backend engineer with 6 years of experience building APIs.
Skills
NodeJS, Golang, k8s, Postgres, REST APIs
Experience
Senior Engineer at Example Corp, 2019 - present.
Education
Master of Science in Computer Science
"""


def test_resume_extraction_recognises_aliases_and_education(db, monkeypatch, tmp_path):
    for name in ["Node.js", "Go", "Kubernetes", "PostgreSQL", "Java", "REST API", "SQL", "Docker"]:
        db.add(Skill(name=name))
    user = make_user(db, "ana@example.com")
    candidate = db.query(Candidate).filter_by(user_id=user.id).one()
    document = Document()
    for line in RESUME.splitlines():
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    monkeypatch.setattr(resume_storage, "local_root", tmp_path)
    monkeypatch.setattr(resume_storage, "azure", None)
    key = resume_storage.save("cv.docx", buffer.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    resume = Resume(candidate_id=candidate.id, original_filename="cv.docx", storage_key=key, content_type="docx", status="queued")
    db.add(resume)
    db.commit()

    import app.core.database as database
    monkeypatch.setattr(database, "SessionLocal", lambda: db)
    monkeypatch.setattr(db, "close", lambda: None)
    services.ResumeService.process(resume.id)

    db.expire_all()
    candidate = db.query(Candidate).filter_by(user_id=user.id).one()
    assert db.get(Resume, resume.id).status == "completed"
    assert {link.skill.name for link in candidate.skills if link.source == "resume"} == {"Node.js", "Go", "Kubernetes", "PostgreSQL", "REST API"}
    # Implied by the explicit skills (PostgreSQL -> SQL, Kubernetes -> Docker) and stored as inferred.
    assert {link.skill.name for link in candidate.skills if link.source == "inferred"} == {"SQL", "Docker"}
    assert candidate.years_experience == 6
    assert candidate.highest_education == "Master"
