from tests.conftest import auth, give_resume_skills, make_job, make_user


def setup_pipeline(client, db):
    hr = make_user(db, "hr@example.com", role="hr")
    ana = make_user(db, "ana@example.com", name="Ana")
    ben = make_user(db, "ben@example.com", name="Ben")
    job = make_job(db, hr, "Python Developer", ["Python"])
    give_resume_skills(db, ana, ["Python"], years=3)
    give_resume_skills(db, ben, ["Python"], years=3)
    a = client.post(f"/api/jobs/{job.id}/apply", headers=auth(ana)).json()["application_id"]
    b = client.post(f"/api/jobs/{job.id}/apply", headers=auth(ben)).json()["application_id"]
    return hr, ana, ben, job, a, b


def test_stages_notify_employee_and_selection_closes_others(client, db):
    hr, ana, ben, job, a, b = setup_pipeline(client, db)
    hr_notes = client.get("/api/notifications", headers=auth(hr)).json()
    assert hr_notes["unread"] == 2 and "New application" in hr_notes["notifications"][0]["title"]

    assert client.put(f"/api/hr/applications/{a}/status", json={"status": "SHORTLISTED"}, headers=auth(hr)).status_code == 200
    assert client.put(f"/api/hr/applications/{a}/status", json={"status": "INTERVIEW", "note": "Tuesday 10am"}, headers=auth(hr)).status_code == 200
    selected = client.put(f"/api/hr/applications/{a}/status", json={"status": "SELECTED"}, headers=auth(hr)).json()
    assert selected["job_closed"] and selected["other_applications_closed"] == 1

    mine = client.get("/api/applications/me", headers=auth(ana)).json()["applications"][0]
    assert [step["status"] for step in mine["history"]] == ["APPLIED", "SHORTLISTED", "INTERVIEW", "SELECTED"]
    titles = [item["title"] for item in client.get("/api/notifications", headers=auth(ana)).json()["notifications"]]
    assert any("Interview" in title for title in titles) and any("Selected" in title for title in titles)

    ben_app = client.get("/api/applications/me", headers=auth(ben)).json()["applications"][0]
    assert ben_app["status"] == "REJECTED" and ben_app["note"] == "The position has been filled."


def test_invalid_transitions_and_ownership(client, db):
    hr, ana, ben, job, a, b = setup_pipeline(client, db)
    other_hr = make_user(db, "hr2@example.com", role="hr")
    assert client.put(f"/api/hr/applications/{a}/status", json={"status": "SHORTLISTED"}, headers=auth(other_hr)).status_code == 404
    assert client.put(f"/api/hr/applications/{a}/status", json={"status": "APPLIED"}, headers=auth(hr)).status_code == 422
    client.put(f"/api/hr/applications/{a}/status", json={"status": "REJECTED", "note": "Need more experience"}, headers=auth(hr))
    assert client.put(f"/api/hr/applications/{a}/status", json={"status": "SHORTLISTED"}, headers=auth(hr)).status_code == 409


def test_withdraw_and_mark_read(client, db):
    hr, ana, ben, job, a, b = setup_pipeline(client, db)
    assert client.post(f"/api/applications/{a}/withdraw", headers=auth(ben)).status_code == 404
    assert client.post(f"/api/applications/{a}/withdraw", headers=auth(ana)).json()["status"] == "WITHDRAWN"
    assert client.post(f"/api/applications/{a}/withdraw", headers=auth(ana)).status_code == 409
    pipeline = client.get("/api/hr/applications", headers=auth(hr)).json()
    assert {item["status"] for item in pipeline["applications"]} == {"WITHDRAWN", "APPLIED"}
    client.post("/api/notifications/read", json={}, headers=auth(hr))
    assert client.get("/api/notifications", headers=auth(hr)).json()["unread"] == 0


def test_closing_a_job_declines_open_applications(client, db):
    hr, ana, ben, job, a, b = setup_pipeline(client, db)
    assert client.delete(f"/api/hr/jobs/{job.id}", headers=auth(hr)).json()["applications_closed"] == 2


def test_messages_notify_both_sides(client, db):
    hr = make_user(db, "hr@example.com", role="hr")
    ana = make_user(db, "ana@example.com", name="Ana")
    thread = client.post("/api/employee/messages", json={"subject": "Leave policy", "body": "Question"}, headers=auth(ana)).json()
    assert client.get("/api/notifications", headers=auth(hr)).json()["unread"] == 1
    client.post(f"/api/hr/messages/{thread['id']}/reply", json={"body": "Answer"}, headers=auth(hr))
    assert client.get("/api/notifications", headers=auth(ana)).json()["notifications"][0]["title"].startswith("HR replied")
