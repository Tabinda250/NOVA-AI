# ✦ NOVA AI — Your Personal AI Workspace

🚀 **Live Website:** [Launch NOVA AI](https://nova-ai-pt9f3gqzzjc6q6dqgiznyr.streamlit.app/)

An AI-powered personal assistant built using Python, Streamlit and Groq. NOVA AI helps users explore ideas, generate content, understand documents and interact with multiple AI models through a simple interface.

## ✨ Features

- Groq-powered AI chat with model selection (GPT-OSS 120B, GPT-OSS 20B, Qwen 3.8 27B)
- Streaming AI responses
- PDF, TXT and DOCX uploads with document-based question answering
- Chat list, search, delete and text export
- Custom response styles, temperature and system instructions
- Optional voice input using Groq Whisper
- Dark-themed interface

## 🛠️ Technologies Used

- Python
- Streamlit
- Groq API
- OpenAI Python SDK
- PyPDF
- Python-docx

## 💻 Run Locally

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

**Security:** Never commit `.streamlit/secrets.toml`, `.env`, or API keys to GitHub.

## 🌐 Deployment

NOVA AI is deployed using **Streamlit Community Cloud**.

1. Push the project files to GitHub.
2. Connect the GitHub repository to Streamlit Community Cloud.
3. Select `app.py` as the main application file.
4. Configure the Groq API key under Streamlit Secrets.
5. Deploy the application.

## 📌 Important Notes

This is a Streamlit adaptation of the original NOVA AI project, not a complete reproduction of the original Next.js/FastAPI/Tauri application.

Conversations and uploaded documents are stored in Streamlit session state and are not durable cross-device database records. Document retrieval uses lightweight lexical chunk matching rather than persistent embedding-based vector retrieval.

The original Tauri desktop application, account authentication, PostgreSQL persistence, server-side speech output and some advanced controls are not included in this edition.

---

**Built with ✦ for smarter AI interactions.**
