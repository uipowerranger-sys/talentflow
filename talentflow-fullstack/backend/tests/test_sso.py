import time
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app import sso
from app.core.config import settings
from app.models import User
from tests.conftest import make_user

ISSUER = "https://login.example.com/tenant"


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload, self.status_code = payload, status_code

    def json(self):
        return self._payload

    def raise_for_status(self):
        pass


@pytest.fixture()
def idp(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    for name, value in {"oidc_issuer": ISSUER, "oidc_client_id": "talentflow", "oidc_client_secret": "secret",
                        "oidc_redirect_uri": "http://testserver/api/auth/sso/callback", "frontend_url": "http://app.test",
                        "sso_allowed_domains": "example.com"}.items():
        monkeypatch.setattr(settings, name, value)
    config = {"issuer": ISSUER, "authorization_endpoint": f"{ISSUER}/authorize", "token_endpoint": f"{ISSUER}/token", "jwks_uri": f"{ISSUER}/keys"}
    monkeypatch.setattr(sso, "discovery", lambda: config)

    class Key:
        def __init__(self):
            self.key = key.public_key()

    class JwkClient:
        def get_signing_key_from_jwt(self, token):
            return Key()

    monkeypatch.setattr(sso, "_jwk_client", lambda uri: JwkClient())
    state = {"claims": {}}

    def fake_post(url, data, timeout):
        claims = {"iss": ISSUER, "aud": "talentflow", "exp": int(time.time()) + 300, "iat": int(time.time()), **state["claims"]}
        return FakeResponse({"id_token": jwt.encode(claims, key, algorithm="RS256")})

    monkeypatch.setattr(sso.httpx, "post", fake_post)
    return state


def run_flow(client, idp, **claims):
    start = client.get("/api/auth/sso/login", follow_redirects=False)
    assert start.status_code == 302
    params = parse_qs(urlparse(start.headers["location"]).query)
    assert params["code_challenge_method"] == ["S256"]
    idp["claims"] = {"nonce": params["nonce"][0], **claims}
    done = client.get(f"/api/auth/sso/callback?code=abc&state={params['state'][0]}", follow_redirects=False)
    return urlparse(done.headers["location"]).fragment


def test_sso_creates_employee_and_signs_in(client, db, idp):
    fragment = run_flow(client, idp, sub="u1", email="ana@example.com", name="Ana Rao")
    assert fragment.startswith("token=")
    token = fragment.split("=", 1)[1]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["email"] == "ana@example.com" and me["role"] == "employee"
    assert db.query(User).filter_by(email="ana@example.com").one().sso_subject == f"{ISSUER}|u1"


def test_sso_links_existing_hr_account(client, db, idp):
    make_user(db, "hr@example.com", role="hr")
    fragment = run_flow(client, idp, sub="h1", email="hr@example.com")
    token = fragment.split("=", 1)[1]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).json()["role"] == "hr"


def test_sso_rejects_other_domains_and_bad_state(client, db, idp):
    assert run_flow(client, idp, sub="x", email="eve@evil.com").startswith("error=")
    bad = client.get("/api/auth/sso/callback?code=abc&state=forged", follow_redirects=False)
    assert "error=" in bad.headers["location"]


def test_sso_rejects_wrong_nonce(client, db, idp):
    client.get("/api/auth/sso/login", follow_redirects=False)
    start = client.get("/api/auth/sso/login", follow_redirects=False)
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    idp["claims"] = {"nonce": "attacker", "sub": "u2", "email": "bo@example.com"}
    done = client.get(f"/api/auth/sso/callback?code=abc&state={state}", follow_redirects=False)
    assert "error=" in done.headers["location"]
    assert db.query(User).filter_by(email="bo@example.com").first() is None
