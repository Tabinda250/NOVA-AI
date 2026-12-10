from collections.abc import AsyncIterator
from io import BytesIO
from pathlib import Path

import docx
from fastapi.testclient import TestClient

from app.api.v1 import chat as chat_router
from app.api.v1 import documents as docs_router
from app.services import document_service


def _register(client: TestClient, email: str) -> dict[str, str]:
    auth = client.post(
        "/api/v1/auth/register",
        json={"name": "Doc User", "email": email, "password": "StrongPass123!"},
    ).json()
    return {"Authorization": f"Bearer {auth['access_token']}"}


def _make_docx_bytes(paragraph: str) -> bytes:
    buf = BytesIO()
    d = docx.Document()
    d.add_paragraph(paragraph)
    d.save(buf)
    return buf.getvalue()


def test_extract_txt_and_docx_and_chunking() -> None:
    txt = document_service.extract_text_from_bytes(b"NOVA AI architecture overview", ".txt")
    assert "NOVA AI architecture overview" in txt

    docx_bytes = _make_docx_bytes("Confidential Q4 Launch Roadmap for NOVA AI.")
    extracted_docx = document_service.extract_text_from_bytes(docx_bytes, ".docx")
    assert "Confidential Q4 Launch Roadmap" in extracted_docx

    chunks = document_service.chunk_text("word " * 400, chunk_size=300, overlap=50)
    assert len(chunks) > 1


def test_upload_validation_user_isolation_rag_and_delete(
    client: TestClient, monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(docs_router.settings, "upload_dir", str(tmp_path))

    async def fake_embeddings(texts: list[str], settings=None) -> list[list[float]]:
        vectors: list[list[float]] = []
        for t in texts:
            low = t.lower()
            if "apollo" in low:
                vectors.append([1.0, 0.0, 0.0])
            else:
                vectors.append([0.0, 1.0, 0.0])
        return vectors

    monkeypatch.setattr(docs_router, "create_embeddings", fake_embeddings)
    monkeypatch.setattr(document_service, "create_embeddings", fake_embeddings)

    headers_a = _register(client, "doca@nova.ai")
    headers_b = _register(client, "docb@nova.ai")

    # Reject disallowed extension
    bad_ext = client.post(
        "/api/v1/documents/upload",
        headers=headers_a,
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Upload DOCX for User A
    docx_bytes = _make_docx_bytes("Project Apollo deadline is December 18 with budget 500k.")
    up_res = client.post(
        "/api/v1/documents/upload",
        headers=headers_a,
        files={
            "file": (
                "apollo_plan.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert up_res.status_code == 201, up_res.text
    doc_data = up_res.json()
    doc_id = doc_data["id"]
    assert doc_data["status"] == "ready"
    assert doc_data["chunk_count"] >= 1

    # User B cannot see or delete User A's document
    assert client.get("/api/v1/documents", headers=headers_b).json() == []
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=headers_b).status_code == 404

    # User A sends a chat referencing the document -> RAG context injected into system prompt
    captured_messages: list[list[dict[str, str]]] = []

    async def fake_stream(**kwargs) -> AsyncIterator[str]:
        captured_messages.append(kwargs["messages"])
        yield "Project Apollo deadline is December 18."

    monkeypatch.setattr(chat_router, "stream_ai_completion", fake_stream)
    conv_id = client.post("/api/v1/conversations", headers=headers_a, json={}).json()["id"]
    stream_res = client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers_a,
        json={"content": "When is Project Apollo due?", "document_ids": [doc_id]},
    )
    assert stream_res.status_code == 200
    assert len(captured_messages) == 1
    system_prompt = captured_messages[0][0]["content"]
    assert "apollo_plan.docx" in system_prompt
    assert "December 18" in system_prompt

    # User B chat does NOT receive User A's RAG excerpts
    conv_b = client.post("/api/v1/conversations", headers=headers_b, json={}).json()["id"]
    client.post(
        f"/api/v1/conversations/{conv_b}/messages/stream",
        headers=headers_b,
        json={"content": "When is Project Apollo due?"},
    )
    system_prompt_b = captured_messages[1][0]["content"]
    assert "December 18" not in system_prompt_b

    # Delete removes DB entry and file
    del_res = client.delete(f"/api/v1/documents/{doc_id}", headers=headers_a)
    assert del_res.status_code == 204
    assert client.get("/api/v1/documents", headers=headers_a).json() == []


def test_guest_rag_works_without_openai_key_using_local_embeddings(
    client: TestClient, monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(docs_router.settings, "upload_dir", str(tmp_path))
    monkeypatch.setattr(docs_router.settings, "openai_api_key", "")
    monkeypatch.setattr(chat_router.settings, "openai_api_key", "")

    guest_headers = {"X-Nova-Guest-Id": "guest-rag-local-001"}
    up_res = client.post(
        "/api/v1/documents/upload",
        headers=guest_headers,
        files={"file": ("release_notes.txt", b"NOVA AI v2.4 launches Groq streaming on May 15.", "text/plain")},
    )
    assert up_res.status_code == 201, up_res.text
    doc_id = up_res.json()["id"]

    captured_messages: list[list[dict[str, str]]] = []

    async def fake_stream(**kwargs) -> AsyncIterator[str]:
        captured_messages.append(kwargs["messages"])
        yield "NOVA AI v2.4 launches Groq streaming on May 15."

    monkeypatch.setattr(chat_router, "stream_ai_completion", fake_stream)

    conv_id = client.post("/api/v1/conversations", headers=guest_headers, json={}).json()["id"]
    res = client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=guest_headers,
        json={"content": "When does NOVA AI v2.4 launch Groq streaming?", "document_ids": [doc_id]},
    )
    assert res.status_code == 200
    assert len(captured_messages) == 1
    system_prompt = captured_messages[0][0]["content"]
    assert "release_notes.txt" in system_prompt
    assert "May 15" in system_prompt
