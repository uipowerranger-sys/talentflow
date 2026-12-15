from tests.conftest import auth, give_resume_skills, make_job, make_user


def test_insights_report_pipeline_and_skill_gaps(client, db):
    hr = make_user(db, "hr@example.com", role="hr")
    ana = make_user(db, "ana@example.com", name="Ana")
    ben = make_user(db, "ben@example.com", name="Ben")
    filled = make_job(db, hr, "Python Developer", ["Python"])
    make_job(db, hr, "Platform Engineer", ["Kubernetes", "Python"])
    give_resume_skills(db, ana, ["Python"], years=3)
    give_resume_skills(db, ben, ["Excel"])

    application = client.post(f"/api/jobs/{filled.id}/apply", headers=auth(ana)).json()
    client.put(f"/api/hr/applications/{application['application_id']}/status", json={"status": "SELECTED"}, headers=auth(hr))

    data = client.get("/api/hr/insights", headers=auth(hr)).json()
    summary = data["summary"]
    assert summary["open_jobs"] == 1 and summary["closed_jobs"] == 1
    assert summary["internal_moves"] == 1 and summary["average_days_to_fill"] is not None
    assert summary["employees_with_resume"] == 2
    gaps = {item["skill"]: item for item in data["skill_gaps"]}
    assert gaps["Kubernetes"]["coverage_percent"] == 0
    assert gaps["Python"]["coverage_percent"] == 50
    assert data["skill_gaps"][0]["skill"] == "Kubernetes"
