# NOVA AI — Deployment & Free-Tier Cloud Hosting Guide

## 1. Pre-Deployment Security Checklist

1. Set `ENVIRONMENT=production` and `DEBUG=false` in the backend server environment.
2. Set a cryptographically random `JWT_SECRET_KEY` (`>= 32` characters, e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"`). The backend refuses to start in `production` mode if a default or short secret is detected.
3. Keep `GROQ_API_KEY` (and optional `OPENAI_API_KEY`) strictly on the backend server. Never place secrets in `NEXT_PUBLIC_*` variables or `frontend/`.
4. Configure `CORS_ORIGINS` strictly to your deployed frontend origin (for example `https://your-app.vercel.app`) — never `*`.
5. Never commit `.env`, API keys, or local `.sqlite3` / `uploads/` directories to GitHub. Rotate any API key that was ever stored in a shared archive before going live.

---

## 2. Recommended Free-Tier Cloud Stack (Long-Running FastAPI + SSE)

Vercel Serverless Functions cannot reliably host stateful Python FastAPI SSE streams for free-tier long responses, so host the pieces where each runs best for **$0/month (no credit card required)**:

- **Frontend**: **Vercel Hobby (Free)** — Next.js (`frontend/`)
- **Backend**: **Render Free Web Service** — Python FastAPI (`backend/`, configured via `render.yaml`)
- **Database**: **Neon Free PostgreSQL** — Persistent 0.5 GB managed Postgres so conversations, preferences, and RAG chunks survive Render restarts and idle sleep cycles.

### Free-Tier Limits to Know
- **Render Free Web Service**: Spins down after **15 minutes of inactivity**; the first request after sleeping takes **~30–45 seconds** to wake up. `frontend/src/lib/api.ts` uses 35–45s timeouts to wait through cold starts. Render's local disk is ephemeral, which is why **Neon PostgreSQL (`DATABASE_URL`)** is recommended in production.
- **Groq Free Tier**: Generous per-minute/daily token and request rate limits on free models (`openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`). Rate limit (`429`) errors are caught and returned cleanly to the UI.
- **Neon Free Tier**: 0.5 GB storage, auto-scales to zero cleanly with fast wake-ups.

---

## 3. Database & Migrations (Neon / PostgreSQL)

Copy your Neon connection string and set it as `DATABASE_URL` on Render. The backend automatically converts `postgresql://...` or `postgres://...` URLs to `postgresql+psycopg://...`.

The Render `startCommand` in `render.yaml` runs migrations automatically when `DATABASE_URL` is present:

```bash
if [ -n "$DATABASE_URL" ]; then alembic upgrade head; fi && uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

---

## 4. Web Frontend (Vercel)

In Vercel, import your GitHub repository with:
- **Root Directory**: `frontend`
- **Framework Preset**: Next.js (auto-detected)
- **Environment Variable**:
  - `NEXT_PUBLIC_API_BASE_URL` = `https://<your-render-service>.onrender.com/api/v1`

After Vercel gives you your live URL (e.g. `https://nova-ai-web.vercel.app`), update `CORS_ORIGINS` on Render to that exact URL (without a trailing slash).

---

## 5. Self-Hosted / Reverse Proxy Notes for SSE Streaming

If deploying FastAPI behind Nginx or Caddy instead of Render:
- Nginx: `proxy_buffering off;`, `proxy_read_timeout 300s;` (the backend also emits `X-Accel-Buffering: no`).
- Always serve over HTTPS and set `COOKIE_SECURE=true`.
