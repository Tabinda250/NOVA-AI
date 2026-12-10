# NOVA AI – System Architecture & Implementation Plan

## 1. Architectural Overview

NOVA AI uses a clean, shared-backend architecture so the **Web Application** and **Windows Desktop Application (Tauri)** deliver identical features, authentication, AI capabilities, and persistent data without duplicating business logic.

```text
┌───────────────────────────┐     ┌──────────────────────────────────┐
│   Web Browser (Next.js)   │     │   Windows Desktop (Tauri v2)     │
│   http://localhost:3000   │     │   WebView2 + Static/Dev UI       │
└─────────────┬─────────────┘     └────────────────┬─────────────────┘
              │                                    │
              └──────────────┬─────────────────────┘
                             ▼  HTTPS / REST + SSE + Bearer/Cookie Auth
              ┌────────────────────────────────────┐
              │       FastAPI Backend (:8000)      │
              │  - Auth & Session Management       │
              │  - Conversations & Messages CRUD   │
              │  - OpenAI Streaming (SSE)          │
              │  - Document Ingestion & RAG Search │
              │  - Voice STT / TTS Proxy           │
              │  - Rate Limiting & Validation      │
              └─────────────────┬──────────────────┘
                                │
             ┌──────────────────┴──────────────────┐
             ▼                                     ▼
┌──────────────────────────┐         ┌───────────────────────────┐
│   PostgreSQL + Alembic   │         │        OpenAI API         │
│  - Users & Preferences   │         │  - Chat Completions (SSE) │
│  - Conversations/Msgs    │         │  - Embeddings             │
│  - Documents & Chunks    │         │  - Whisper/Transcribe STT │
│  - Refresh Sessions      │         │  - Text-to-Speech (TTS)   │
└──────────────────────────┘         └───────────────────────────┘
```

---

## 2. Technology Stack

- **Frontend (`frontend/`)**: Next.js (App Router), React, TypeScript, Tailwind CSS, Lucide icons, Markdown + syntax highlighting (`react-markdown`, `remark-gfm`, `rehype-highlight`).
- **Backend (`backend/`)**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic migrations, `httpx` / official `openai` SDK, `pypdf`, `python-docx`, `slowapi` (or custom sliding-window rate limiter), `pwdlib` / `argon2-cffi` (or `bcrypt`) + JWT (`PyJWT`).
- **Database**: PostgreSQL 16 (with `pgvector` support when available and SQLAlchemy-portable vector cosine retrieval fallback so tests and local runs remain clean).
- **Desktop (`desktop/`)**: Tauri v2 wrapping the Next.js static export (`frontend/out`) in production and `http://localhost:3000` in development, with persistent auth storage and native Windows packaging.

---

## 3. Data Model (Planned)

1. **`users`**: `id` (UUID), `email` (unique), `name`, `password_hash`, `is_active`, `created_at`, `updated_at`.
2. **`user_preferences`**: `user_id` (FK -> `users.id`), `theme` (`dark` | `light`), `default_model`, `system_instructions`, `temperature`, `response_style`, `voice_name`, `auto_speak`.
3. **`user_sessions`**: `id` (UUID), `user_id` (FK), `refresh_token_hash`, `user_agent`, `expires_at`, `revoked_at`, `created_at`.
4. **`conversations`**: `id` (UUID), `user_id` (FK), `title`, `model`, `system_prompt_override`, `is_pinned`, `created_at`, `updated_at`.
5. **`messages`**: `id` (UUID), `conversation_id` (FK), `role` (`user` | `assistant` | `system`), `content`, `model`, `feedback` (`up` | `down` | `null`), `token_count`, `attachments_meta` (JSON), `created_at`.
6. **`documents`**: `id` (UUID), `user_id` (FK), `conversation_id` (nullable FK), `filename`, `mime_type`, `file_size`, `storage_path`, `status`, `chunk_count`, `created_at`.
7. **`document_chunks`**: `id` (UUID), `document_id` (FK), `user_id` (FK), `chunk_index`, `content`, `embedding` (JSON / Vector), `created_at`.

All queries strictly scope by `current_user.id` to enforce strict tenant/user isolation.

---

## 4. API Surface (`/api/v1`)

- **Health**: `GET /health`
- **Auth**: `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me`
- **Preferences**: `GET /preferences`, `PATCH /preferences`
- **Conversations**: `GET /conversations`, `POST /conversations`, `GET /conversations/{id}`, `PATCH /conversations/{id}`, `DELETE /conversations/{id}`, `GET /conversations/{id}/export`
- **Chat & Streaming**: `POST /conversations/{id}/messages/stream` (SSE), `POST /conversations/{id}/regenerate` (SSE), `PATCH /messages/{id}/feedback`
- **Documents (RAG)**: `POST /documents/upload`, `GET /documents`, `DELETE /documents/{id}`
- **Voice**: `POST /voice/transcribe` (STT), `POST /voice/synthesize` (TTS)
- **Models**: `GET /models`

---

## 5. Phased Implementation Plan

- **Phase 1**: Project architecture and folder setup (current phase)
- **Phase 2**: Frontend design and complete dashboard interface
- **Phase 3**: FastAPI backend and database integration
- **Phase 4**: Real AI API integration and streaming (SSE)
- **Phase 5**: Chat history, memory, search, rename, delete, export
- **Phase 6**: Document upload (PDF, TXT, DOCX), extraction, embeddings & user-isolated RAG
- **Phase 7**: Voice (STT/TTS) and personalization features
- **Phase 8**: Authentication, rate limiting, validation, and security review
- **Phase 9**: Tauri desktop application configuration and Windows integration
- **Phase 10**: End-to-end testing, build verification, optimization, and deployment docs
