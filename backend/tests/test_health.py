from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db.session import get_db
from app.main import app


def test_health_endpoint_with_connected_db(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["backend"] == "ok"
    assert payload["database"] == "connected"
    assert payload["guest_mode"] == "enabled"
    assert payload["service"] == "NOVA AI"


def test_health_endpoint_reports_unavailable_db() -> None:
    class FailingDb:
        def get_bind(self):
            raise OperationalError("SELECT 1", {}, Exception("db down"))

        def execute(self, *args, **kwargs):
            raise OperationalError("SELECT 1", {}, Exception("db down"))

        def close(self) -> None:
            pass

    def broken_db():
        yield FailingDb()

    app.dependency_overrides[get_db] = broken_db
    try:
        with TestClient(app) as test_client:
            response = test_client.get("/api/v1/health")
            assert response.status_code == 200
            payload = response.json()
            assert payload["status"] == "ok"
            assert payload["backend"] == "ok"
            assert payload["database"] == "unavailable"
    finally:
        app.dependency_overrides.clear()
