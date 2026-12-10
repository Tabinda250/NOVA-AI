from collections.abc import AsyncIterator

from fastapi.testclient import TestClient

from app.api.v1 import chat as chat_router
from app.api.v1 import voice as voice_router


def _register(client: TestClient, email: str) -> dict[str, str]:
    auth = client.post(
        "/api/v1/auth/register",
        json={"name": "Voice User", "email": email, "password": "StrongPass123!"},
    ).json()
    return {"Authorization": f"Bearer {auth['access_token']}"}


def test_voice_transcribe_and_synthesize(client: TestClient, monkeypatch) -> None:
    headers = _register(client, "voice@nova.ai")

    # Empty audio rejected
    empty_res = client.post(
        "/api/v1/voice/transcribe",
        headers=headers,
        files={"file": ("clip.webm", b"", "audio/webm")},
    )
    assert empty_res.status_code == 400

    # Unsupported audio extension rejected
    bad_ext = client.post(
        "/api/v1/voice/transcribe",
        headers=headers,
        files={"file": ("clip.exe", b"abc", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Missing OpenAI key returns 503 cleanly
    no_key_res = client.post(
        "/api/v1/voice/transcribe",
        headers=headers,
        files={"file": ("clip.webm", b"fake-audio-bytes", "audio/webm")},
    )
    assert no_key_res.status_code == 503

    # Mock OpenAI STT & TTS services
    async def fake_transcribe(**kwargs) -> str:
        return "Summarize my quarterly architecture notes."

    captured_voices: list[str] = []

    async def fake_synthesize(*, text: str, voice: str = "nova", settings=None) -> bytes:
        captured_voices.append(voice)
        return b"ID3-MP3-AUDIO-BYTES"

    monkeypatch.setattr(voice_router, "transcribe_audio_bytes", fake_transcribe)
    monkeypatch.setattr(voice_router, "synthesize_speech_bytes", fake_synthesize)

    stt_res = client.post(
        "/api/v1/voice/transcribe",
        headers=headers,
        files={"file": ("clip.webm", b"audio-payload", "audio/webm")},
    )
    assert stt_res.status_code == 200
    assert stt_res.json()["text"] == "Summarize my quarterly architecture notes."

    # Update user preferred voice & test default TTS voice selection
    pref_res = client.patch(
        "/api/v1/preferences",
        headers=headers,
        json={"voice_name": "onyx", "auto_speak": True, "response_style": "technical"},
    )
    assert pref_res.status_code == 200
    assert pref_res.json()["voice_name"] == "onyx"
    assert pref_res.json()["auto_speak"] is True

    tts_res = client.post(
        "/api/v1/voice/synthesize",
        headers=headers,
        json={"text": "Hello from NOVA AI."},
    )
    assert tts_res.status_code == 200
    assert tts_res.headers["content-type"] == "audio/mpeg"
    assert tts_res.content == b"ID3-MP3-AUDIO-BYTES"
    assert captured_voices == ["onyx"]


def test_personalization_flows_into_ai_system_prompt(client: TestClient, monkeypatch) -> None:
    headers = _register(client, "persona@nova.ai")
    client.patch(
        "/api/v1/preferences",
        headers=headers,
        json={
            "response_style": "concise",
            "system_instructions": "Respond using bullet points and metric units.",
            "temperature": 0.2,
        },
    )
    conv_id = client.post("/api/v1/conversations", headers=headers, json={}).json()["id"]

    captured: list[dict] = []

    async def fake_stream(**kwargs) -> AsyncIterator[str]:
        captured.append(kwargs)
        yield "- 100 km/h"

    monkeypatch.setattr(chat_router, "stream_ai_completion", fake_stream)
    res = client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "Speed conversion example"},
    )
    assert res.status_code == 200
    assert len(captured) == 1
    assert captured[0]["temperature"] == 0.2
    sys_msg = captured[0]["messages"][0]["content"]
    assert "concise" in sys_msg.lower()
    assert "Respond using bullet points and metric units." in sys_msg
