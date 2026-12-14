import io
import re
import uuid
from datetime import datetime
from typing import Any

import streamlit as st
from openai import OpenAI
from pypdf import PdfReader
from docx import Document as DocxDocument

MODELS = {
    "GPT-OSS 120B": "openai/gpt-oss-120b",
    "GPT-OSS 20B": "openai/gpt-oss-20b",
    "Qwen 3.8 27B": "qwen/qwen3.8-27b",
}
STT_MODEL = "whisper-large-v3-turbo"

st.set_page_config(page_title="NOVA AI", page_icon="✦", layout="wide", initial_sidebar_state="expanded")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');
:root { --nova-bg:#0b0d12; --nova-panel:#12151d; --nova-card:#181c27; --nova-line:rgba(255,255,255,.09); --nova-muted:#9aa3b5; --nova-accent:#8b83ff; }
html, body, [class*="css"] { font-family:'DM Sans',sans-serif; }
.stApp { background:radial-gradient(ellipse at 50% -15%, rgba(102,91,255,.15), transparent 42%),var(--nova-bg); color:#f4f5fb; }
[data-testid="stSidebar"] { background:#10131b; border-right:1px solid var(--nova-line); }
.nova-brand {font-family:'Space Grotesk',sans-serif;font-size:25px;font-weight:700;letter-spacing:2px;margin:5px 0 2px;}
.nova-sub {color:var(--nova-muted);font-size:12px;letter-spacing:1.8px;text-transform:uppercase;}
.hero {padding:54px 18px 25px;text-align:center;}
.hero-mark {font-size:12px;letter-spacing:4px;color:#aaa5ff;text-transform:uppercase;font-weight:700;}
.hero h1 {font-family:'Space Grotesk',sans-serif;font-size:clamp(38px,6vw,64px);line-height:1.05;margin:12px 0;background:linear-gradient(100deg,#fff,#aaa4ff 65%,#83d9ff);-webkit-background-clip:text;-webkit-text-fill-color:transparent;}
.hero p {color:var(--nova-muted);font-size:16px;}
div[data-testid="stChatMessage"] {background:rgba(24,28,39,.78);border:1px solid var(--nova-line);border-radius:16px;padding:14px 17px;margin-bottom:12px;}
.stButton>button {border-radius:11px;border:1px solid var(--nova-line);background:#1a1e2a;color:#f4f5fb;}
.stButton>button:hover {border-color:#8b83ff;color:white;}
.stTextInput input,.stTextArea textarea,.stSelectbox div[data-baseweb="select"] {background:#171b25!important;border-color:var(--nova-line)!important;border-radius:10px!important;}
div[data-testid="stMetric"] {background:var(--nova-card);padding:14px;border:1px solid var(--nova-line);border-radius:13px;}
hr {border-color:var(--nova-line)!important;}
.small-muted {color:var(--nova-muted);font-size:12px;}
.stChatInput textarea {background:#171b25!important;}
</style>
""", unsafe_allow_html=True)


def init_state():
    defaults = {
        "chats": {}, "active_chat": None, "documents": [], "api_key": "",
        "model_label": "GPT-OSS 120B", "temperature": 0.7,
        "response_style": "Balanced", "system_instructions": "",
        "theme_hint": "Dark", "chat_counter": 0,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def new_chat():
    cid = str(uuid.uuid4())
    st.session_state.chats[cid] = {"title": "New conversation", "messages": [], "created": datetime.now().strftime("%d %b %Y, %I:%M %p")}
    st.session_state.active_chat = cid


def active_messages():
    cid = st.session_state.active_chat
    if not cid or cid not in st.session_state.chats:
        new_chat()
        cid = st.session_state.active_chat
    return st.session_state.chats[cid]["messages"]


def get_client():
    key = st.session_state.api_key.strip()
    if not key:
        try:
            key = st.secrets.get("GROQ_API_KEY", "").strip()
        except Exception:
            key = ""
    if not key:
        return None
    return OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1")


def extract_file(upload):
    name = upload.name
    raw = upload.getvalue()
    ext = name.lower().rsplit(".", 1)[-1]
    if ext == "txt":
        return raw.decode("utf-8", errors="replace")
    if ext == "pdf":
        reader = PdfReader(io.BytesIO(raw))
        return "\n".join((p.extract_text() or "") for p in reader.pages)
    if ext == "docx":
        doc = DocxDocument(io.BytesIO(raw))
        pieces = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                pieces.append(" | ".join(c.text.strip() for c in row.cells))
        return "\n".join(pieces)
    raise ValueError("Supported formats are PDF, TXT and DOCX.")


def split_chunks(text, size=1000, overlap=180):
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    return [text[i:i+size] for i in range(0, len(text), size-overlap)]


def retrieve_context(query, docs, top_k=4):
    q_terms = set(re.findall(r"[a-z0-9]{2,}", query.lower()))
    scored = []
    for doc in docs:
        for chunk in doc["chunks"]:
            terms = set(re.findall(r"[a-z0-9]{2,}", chunk.lower()))
            if not terms or not q_terms:
                continue
            score = len(q_terms & terms) / (len(q_terms) ** 0.5 * len(terms) ** 0.5)
            if score > 0:
                scored.append((score, doc["name"], chunk))
    scored.sort(reverse=True, key=lambda x: x[0])
    return [f"[Document: {name}]\n{chunk}" for _, name, chunk in scored[:top_k]]


def build_system_prompt(context):
    styles = {
        "Balanced": "Be clear, accurate and well structured.",
        "Concise": "Be concise and direct. Prioritize key facts.",
        "Detailed": "Give thorough explanations, reasoning and useful examples.",
        "Technical": "Use precise technical terminology and explain implementation details.",
    }
    parts = ["You are NOVA AI, a knowledgeable, accurate and helpful personal AI assistant.", styles[st.session_state.response_style]]
    if st.session_state.system_instructions.strip():
        parts.append("User instructions:\n" + st.session_state.system_instructions.strip())
    if context:
        parts.append("Relevant excerpts from the user's uploaded documents. Use these when relevant and identify the filename:\n\n" + "\n\n---\n\n".join(context))
    return "\n\n".join(parts)


init_state()

with st.sidebar:
    st.markdown('<div class="nova-brand">✦ NOVA AI</div><div class="nova-sub">Your personal AI workspace</div>', unsafe_allow_html=True)
    st.write("")
   if st.button("＋  New chat", use_container_width=True):
    new_chat()
    st.rerun()

if st.button("👤  My Profile", use_container_width=True):
    st.session_state.show_profile = not st.session_state.get("show_profile", False)
    st.rerun()

st.markdown("---")
st.markdown("**Your conversations**")
    search = st.text_input("Search chats", placeholder="Find a conversation…", label_visibility="collapsed")
    chats = sorted(st.session_state.chats.items(), key=lambda x: x[1]["created"], reverse=True)
    for cid, chat in chats:
        if search.lower() in chat["title"].lower():
            c1, c2 = st.columns([5, 1])
            with c1:
                if st.button(("● " if cid == st.session_state.active_chat else "") + chat["title"][:27], key=f"open_{cid}", use_container_width=True):
                    st.session_state.active_chat = cid; st.rerun()
            with c2:
                if st.button("×", key=f"del_{cid}"):
                    del st.session_state.chats[cid]
                    if st.session_state.active_chat == cid: st.session_state.active_chat = None
                    st.rerun()
    st.markdown("---")
    with st.expander("⚙️  Settings", expanded=False):
        st.session_state.api_key = st.text_input("Groq API key", value=st.session_state.api_key, type="password", help="Or add GROQ_API_KEY under Streamlit app Secrets.")
        st.session_state.model_label = st.selectbox("AI model", list(MODELS), index=list(MODELS).index(st.session_state.model_label))
        st.session_state.temperature = st.slider("Creativity", 0.0, 1.5, float(st.session_state.temperature), 0.1)
        st.session_state.response_style = st.selectbox("Response style", ["Balanced", "Concise", "Detailed", "Technical"], index=["Balanced", "Concise", "Detailed", "Technical"].index(st.session_state.response_style))
        st.session_state.system_instructions = st.text_area("Custom instructions", value=st.session_state.system_instructions, placeholder="Tell NOVA how you want it to respond…")
    with st.expander("📄  Knowledge / documents", expanded=False):
        uploads = st.file_uploader("Upload PDF, TXT or DOCX", type=["pdf", "txt", "docx"], accept_multiple_files=True)
        if uploads:
            existing = {d["name"] for d in st.session_state.documents}
            for up in uploads:
                if up.name not in existing:
                    try:
                        txt = extract_file(up)
                        chunks = split_chunks(txt)
                        st.session_state.documents.append({"name": up.name, "chunks": chunks, "chars": len(txt)})
                    except Exception as exc:
                        st.error(f"{up.name}: {exc}")
        if st.session_state.documents:
            st.caption(f"{len(st.session_state.documents)} document(s) in this session")
            for d in st.session_state.documents:
                st.write(f"• {d['name']}")
            if st.button("Clear uploaded documents", use_container_width=True):
                st.session_state.documents = []; st.rerun()
    st.markdown('<div class="small-muted">NOVA AI · Streamlit Edition</div>', unsafe_allow_html=True)
if st.session_state.get("show_profile", False):
    st.markdown("## 👤 My Profile")
    st.success("👤 Guest Mode — You are using NOVA AI without signing in.")

st.caption(
    "No account required. Your chats and profile information "
    "are available during your current browser session."
)
    st.markdown("Manage your personal information and preferences.")

    st.divider()

    st.subheader("Personal Information")

    st.session_state.profile_name = st.text_input(
        "Full Name",
        value=st.session_state.get("profile_name", "")
    )

    st.session_state.profile_email = st.text_input(
        "Email Address",
        value=st.session_state.get("profile_email", "")
    )

    st.session_state.profile_about = st.text_area(
        "About Me",
        value=st.session_state.get("profile_about", ""),
        placeholder="Tell us something about yourself..."
    )

    if st.button("💾 Save Profile"):
        st.success("Profile saved for this session!")

    st.divider()
    st.subheader("AI Preferences")
    st.write("Preferred AI Model:", st.session_state.model_label)
    st.write("Response Style:", st.session_state.response_style)

    st.stop()

if not st.session_state.active_chat or st.session_state.active_chat not in st.session_state.chats:
    new_chat()

chat = st.session_state.chats[st.session_state.active_chat]
messages = chat["messages"]

if not messages:
    st.markdown('<div class="hero"><div class="hero-mark">✦ PERSONAL AI ASSISTANT</div><h1>What can I help<br>you explore?</h1><p>Think clearly. Create freely. Discover more with NOVA.</p></div>', unsafe_allow_html=True)
    cols = st.columns(3)
    suggestions = ["Explain a complex topic with examples", "Help me write and debug Python code", "Summarize a document I upload"]
    for i, suggestion in enumerate(suggestions):
        with cols[i]:
            if st.button(suggestion, use_container_width=True, key=f"suggest_{i}"):
                st.session_state.pending_prompt = suggestion
                st.rerun()
else:
    st.markdown(f"### {chat['title']}")
    for i, msg in enumerate(messages):
        with st.chat_message(msg["role"], avatar="✨" if msg["role"] == "assistant" else "🙂"):
            st.markdown(msg["content"])
            if msg["role"] == "assistant":
                st.caption(f"{msg.get('model', 'NOVA AI')} · {msg.get('time', '')}")

if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = ""

prompt = st.chat_input("Message NOVA AI…")
if st.session_state.pending_prompt:
    prompt = st.session_state.pending_prompt
    st.session_state.pending_prompt = ""

# Optional voice input using Streamlit's audio recorder.
with st.expander("🎙️ Speak to NOVA", expanded=False):
    audio = st.audio_input("Record your question")
    if audio and st.button("Transcribe and send voice", key="send_voice"):
        client = get_client()
        if not client:
            st.error("Add your Groq API key in Settings or Streamlit Secrets first.")
        else:
            try:
                transcript = client.audio.transcriptions.create(file=("voice.wav", audio.getvalue()), model=STT_MODEL).text
                st.session_state.pending_prompt = transcript
                st.rerun()
            except Exception as exc:
                st.error(f"Voice transcription failed: {exc}")

if prompt:
    client = get_client()
    if not client:
        st.error("NOVA needs a Groq API key. Add it in the sidebar Settings, or set GROQ_API_KEY in Streamlit app Secrets.")
    else:
        user_msg = {"role": "user", "content": prompt, "time": datetime.now().strftime("%I:%M %p")}
        messages.append(user_msg)
        if chat["title"] == "New conversation":
            chat["title"] = prompt[:38] + ("…" if len(prompt) > 38 else "")
        context = retrieve_context(prompt, st.session_state.documents)
        api_messages = [{"role": "system", "content": build_system_prompt(context)}]
        api_messages.extend({"role": m["role"], "content": m["content"]} for m in messages[-30:])
        with st.chat_message("user",avatar="✨"):
            st.markdown(prompt)
        with st.chat_message("assistant", avatar="✨"):
            placeholder = st.empty()
            full = ""
            try:
                stream = client.chat.completions.create(
                    model=MODELS[st.session_state.model_label],
                    messages=api_messages,
                    temperature=st.session_state.temperature,
                    stream=True,
                )
                for part in stream:
                    delta = part.choices[0].delta.content if part.choices else None
                    if delta:
                        full += delta
                        placeholder.markdown(full + "▌")
                placeholder.markdown(full)
                messages.append({"role": "assistant", "content": full, "model": st.session_state.model_label, "time": datetime.now().strftime("%I:%M %p")})
                chat["messages"] = messages
            except Exception as exc:
                messages.pop()
                st.error(f"The AI request failed: {exc}")
        st.rerun()

if messages:
    st.markdown("---")
    exp1, exp2 = st.columns([1, 5])
    with exp1:
        transcript = "\n\n".join(("You: " if m["role"] == "user" else "NOVA AI: ") + m["content"] for m in messages)
        st.download_button("↓ Export chat", transcript, file_name="nova_conversation.txt", mime="text/plain", use_container_width=True)
    with exp2:
        st.caption("Your chats and uploaded files are held in this browser session in this Streamlit edition.")
