from app.core.config import settings
from app.models import User
from tests.conftest import auth, make_user

CSV = b"""Work Email,Full Name,Employee ID,Department,Experience,Status
ana@example.com,Ana Rao,E1,Engineering,5,Active
ben@example.com,Ben Lee,E2,Finance,2,Active
not-an-email,Bad Row,E3,Finance,1,Active
"""


def test_admin_csv_import_creates_and_updates(client, db):
    admin = make_user(db, "admin@example.com", role="admin")
    files = {"file": ("people.csv", CSV, "text/csv")}
    result = client.post("/api/admin/employees/import", files=files, headers=auth(admin)).json()
    assert result["created"] == 2 and len(result["errors"]) == 1
    ana = db.query(User).filter_by(email="ana@example.com").one()
    assert ana.department == "Engineering" and ana.employee_number == "E1" and ana.candidate.years_experience == 5

    update = b"email,name,status\nana@example.com,Ana R,terminated\n"
    result = client.post("/api/admin/employees/import", files={"file": ("u.csv", update, "text/csv")}, headers=auth(admin)).json()
    assert result["deactivated"] == 1
    db.expire_all()
    assert db.query(User).filter_by(email="ana@example.com").one().is_active is False


def test_import_never_changes_staff_accounts(client, db):
    admin = make_user(db, "admin@example.com", role="admin")
    make_user(db, "hr@example.com", role="hr")
    data = b"email,status\nhr@example.com,inactive\n"
    result = client.post("/api/admin/employees/import", files={"file": ("u.csv", data, "text/csv")}, headers=auth(admin)).json()
    assert result["skipped"] == 1
    assert db.query(User).filter_by(email="hr@example.com").one().is_active is True


def test_csv_without_email_column_is_rejected(client, db):
    admin = make_user(db, "admin@example.com", role="admin")
    response = client.post("/api/admin/employees/import", files={"file": ("u.csv", b"name\nAna\n", "text/csv")}, headers=auth(admin))
    assert response.status_code == 422


def test_hris_push_requires_key(client, db, monkeypatch):
    payload = {"employees": [{"email": "cy@example.com", "full_name": "Cy"}]}
    assert client.post("/api/integrations/hris/employees", json=payload).status_code == 404
    monkeypatch.setattr(settings, "hris_sync_token", "sync-key-123")
    assert client.post("/api/integrations/hris/employees", json=payload, headers={"X-Api-Key": "wrong"}).status_code == 401
    ok = client.post("/api/integrations/hris/employees", json=payload, headers={"X-Api-Key": "sync-key-123"})
    assert ok.json()["created"] == 1
