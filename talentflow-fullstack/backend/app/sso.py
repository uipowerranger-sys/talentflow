"""OpenID Connect single sign-on (authorization code flow with PKCE).

Works with any standards-compliant provider: Microsoft Entra ID, Google Workspace,
Okta, Auth0, Keycloak and others. Configure OIDC_* settings to enable it.
"""

import base64
import hashlib
import secrets
import time
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.models import Candidate, User

STATE_COOKIE = "talentflow_sso"
STATE_TTL_SECONDS = 600

_discovery_cache: dict[str, tuple[float, dict]] = {}
_jwk_clients: dict[str, jwt.PyJWKClient] = {}


def discovery() -> dict:
    issuer = settings.oidc_issuer.rstrip("/")
    cached = _discovery_cache.get(issuer)
    if cached and cached[0] > time.time():
        return cached[1]
    response = httpx.get(f"{issuer}/.well-known/openid-configuration", timeout=10)
    response.raise_for_status()
    document = response.json()
    _discovery_cache[issuer] = (time.time() + 3600, document)
    return document


def _jwk_client(jwks_uri: str) -> jwt.PyJWKClient:
    if jwks_uri not in _jwk_clients:
        _jwk_clients[jwks_uri] = jwt.PyJWKClient(jwks_uri)
    return _jwk_clients[jwks_uri]


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def start_login() -> tuple[str, str]:
    """Return (provider authorization URL, signed state cookie value)."""
    if not settings.sso_enabled:
        raise HTTPException(status_code=404, detail="Single sign-on is not configured")
    config = discovery()
    state, nonce, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    challenge = _b64(hashlib.sha256(verifier.encode()).digest())
    params = {"response_type": "code", "client_id": settings.oidc_client_id, "redirect_uri": settings.oidc_redirect_uri,
              "scope": settings.oidc_scopes, "state": state, "nonce": nonce,
              "code_challenge": challenge, "code_challenge_method": "S256"}
    cookie = jwt.encode({"state": state, "nonce": nonce, "verifier": verifier, "exp": int(time.time()) + STATE_TTL_SECONDS},
                        settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return f"{config['authorization_endpoint']}?{urlencode(params)}", cookie


def _verify_id_token(id_token: str, config: dict, nonce: str) -> dict:
    signing_key = _jwk_client(config["jwks_uri"]).get_signing_key_from_jwt(id_token)
    claims = jwt.decode(id_token, signing_key.key, algorithms=config.get("id_token_signing_alg_values_supported") or ["RS256"],
                        audience=settings.oidc_client_id, issuer=config["issuer"], leeway=60)
    if claims.get("nonce") != nonce:
        raise HTTPException(status_code=401, detail="Sign-in could not be verified (nonce mismatch)")
    return claims


def complete_login(db: Session, code: str, state: str, cookie: str | None) -> str:
    """Exchange the authorization code, verify the identity and return a TalentFlow access token."""
    if not settings.sso_enabled:
        raise HTTPException(status_code=404, detail="Single sign-on is not configured")
    try:
        saved = jwt.decode(cookie or "", settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=400, detail="Sign-in session expired. Please try again.") from None
    if not secrets.compare_digest(saved.get("state", ""), state):
        raise HTTPException(status_code=400, detail="Sign-in could not be verified (state mismatch)")
    config = discovery()
    response = httpx.post(config["token_endpoint"], timeout=15, data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": settings.oidc_redirect_uri,
        "client_id": settings.oidc_client_id, "client_secret": settings.oidc_client_secret,
        "code_verifier": saved["verifier"]})
    if response.status_code != 200 or "id_token" not in response.json():
        raise HTTPException(status_code=401, detail="The identity provider rejected the sign-in")
    claims = _verify_id_token(response.json()["id_token"], config, saved["nonce"])
    user = provision_user(db, claims)
    return create_access_token(user.id)


def provision_user(db: Session, claims: dict) -> User:
    subject = f"{claims['iss']}|{claims['sub']}"
    email = (claims.get("email") or claims.get("preferred_username") or claims.get("upn") or "").strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=401, detail="Your identity provider did not share an email address")
    if claims.get("email_verified") is False:
        raise HTTPException(status_code=401, detail="Your email address is not verified with the identity provider")
    domains = settings.sso_allowed_domain_list
    if domains and email.rsplit("@", 1)[1] not in domains:
        raise HTTPException(status_code=403, detail="This email domain is not allowed to sign in")
    user = db.scalar(select(User).where(User.sso_subject == subject))
    if user is None:
        user = db.scalar(select(User).where(User.email == email))
        if user is not None and user.sso_subject and user.sso_subject != subject:
            raise HTTPException(status_code=409, detail="This email is linked to a different company identity")
    if user is None:
        if not settings.sso_auto_provision:
            raise HTTPException(status_code=403, detail="No TalentFlow account exists for this email. Ask your administrator for access.")
        name = (claims.get("name") or " ".join(filter(None, [claims.get("given_name"), claims.get("family_name")])) or email).strip()
        user = User(email=email, full_name=name[:160], password_hash=hash_password(secrets.token_urlsafe(32)), role="employee")
        db.add(user)
        db.flush()
        db.add(Candidate(user_id=user.id, full_name=name[:160]))
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account has been deactivated. Contact your administrator.")
    user.sso_subject = subject
    db.commit()
    return user
