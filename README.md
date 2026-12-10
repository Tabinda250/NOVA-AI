# NOVA AI — Personal AI Assistant

**NOVA AI** is a full-stack personal AI assistant built as both a **Web Application** (Next.js + React + TypeScript + Tailwind CSS) and a **Windows Desktop Application** (Tauri v2), backed by a unified **FastAPI** server, **Groq API** free-tier streaming (`openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`) with optional **OpenAI API** support, and persistent **PostgreSQL + SQLite** storage.

---

## Architecture & Repository Layout

```text
Nova AI/
├── frontend/          # Next.js 15 App Router + React 19 + TypeScript + Tailwind CSS + Lucide
├── backend/           # Python FastAPI + SQLAlchemy 2.0 + Alembic + Groq/OpenAI SSE + RAG + Voice
├── desktop/           # Tauri v2 Windows desktop wrapper reusing frontend/ & backend/
├── docs/              # Architecture & free-tier cloud deployment guides
├── render.yaml        # Render Blueprint for free-tier FastAPI backend hosting
├── docker-compose.yml # Optional local PostgreSQL 16 container
├── .env.example       # Environment template (never commit real .env secrets)
└── README.md
```

---

## Features

- **Direct Guest Access (No Login Required)**: Open the website and start chatting immediately with an isolated `X-Nova-Guest-Id` workspace. Conversations, preferences, and uploaded documents persist cleanly in PostgreSQL (when configured) or automatically in local SQLite (`backend/guest_data/nova_guest.sqlite3`) without requiring Docker or PostgreSQL locally.
- **Real AI Streaming (SSE) via Groq (Free Tier) + Optional OpenAI**: Token-by-token streaming (`openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`), stop-generation cancellation, regenerate response, and Markdown + syntax-highlighted code blocks with copy buttons.
- **Chat Management & Long-Term Memory**: Date-grouped sidebar (`Pinned`, `Today`, `Yesterday`, `Previous 7 Days`, `Older`), search across titles and message contents, inline rename, pin, delete confirmation, Markdown/JSON export, message feedback, and rolling conversation memory summaries.
- **Document Intelligence (Workspace-Isolated RAG)**: Upload `.pdf`, `.txt`, and `.docx` files, extract & chunk text, index embeddings (using deterministic local embeddings automatically when `OPENAI_API_KEY` is omitted, or OpenAI embeddings when provided), and retrieve relevant excerpts strictly isolated per workspace.
- **Voice & Personalization**: Microphone Speech-to-Text (`/voice/transcribe` via Groq Whisper `whisper-large-v3-turbo` or OpenAI), Text-to-Speech (OpenAI TTS server audio when configured, with automatic browser `speechSynthesis` fallback), dark/light themes, custom AI system instructions, response style presets, and temperature controls.
- **Security**: Server-side-only API keys (never exposed to `frontend/`), sliding-window rate limiting (`429`), upload path-traversal protection, strict CORS configuration, HTTP security headers, and production secret validation.

---

## Prerequisites

- **Python** `3.12+`
- **Node.js** `20+` and **npm** `10+`
- **Free Groq API Key** from https://console.groq.com/keys
- *(Optional)* **Docker / PostgreSQL 15+** for local Postgres, or **Neon** free PostgreSQL for production
- *(Optional, Windows Desktop only)* Rust toolchain (`rustup`), Visual Studio C++ Build Tools, and WebView2 Runtime

---

## Local Setup & Running

### 1. Configure Environment Variables

Copy `.env.example` to `.env` at the repository root and set real values:

```powershell
Copy-Item .env.example .env
```

Key settings in `.env`:
- `JWT_SECRET_KEY`: Generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"`
- `AI_PROVIDER`: `groq` (or `auto`)
- `GROQ_API_KEY`: Your Groq API key (server-side only; never exposed to `frontend/`)
- `OPENAI_API_KEY`: Optional (leave blank to run 100% on Groq + local RAG embeddings + browser TTS fallback)
- `DATABASE_URL`: Optional PostgreSQL URL. When unreachable or omitted in `GUEST_STORAGE_MODE=auto`, guest chats and preferences persist in `backend/guest_data/nova_guest.sqlite3`.

### 2. Install & Start the FastAPI Backend (`:8000`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

*(Optional)* If running with PostgreSQL, apply Alembic migrations first:
```powershell
.\.venv\Scripts\alembic.exe upgrade head
```

Start the API server:
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 3. Install & Start the Web Frontend (`:3000`)

```powershell
cd frontend
npm install
npm run dev
```
Open **http://localhost:3000** in your browser.

### 4. Run or Build the Windows Desktop App (Tauri)

See [desktop/README.md](desktop/README.md) for prerequisites and Windows packaging:

```powershell
cd desktop
npm install
npm run dev     # Launch desktop window in dev mode
npm run build   # Build Windows .exe (NSIS) & .msi installers
```

---

## Live Cloud Hosting (Free Tier)

See [docs/deployment.md](docs/deployment.md) for the complete deployment checklist covering:
- **Vercel (Hobby Free)** (`frontend/`, configured via `frontend/vercel.json`)
- **Render (Free Web Service)** (`backend/`, configured via `render.yaml`)
- **Neon (Free PostgreSQL)** for persistent production chat history across Render redeploys/sleep cycles

---

## Testing & Verification

### Backend (`pytest`)
```powershell
cd backend
$env:PYTHONPATH = "$(Resolve-Path .\.venv\Lib\site-packages);$(Resolve-Path .)"
.\.venv\Scripts\python.exe -m pytest -v
```

### Frontend (`typecheck`, `lint`, `build`)
```powershell
cd frontend
npm run typecheck
npm run lint
npm run build
```

See [docs/architecture.md](docs/architecture.md) and [docs/deployment.md](docs/deployment.md) for architecture and production deployment details.
