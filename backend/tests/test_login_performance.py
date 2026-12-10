from collections.abc import Generator
import time

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db.session import get_db
from app.main import app


def test_login_scenarios_and_timings(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={"name": "Perf User", "email": "perf@nova.ai", "password": "StrongPass123!"},
    )
    assert reg.status_code == 201

    # 1. Valid credentials (repeated attempts)
    valid_timings_ms: list[float] = []
    for _ in range(5):
        t0 = time.perf_counter()
        res = client.post(
            "/api/v1/auth/login",
            json={"email": "perf@nova.ai", "password": "StrongPass123!"},
        )
        valid_timings_ms.append((time.perf_counter() - t0) * 1000)
        assert res.status_code == 200
        assert "access_token" in res.json()

    # 2. Incorrect password
    t0 = time.perf_counter()
    bad_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "perf@nova.ai", "password": "WrongPassword!"},
    )
    bad_pw_ms = (time.perf_counter() - t0) * 1000
    assert bad_pw.status_code == 401

    # 3. Unknown email
    t0 = time.perf_counter()
    unknown = client.post(
        "/api/v1/auth/login",
        json={"email": "missing@nova.ai", "password": "StrongPass123!"},
    )
    unknown_ms = (time.perf_counter() - t0) * 1000
    assert unknown.status_code == 401

    assert max(valid_timings_ms) < 2000
    assert bad_pw_ms < 2000
    assert unknown_ms < 1000


def test_database_unavailable_returns_fast_503() -> None:
    class FailingSession:
        def scalar(self, *args, **kwargs):
            raise OperationalError("SELECT 1", {}, Exception("connection timeout expired"))

        def close(self) -> None:
            pass

    def broken_db() -> Generator[FailingSession, None, None]:
        yield FailingSession()

    app.dependency_overrides[get_db] = broken_db
    try:
        with TestClient(app) as test_client:
            t0 = time.perf_counter()
            res = test_client.post(
                "/api/v1/auth/login",
                json={"email": "perf@nova.ai", "password": "StrongPass123!"},
                headers={"Origin": "http://localhost:3000"},
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000
            assert res.status_code == 503
            assert "Database service is unavailable" in res.json()["detail"]
            assert res.headers.get("access-control-allow-origin") == "http://localhost:3000"
            assert elapsed_ms < 1000
    finally:
        app.dependency_overrides.clear()
