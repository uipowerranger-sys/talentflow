import httpx
import pytest

from app import connectors
from app.core.config import settings
from app.models import HrisSyncRun, User
from tests.conftest import auth, make_user


class Response:
    def __init__(self, payload, status_code=200):
        self.payload, self.status_code = payload, status_code

    def json(self):
        return self.payload


@pytest.fixture()
def admin(db):
    return make_user(db, "admin@example.com", role="admin")


def configure(monkeypatch, **values):
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)


def test_bamboohr_sync_and_deactivate_missing(client, db, admin, monkeypatch):
    configure(monkeypatch, hris_provider="bamboohr", bamboohr_subdomain="acme", bamboohr_api_key="key", hris_deactivate_missing=True)
    calls = []

    def fake_get(url, auth, params=None, headers=None, timeout=None):
        calls.append((url, auth))
        return Response({"employees": [{"id": 7, "workEmail": "ana@example.com", "displayName": "Ana Rao", "department": "Engineering"}]})

    monkeypatch.setattr(connectors.httpx, "get", fake_get)
    old = make_user(db, "old@example.com")
    db.get(User, old.id).employee_number = "99"
    db.commit()
    result = client.post("/api/admin/integrations/sync", headers=auth(admin)).json()
    assert result["status"] == "succeeded" and result["summary"]["created"] == 1 and result["summary"]["deactivated"] == 1
    assert calls[0] == ("https://api.bamboohr.com/api/gateway.php/acme/v1/employees/directory", ("key", "x"))
    db.expire_all()
    assert db.query(User).filter_by(email="ana@example.com").one().department == "Engineering"
    assert db.query(User).filter_by(email="old@example.com").one().is_active is False
    status = client.get("/api/admin/integrations", headers=auth(admin)).json()
    assert status["provider_name"] == "BambooHR" and status["runs"][0]["status"] == "succeeded"


def test_workday_report_fields_are_mapped(client, db, admin, monkeypatch):
    configure(monkeypatch, hris_provider="workday", workday_report_url="https://wd.example.com/ccx/service/customreport2/acme/report",
              workday_username="isu", workday_password="pw")
    entries = [{"Email_Address": "bo@example.com", "Worker": "Bo Chen", "Employee_ID": "W1",
                "Supervisory_Organization": {"Descriptor": "Finance"}, "Active_Status": "0"},
               {"Work_Email": "cy@example.com", "Legal_Name": "Cy", "Employee_ID": "W2", "Cost_Center": "Sales"}]
    monkeypatch.setattr(connectors.httpx, "get", lambda *a, **k: Response({"Report_Entry": entries}))
    result = client.post("/api/admin/integrations/sync", headers=auth(admin)).json()
    assert result["summary"]["created"] == 1 and result["summary"]["skipped"] == 1  # inactive new hire is not created
    assert db.query(User).filter_by(email="cy@example.com").one().department == "Sales"


def test_successfactors_paging(client, db, admin, monkeypatch):
    configure(monkeypatch, hris_provider="successfactors", successfactors_base_url="https://api.sf.example.com",
              successfactors_username="api@acme", successfactors_password="pw")
    pages = {"https://api.sf.example.com/odata/v2/User": {"d": {"results": [{"userId": "u1", "email": "a@example.com", "firstName": "A", "status": "active"}],
                                                                  "__next": "https://api.sf.example.com/odata/v2/User?$skiptoken=2"}},
             "https://api.sf.example.com/odata/v2/User?$skiptoken=2": {"d": {"results": [{"userId": "u2", "email": "b@example.com", "firstName": "B", "status": "inactive"}]}}}
    monkeypatch.setattr(connectors.httpx, "get", lambda url, **k: Response(pages[url]))
    result = client.post("/api/admin/integrations/sync", headers=auth(admin)).json()
    assert result["summary"]["created"] == 1 and result["summary"]["skipped"] == 1


def test_failures_are_recorded_and_nothing_changes(client, db, admin, monkeypatch):
    configure(monkeypatch, hris_provider="bamboohr", bamboohr_subdomain="acme", bamboohr_api_key="bad")
    monkeypatch.setattr(connectors.httpx, "get", lambda *a, **k: Response({}, 401))
    result = client.post("/api/admin/integrations/sync", headers=auth(admin)).json()
    assert result["status"] == "failed" and "credentials" in result["message"]

    def boom(*a, **k):
        raise httpx.ConnectTimeout("slow")

    monkeypatch.setattr(connectors.httpx, "get", boom)
    assert client.post("/api/admin/integrations/sync", headers=auth(admin)).json()["status"] == "failed"
    monkeypatch.setattr(connectors.httpx, "get", lambda *a, **k: Response({"employees": []}))
    assert "no employees" in client.post("/api/admin/integrations/sync", headers=auth(admin)).json()["message"]
    assert db.query(HrisSyncRun).count() == 3


def test_sync_requires_configuration_and_admin(client, db, admin):
    assert client.post("/api/admin/integrations/sync", headers=auth(admin)).status_code == 409
    hr = make_user(db, "hr@example.com", role="hr")
    assert client.get("/api/admin/integrations", headers=auth(hr)).status_code == 403
