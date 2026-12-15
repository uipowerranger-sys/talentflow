from tests.conftest import auth, give_resume_skills, make_job, make_user


def test_match_uses_aliases_related_skills_and_education(client, db):
    hr = make_user(db, "hr@example.com", role="hr")
    employee = make_user(db, "dev@example.com")
    job = make_job(db, hr, "Frontend Developer", ["React", "TypeScript", "Kubernetes", "MySQL"], experience_min=4, education="Bachelor")
    give_resume_skills(db, employee, ["ReactJS", "TS", "Postgres"], years=2, education="Master of Science", desired_role="Frontend Developer")

    body = client.get(f"/api/jobs/{job.id}/match", headers=auth(employee)).json()
    assert body["matched_skills"] == ["React", "TypeScript"]
    assert body["related_skills"] == ["MySQL"]
    assert body["missing_skills"] == ["Kubernetes"]
    assert body["skill_match"] == round(100 * 2.5 / 4)
    assert body["experience_match"] == 50
    assert body["score_details"]["education"] == 100.0
    assert body["score_details"]["domain_role"] == 100.0


def test_no_shared_skills_means_no_score(client, db):
    hr = make_user(db, "hr@example.com", role="hr")
    employee = make_user(db, "dev@example.com")
    job = make_job(db, hr, "Data Engineer", ["Spark"])
    give_resume_skills(db, employee, ["Figma"])
    jobs = client.get("/api/jobs", headers=auth(employee)).json()["jobs"]
    assert jobs[0]["job_id"] == job.id and jobs[0]["match_score"] is None
    assert client.post(f"/api/jobs/{job.id}/apply", headers=auth(employee)).status_code == 409


def test_apply_and_select_flow(client, db):
    hr = make_user(db, "hr@example.com", role="hr")
    employee = make_user(db, "dev@example.com")
    job = make_job(db, hr, "Python Developer", ["Python", "FastAPI"])
    give_resume_skills(db, employee, ["python3", "Fast API"], years=3)
    applied = client.post(f"/api/jobs/{job.id}/apply", headers=auth(employee))
    assert applied.status_code == 201, applied.text
    application_id = applied.json()["application_id"]
    selected = client.put(f"/api/hr/applications/{application_id}/status", json={"status": "SELECTED"}, headers=auth(hr))
    assert selected.json()["job_closed"] is True
    assert client.get("/api/jobs", headers=auth(employee)).json()["jobs"] == []
