from collections.abc import AsyncIterator, Generator
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.v1 import chat as chat_router
from app.core.config import Settings
from app.db.session import get_db
from app.main import app
from app.models.chat import Conversation
from app.services import guest_store as guest_store_module
from app.services.guest_store import GuestWorkspaceStore, ensure_db_guest_user


def test_guest_direct_chat_multi_turn_preferences_and_isolation(
    client: TestClient, monkeypatch
) -> None:
    guest_a = {"X-Nova-Guest-Id": "guest-alpha-123456"}
    guest_b = {"X-Nova-Guest-Id": "guest-beta-654321"}

    # Preferences work without login
    prefs = client.get("/api/v1/preferences", headers=guest_a)
    assert prefs.status_code == 200
    assert prefs.json()["theme"] == "dark"

    updated_prefs = client.patch(
        "/api/v1/preferences",
        headers=guest_a,
        json={"theme": "light", "system_instructions": "Keep answers concise."},
    )
    assert updated_prefs.status_code == 200
    assert updated_prefs.json()["theme"] == "light"

    # Guest A creates conversation and sends multiple messages
    conv = client.post("/api/v1/conversations", headers=guest_a, json={"title": "Guest Chat"})
    assert conv.status_code == 201
    conv_id = conv.json()["id"]

    turn_counter = {"n": 0}

    async def fake_stream(**kwargs) -> AsyncIterator[str]:
        turn_counter["n"] += 1
        yield f"Reply #{turn_counter['n']} to guest."

    monkeypatch.setattr(chat_router, "stream_ai_completion", fake_stream)

    r1 = client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=guest_a,
        json={"content": "First message"},
    )
    assert r1.status_code == 200
    assert "Reply #1 to guest." in r1.text

    r2 = client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=guest_a,
        json={"content": "Second message"},
    )
    assert r2.status_code == 200
    assert "Reply #2 to guest." in r2.text

    detail = client.get(f"/api/v1/conversations/{conv_id}", headers=guest_a)
    assert detail.status_code == 200
    msgs = detail.json()["messages"]
    assert len(msgs) == 4
    assert msgs[0]["content"] == "First message"
    assert msgs[1]["content"] == "Reply #1 to guest."
    assert msgs[2]["content"] == "Second message"
    assert msgs[3]["content"] == "Reply #2 to guest."

    # Guest B cannot access or delete Guest A's conversation
    assert client.get(f"/api/v1/conversations/{conv_id}", headers=guest_b).status_code == 404
    assert client.delete(f"/api/v1/conversations/{conv_id}", headers=guest_b).status_code == 404


def test_guest_makes_zero_db_queries_when_postgres_unavailable(monkeypatch) -> None:
    db_calls = {"count": 0}

    class StrictNoDbSession:
        def __getattr__(self, name: str):
            db_calls["count"] += 1
            raise OperationalError("SELECT 1", {}, Exception("database should not be queried for guests"))

        def close(self) -> None:
            pass

    def offline_db() -> Generator[StrictNoDbSession, None, None]:
        yield StrictNoDbSession()

    async def fake_stream(**kwargs) -> AsyncIterator[str]:
        yield "Zero-DB guest response."

    monkeypatch.setattr(chat_router, "stream_ai_completion", fake_stream)
    app.dependency_overrides[get_db] = offline_db
    try:
        with TestClient(app) as test_client:
            headers = {"X-Nova-Guest-Id": "resilient-guest-001"}
            assert test_client.get("/api/v1/preferences", headers=headers).status_code == 200
            assert test_client.patch(
                "/api/v1/preferences", headers=headers, json={"theme": "light"}
            ).status_code == 200

            conv = test_client.post(
                "/api/v1/conversations",
                headers=headers,
                json={"title": "Resilient Chat"},
            )
            assert conv.status_code == 201
            conv_id = conv.json()["id"]

            stream_res = test_client.post(
                f"/api/v1/conversations/{conv_id}/messages/stream",
                headers=headers,
                json={"content": "Test while DB offline"},
            )
            assert stream_res.status_code == 200
            assert "Zero-DB guest response." in stream_res.text

            detail = test_client.get(f"/api/v1/conversations/{conv_id}", headers=headers)
            assert detail.status_code == 200
            assert len(detail.json()["messages"]) == 2

            # Zero SQLAlchemy queries were attempted during guest operations
            assert db_calls["count"] == 0

            # Legacy auth endpoints still require PostgreSQL and return 503 cleanly when offline
            auth_res = test_client.post(
                "/api/v1/auth/login",
                json={"email": "a@b.com", "password": "Password123!"},
            )
            assert auth_res.status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_guest_sqlite_store_persists_across_restarts(tmp_path: Path) -> None:
    db_file = tmp_path / "guest_persist.sqlite3"
    store1 = GuestWorkspaceStore(db_path=str(db_file))
    try:
        store1.update_preferences("guest-persist-1", {"theme": "light", "response_style": "concise"})
        conv = store1.create_conversation("guest-persist-1", title="Saved Chat", model="openai/gpt-oss-120b")
        store1.add_message(conv_id=conv.id, user_id="guest-persist-1", role="user", content="Hello")
        store1.add_message(conv_id=conv.id, user_id="guest-persist-1", role="assistant", content="Old reply")
        store1.pop_trailing_assistant_messages(conv.id, "guest-persist-1")
        store1.add_message(conv_id=conv.id, user_id="guest-persist-1", role="assistant", content="Fresh reply")
        store1.update_conversation(conv.id, "guest-persist-1", {"memory_summary": "User greeted NOVA AI."})
    finally:
        store1.close()

    # Simulate backend restart by opening a fresh store instance pointing at the same SQLite file
    store2 = GuestWorkspaceStore(db_path=str(db_file))
    try:
        prefs = store2.get_preferences("guest-persist-1")
        assert prefs.theme == "light"
        assert prefs.response_style == "concise"

        restored = store2.get_conversation(conv.id, "guest-persist-1")
        assert restored is not None
        assert restored.title == "Saved Chat"
        assert restored.memory_summary == "User greeted NOVA AI."
        assert [m.content for m in restored.messages] == ["Hello", "Fresh reply"]
    finally:
        store2.close()


