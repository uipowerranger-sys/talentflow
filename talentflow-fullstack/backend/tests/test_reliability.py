from app import ratelimit


def test_login_is_rate_limited_per_account(client, db):
    ratelimit.reset_local()
    for _ in range(10):
        assert client.post("/api/auth/login", json={"email": "x@example.com", "password": "wrong-pass"}).status_code == 401
    blocked = client.post("/api/auth/login", json={"email": "x@example.com", "password": "wrong-pass"})
    assert blocked.status_code == 429 and blocked.headers["Retry-After"] == "900"
    # Another account from the same address is not blocked by the per-account limit.
    assert client.post("/api/auth/login", json={"email": "y@example.com", "password": "wrong-pass"}).status_code == 401
    ratelimit.reset_local()


def test_request_id_and_health(client):
    response = client.get("/health", headers={"X-Request-ID": "abc123"})
    assert response.json() == {"status": "ok"} and response.headers["X-Request-ID"] == "abc123"
    assert client.get("/health").headers["X-Request-ID"]
    ready = client.get("/health/ready")
    assert ready.status_code in (200, 503) and "database" in ready.json()["checks"]
