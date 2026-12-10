from collections.abc import AsyncIterator
import json

from fastapi.testclient import TestClient

from app.api.v1 import chat as chat_router
from app.models.chat import Conversation, Message
from app.services.ai_service import build_rolling_memory_summary, build_system_prompt


def _setup_user_and_chat(client: TestClient, email: str, monkeypatch) -> tuple[dict, str, str]:
    auth = client.post(
        "/api/v1/auth/register",
        json={"name": "History User", "email": email, "password": "StrongPass123!"},
    ).json()
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    conv = client.post("/api/v1/conversations", headers=headers, json={"title": "Project Plan"}).json()
    conv_id = conv["id"]

    async def fake_stream(**kwargs) -> AsyncIterator[str]:
        yield "Plan confirmed for **NOVA AI**."

    monkeypatch.setattr(chat_router, "stream_ai_completion", fake_stream)
    res = client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "Outline the Q4 release milestones."},
    )
    assert res.status_code == 200
    detail = client.get(f"/api/v1/conversations/{conv_id}", headers=headers).json()
    assistant_msg_id = detail["messages"][1]["id"]
    return headers, conv_id, assistant_msg_id


def test_export_markdown_and_json_and_search_preview(client: TestClient, monkeypatch) -> None:
    headers, conv_id, assistant_msg_id = _setup_user_and_chat(client, "export@nova.ai", monkeypatch)

    # Search by message body content (not in title)
    found = client.get("/api/v1/conversations?q=milestones", headers=headers)
    assert found.status_code == 200
    items = found.json()
    assert len(items) == 1
    assert items[0]["last_message_preview"] == "Plan confirmed for **NOVA AI**."

    # Feedback update
    fb = client.patch(
        f"/api/v1/messages/{assistant_msg_id}/feedback",
        headers=headers,
        json={"feedback": "up"},
    )
    assert fb.status_code == 200
    assert fb.json()["feedback"] == "up"

    # Markdown export
    md_res = client.get(f"/api/v1/conversations/{conv_id}/export?format=markdown", headers=headers)
    assert md_res.status_code == 200
    assert "text/markdown" in md_res.headers["content-type"]
    assert "### You" in md_res.text
    assert "### NOVA AI" in md_res.text
    assert "Plan confirmed for **NOVA AI**." in md_res.text

    # JSON export
    json_res = client.get(f"/api/v1/conversations/{conv_id}/export?format=json", headers=headers)
    assert json_res.status_code == 200
    exported = json.loads(json_res.text)
    assert exported["id"] == conv_id
    assert len(exported["messages"]) == 2
    assert exported["messages"][1]["feedback"] == "up"

    # Another user cannot export
    other = client.post(
        "/api/v1/auth/register",
        json={"name": "Other", "email": "other@nova.ai", "password": "StrongPass123!"},
    ).json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    assert (
        client.get(f"/api/v1/conversations/{conv_id}/export", headers=other_headers).status_code == 404
    )


def test_rolling_memory_summary_preserves_earlier_turns() -> None:
    history = [
        Message(
            conversation_id="conv-1",
            role="user" if i % 2 == 0 else "assistant",
            content=f"Turn {i}: remembered fact alpha-{i}",
        )
        for i in range(36)
    ]
    summary = build_rolling_memory_summary(history, max_recent=30)
    assert summary is not None
    assert "Turn 0: remembered fact alpha-0" in summary
    assert "Turn 5: remembered fact alpha-5" in summary
    assert "Turn 6:" not in summary

    conv = Conversation(user_id="u1", title="Long Chat", model="gpt-4o-mini", memory_summary=summary)
    prompt = build_system_prompt(None, conv)
    assert "Summary of earlier turns in this conversation:" in prompt
    assert "Turn 0: remembered fact alpha-0" in prompt
