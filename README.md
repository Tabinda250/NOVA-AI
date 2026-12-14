# NOVA AI — Streamlit Edition

A Python + Streamlit adaptation of the NOVA AI personal assistant.

## Included
- Groq-powered chat with model selection (GPT-OSS 120B, GPT-OSS 20B, Qwen 3.8 27B)
- Streaming responses
- PDF, TXT and DOCX uploads with session-scoped document retrieval (RAG-style context)
- Chat list, search, delete and text export
- Response style, temperature and custom instructions
- Optional voice input through Groq Whisper

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Add your Groq API key in the app's sidebar Settings, or create `.streamlit/secrets.toml`:

```toml
GROQ_API_KEY = "your_groq_api_key"
```

Never commit `.streamlit/secrets.toml`, `.env`, or API keys.

## Deploy on Streamlit Community Cloud
1. Push this folder's contents to a GitHub repository.
2. Open https://share.streamlit.io/ and sign in with GitHub.
3. Choose the repository, branch, and `app.py` as the main file.
4. In Advanced settings / Secrets, add `GROQ_API_KEY = "your_key"`.
5. Deploy.

## Important differences from the original NOVA AI
This is a Streamlit rewrite, not a one-click wrapper around the original Next.js/FastAPI/Tauri code. It currently keeps conversations and uploaded documents in Streamlit session state; they are not durable cross-device database records. It includes PDF/TXT/DOCX extraction and lightweight lexical chunk retrieval, not the original persisted embedding-based vector retrieval. The original Tauri desktop application, account/authentication system, PostgreSQL persistence, full conversation-management controls, server-side speech output, and some advanced controls are not included in this first Streamlit edition.
