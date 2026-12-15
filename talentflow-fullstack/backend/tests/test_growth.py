from app.core.config import settings
from tests.conftest import auth, give_resume_skills, make_job, make_user


def test_career_paths_learning_and_mentoring(client, db, monkeypatch):
    monkeypatch.setattr(settings, "learning_search_url", "https://learn.example.com/search?q={skill}")
    hr = make_user(db, "hr@example.com", role="hr")
    ana = make_user(db, "ana@example.com", name="Ana")
    mo = make_user(db, "mo@example.com", name="Mo")
    make_job(db, hr, "Python Developer", ["Python", "FastAPI"])
    make_job(db, hr, "Platform Engineer", ["Python", "Kubernetes", "Terraform"], experience_min=5)
    make_job(db, hr, "Designer", ["Figma"])
    give_resume_skills(db, ana, ["Python", "Django"], years=2)
    mo_candidate = give_resume_skills(db, mo, ["Kubernetes", "Terraform"], years=8)

    assert client.post("/api/hr/learning-resources", headers=auth(hr),
                       json={"skill": "Kubernetes", "title": "K8s basics", "url": "https://learn.example.com/k8s", "duration_hours": 6}).status_code == 201
    assert client.post("/api/hr/learning-resources", headers=auth(hr), json={"skill": "Nope", "title": "X", "url": "https://x.io"}).status_code == 422
    assert client.put("/api/growth/me/mentor", json={"is_mentor": True, "bio": "Platform lead"}, headers=auth(mo)).status_code == 200

    plan = client.get("/api/growth/me", headers=auth(ana)).json()
    titles = [path["title"] for path in plan["career_paths"]]
    assert titles[0] == "Python Developer" and plan["career_paths"][0]["stage"] == "ready"
    assert "Designer" not in titles
    platform = next(path for path in plan["career_paths"] if path["title"] == "Platform Engineer")
    assert platform["stage"] == "next_step" and platform["experience_gap_years"] == 3
    learn = {item["skill"]: item for item in plan["skills_to_learn"]}
    assert learn["Kubernetes"]["learning"][0]["title"] == "K8s basics"
    assert learn["Terraform"]["learning"][0]["url"].endswith("q=Terraform")
    assert learn["Kubernetes"]["mentors"][0]["name"] == "Mo"

    created = client.post("/api/mentoring/requests", json={"mentor_id": mo_candidate.id, "skill": "Kubernetes", "message": "Hi"}, headers=auth(ana))
    assert created.status_code == 201
    assert client.post("/api/mentoring/requests", json={"mentor_id": mo_candidate.id, "skill": "Terraform"}, headers=auth(ana)).status_code == 409
    incoming = client.get("/api/mentoring", headers=auth(mo)).json()["incoming"]
    assert incoming[0]["person"] == "Ana" and incoming[0]["email"] is None
    assert client.post(f"/api/mentoring/requests/{incoming[0]['id']}/respond", json={"accept": True}, headers=auth(ana)).status_code == 404
    client.post(f"/api/mentoring/requests/{incoming[0]['id']}/respond", json={"accept": True}, headers=auth(mo))
    outgoing = client.get("/api/mentoring", headers=auth(ana)).json()["outgoing"][0]
    assert outgoing["status"] == "ACCEPTED" and outgoing["email"] == "mo@example.com"
    assert any("accepted" in n["title"] for n in client.get("/api/notifications", headers=auth(ana)).json()["notifications"])


def test_mentor_requires_resume(client, db):
    ana = make_user(db, "ana@example.com")
    assert client.put("/api/growth/me/mentor", json={"is_mentor": True}, headers=auth(ana)).status_code == 409
