from collections.abc import AsyncIterator
import json

from fastapi.testclient import TestClient

from app.api.v1 import chat as chat_router
from app.core.config import Settings
from app.models.chat import Message
from app.services.ai_service import build_chat_messages, supports_temperature


def _register_and_create_conv(client: TestClient, email: str = "stream@nova.ai") -> tuple[dict, str]:
    auth = client.post(
        "/api/v1/auth/register",
        json={"name": "Stream User", "email": email, "password": "StrongPass123!"},
    ).json()
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    conv = client.post("/api/v1/conversations", headers=headers, json={}).json()
    return headers, conv["id"]


def _parse_sse(raw_text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    current_event = "message"
    for line in raw_text.splitlines():
        if not line.strip():
            current_event = "message"
            continue
        if line.startswith("event:"):
            current_event = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            events.append((current_event, json.loads(line.split(":", 1)[1].strip())))
    return events


def test_stream_graceful_error_without_ai_key(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(chat_router, "settings", Settings(groq_api_key="", openai_api_key=""))
    headers, conv_id = _register_and_create_conv(client, "nokey@nova.ai")
    res = client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "Hello NOVA"},
    )
    assert res.status_code == 200
    events = _parse_sse(res.text)
    event_names = [name for name, _ in events]
    assert "start" in event_names
    assert "error" in event_names
    err_payload = next(payload for name, payload in events if name == "error")
    assert "GROQ_API_KEY" in err_payload["detail"]


def test_stream_and_regenerate_with_ai_stream(client: TestClient, monkeypatch) -> None:
    headers, conv_id = _register_and_create_conv(client, "ai@nova.ai")

    captured_calls: list[dict] = []

    async def fake_stream_ai_completion(**kwargs) -> AsyncIterator[str]:
        captured_calls.append(kwargs)
        for token in ["Hello", " from", " NOVA!"]:
            yield token

    monkeypatch.setattr(chat_router, "stream_ai_completion", fake_stream_ai_completion)

    res = client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "Introduce yourself briefly", "model": "openai/gpt-oss-120b"},
    )
    assert res.status_code == 200
    events = _parse_sse(res.text)
    tokens = [p["delta"] for name, p in events if name == "token"]
    assert "".join(tokens) == "Hello from NOVA!"
    assert any(name == "title" for name, _ in events)
    assert any(name == "done" for name, _ in events)

    detail = client.get(f"/api/v1/conversations/{conv_id}", headers=headers).json()
    assert len(detail["messages"]) == 2
    assert detail["messages"][0]["role"] == "user"
    assert detail["messages"][1]["role"] == "assistant"
    assert detail["messages"][1]["content"] == "Hello from NOVA!"

    # Regenerate replaces last assistant message
    async def fake_regen(**kwargs) -> AsyncIterator[str]:
        for token in ["Regenerated", " reply."]:
            yield token

    monkeypatch.setattr(chat_router, "stream_ai_completion", fake_regen)
    regen_res = client.post(
        f"/api/v1/conversations/{conv_id}/regenerate",
        headers=headers,
        json={"model": "o3-mini"},
    )
    assert regen_res.status_code == 200
    regen_events = _parse_sse(regen_res.text)
    regen_tokens = [p["delta"] for name, p in regen_events if name == "token"]
    assert "".join(regen_tokens) == "Regenerated reply."

    detail_after = client.get(f"/api/v1/conversations/{conv_id}", headers=headers).json()
    assert len(detail_after["messages"]) == 2
    assert detail_after["messages"][1]["content"] == "Regenerated reply."


def test_context_trimming_and_reasoning_model_flags() -> None:
    assert supports_temperature("gpt-4o-mini") is True
    assert supports_temperature("o3-mini") is False

    history = [
        Message(conversation_id="c1", role="user" if i % 2 == 0 else "assistant", content=f"msg-{i}")
        for i in range(45)
    ]
    built = build_chat_messages("System prompt", history)
    assert built[0]["role"] == "system"
    # 1 system + max 30 recent messages
    assert len(built) == 31
    assert built[-1]["content"] == "msg-44"
