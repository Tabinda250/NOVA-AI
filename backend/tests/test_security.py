from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.services.document_service import sanitize_filename, save_uploaded_bytes


def test_security_headers_and_auth_cache_control(client: TestClient) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"
    assert health.headers["referrer-policy"] == "strict-origin-when-cross-origin"

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 401
    assert me.headers["cache-control"] == "no-store"


def test_all_protected_endpoints_reject_unauthenticated_requests(client: TestClient) -> None:
    endpoints = [
        ("GET", "/api/v1/auth/me"),
        ("POST", "/api/v1/auth/logout-all"),
    ]
    for method, url in endpoints:
        res = client.request(method, url, json={})
        assert res.status_code == 401, f"Expected 401 on {method} {url}, got {res.status_code}"


def test_rate_limiter_enforces_429_and_retry_after() -> None:
    limiter = SlidingWindowRateLimiter()
    limiter.check("auth:ip:1.2.3.4", limit=2, window_seconds=60)
    limiter.check("auth:ip:1.2.3.4", limit=2, window_seconds=60)
    with pytest.raises(Exception) as exc_info:
        limiter.check("auth:ip:1.2.3.4", limit=2, window_seconds=60)
    err = exc_info.value
    assert getattr(err, "status_code", None) == 429
    assert "Retry-After" in getattr(err, "headers", {})


def test_logout_all_revokes_all_sessions(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={"name": "Sec User", "email": "sec@nova.ai", "password": "StrongPass123!"},
    ).json()
    login2 = client.post(
        "/api/v1/auth/login",
        json={"email": "sec@nova.ai", "password": "StrongPass123!"},
    ).json()

    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    res = client.post("/api/v1/auth/logout-all", headers=headers)
    assert res.status_code == 204

    # Both refresh tokens are now revoked
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": reg["refresh_token"]}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": login2["refresh_token"]}).status_code == 401


def test_path_traversal_sanitization_and_prod_secret_guard(tmp_path: Path) -> None:
    assert sanitize_filename("../../etc/passwd") == "passwd"
    cfg = Settings(upload_dir=str(tmp_path))
    saved = save_uploaded_bytes(
        data=b"safe",
        user_id="user-1",
        document_id="doc-1",
        extension=".txt",
        settings=cfg,
    )
    assert saved.resolve().is_relative_to(tmp_path.resolve())

    with pytest.raises(ValueError):
        save_uploaded_bytes(
            data=b"escape",
            user_id="../../outside",
            document_id="doc-1",
            extension=".txt",
            settings=cfg,
        )

    prod_bad = Settings(environment="production", jwt_secret_key="dev-only-short")
    with pytest.raises(RuntimeError):
        prod_bad.validate_production_security()

    prod_good = Settings(
        environment="production",
        jwt_secret_key="a-very-long-cryptographically-random-secret-key-9999",
    )
    prod_good.validate_production_security()
