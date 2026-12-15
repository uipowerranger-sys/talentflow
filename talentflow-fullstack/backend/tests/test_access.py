from tests.conftest import auth, make_user


def test_roles_are_enforced(client, db):
    employee = make_user(db, "dev@example.com")
    hr = make_user(db, "hr@example.com", role="hr")
    assert client.get("/api/hr/insights", headers=auth(employee)).status_code == 403
    assert client.post("/api/admin/hr", headers=auth(hr), json={"email": "x@example.com", "password": "a" * 12, "full_name": "X"}).status_code == 403
    assert client.get("/api/jobs", headers=auth(hr)).status_code == 403
    assert client.get("/api/jobs").status_code == 401


def test_deactivated_user_cannot_sign_in(client, db):
    make_user(db, "gone@example.com", active=False)
    response = client.post("/api/auth/login", json={"email": "gone@example.com", "password": "password-1234"})
    assert response.status_code == 403


def test_register_and_login(client):
    created = client.post("/api/auth/register", json={"email": "New@Example.com", "password": "password-1234", "full_name": "New"})
    assert created.status_code == 201
    login = client.post("/api/auth/login", json={"email": "new@example.com", "password": "password-1234"})
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"}).json()
    assert me["role"] == "employee"


def test_auth_options_report_sso_disabled_without_configuration(client, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "oidc_issuer", "")
    assert client.get("/api/auth/options").json()["sso_enabled"] is False
    assert client.get("/api/auth/sso/login", follow_redirects=False).status_code == 404
