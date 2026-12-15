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


def test_filters_trends_funnel_and_exports(client, db):
    from app.models import User
    hr = make_user(db, "hr@example.com", role="hr")
    ana = make_user(db, "ana@example.com", name="=Ana")
    ben = make_user(db, "ben@example.com", name="Ben")
    for user, dept in ((ana, "Engineering"), (ben, "Finance")):
        db.get(User, user.id).department = dept
    db.commit()
    job = make_job(db, hr, "Python Developer", ["Python"])
    give_resume_skills(db, ana, ["Python"], years=3)
    give_resume_skills(db, ben, ["Python"], years=3)
    a = client.post(f"/api/jobs/{job.id}/apply", headers=auth(ana)).json()["application_id"]
    client.post(f"/api/jobs/{job.id}/apply", headers=auth(ben))
    client.put(f"/api/hr/applications/{a}/status", json={"status": "SHORTLISTED"}, headers=auth(hr))

    data = client.get("/api/hr/insights", headers=auth(hr)).json()
    assert [step["count"] for step in data["funnel"]] == [2, 1, 0, 0]
    assert len(data["trends"]) == 12 and data["trends"][-1]["applications"] == 2
    assert data["filters"]["departments"] == ["Engineering", "Finance"]
    engineering = client.get("/api/hr/insights?department=Engineering", headers=auth(hr)).json()
    assert engineering["summary"]["applications"] == 1 and engineering["summary"]["active_employees"] == 1
    future = client.get("/api/hr/insights?start=2999-01-01", headers=auth(hr)).json()
    assert future["summary"]["applications"] == 0

    csv_response = client.get("/api/hr/reports/applications.csv", headers=auth(hr))
    assert csv_response.headers["content-type"].startswith("text/csv")
    body = csv_response.text
    assert "Shortlisted" in body and "'=Ana" in body  # formula injection neutralised
    for report in ("employees", "skill-gaps", "trends"):
        assert client.get(f"/api/hr/reports/{report}.csv", headers=auth(hr)).status_code == 200
    assert client.get("/api/hr/reports/secrets.csv", headers=auth(hr)).status_code == 404
    assert client.get("/api/hr/reports/employees.csv", headers=auth(ana)).status_code == 403