def test_guest_regenerate_persists_new_reply(client: TestClient, monkeypatch) -> None:
    guest_headers = {"X-Nova-Guest-Id": "guest-regen-001"}
    conv = client.post("/api/v1/conversations", headers=guest_headers, json={"title": "Regen"}).json()
    conv_id = conv["id"]

    replies = iter(["First reply", "Regenerated reply"])

    async def fake_stream(**kwargs) -> AsyncIterator[str]:
        yield next(replies)

    monkeypatch.setattr(chat_router, "stream_ai_completion", fake_stream)

    r1 = client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=guest_headers,
        json={"content": "Explain caching"},
    )
    assert r1.status_code == 200
    assert "First reply" in r1.text

    r2 = client.post(
        f"/api/v1/conversations/{conv_id}/regenerate",
        headers=guest_headers,
        json={},
    )
    assert r2.status_code == 200
    assert "Regenerated reply" in r2.text

    detail = client.get(f"/api/v1/conversations/{conv_id}", headers=guest_headers).json()
    assert [m["content"] for m in detail["messages"]] == ["Explain caching", "Regenerated reply"]


def test_guest_db_path_persists_conversations_when_postgres_enabled(
    client: TestClient, session_factory, monkeypatch
) -> None:
    monkeypatch.setattr(guest_store_module, "should_use_postgres_for_guest", lambda cfg=None: True)

    async def fake_stream(**kwargs) -> AsyncIterator[str]:
        yield "Persisted via relational DB path."

    monkeypatch.setattr(chat_router, "stream_ai_completion", fake_stream)

    guest_id = "guest-pg-path-001"
    headers = {"X-Nova-Guest-Id": guest_id}

    # Concurrent-safe guest user initialization
    guest_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"nova-guest:{guest_id}"))
    with session_factory() as db1, session_factory() as db2:
        assert ensure_db_guest_user(db1, guest_uuid, "Guest", f"{guest_uuid}@guest.nova.local") is True
        assert ensure_db_guest_user(db2, guest_uuid, "Guest", f"{guest_uuid}@guest.nova.local") is True

    conv = client.post("/api/v1/conversations", headers=headers, json={"title": "Prod DB Guest"})
    assert conv.status_code == 201
    conv_id = conv.json()["id"]

    res = client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "Verify relational DB persistence"},
    )
    assert res.status_code == 200
    assert "Persisted via relational DB path." in res.text

    # Confirm persisted in SQLAlchemy DB (not local guest_store)
    assert guest_store_module.guest_store.get_conversation(conv_id, guest_uuid) is None
    with session_factory() as check_db:
        saved_conv = check_db.get(Conversation, conv_id)
        assert saved_conv is not None
        assert len(saved_conv.messages) == 2
        assert saved_conv.messages[1].content == "Persisted via relational DB path."


def test_production_cors_normalization_and_sse_preflight(client: TestClient) -> None:
    prod_settings = Settings(
        cors_origins="https://nova-ai-prod.vercel.app/, http://localhost:3000 ",
        database_url="postgres://user:pass@ep-cool-db.us-east-2.aws.neon.tech/neondb?sslmode=require",
    )
    assert prod_settings.cors_origin_list == [
        "https://nova-ai-prod.vercel.app",
        "http://localhost:3000",
    ]
    assert prod_settings.normalized_database_url.startswith("postgresql+psycopg://")

    preflight = client.options(
        "/api/v1/conversations/test-id/messages/stream",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type, X-Nova-Guest-Id",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == "http://localhost:3000"
    allow_headers = (preflight.headers.get("access-control-allow-headers") or "").lower()
    assert "x-nova-guest-id" in allow_headers
