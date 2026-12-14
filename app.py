import io
import re
import uuid
from datetime import datetime

import streamlit as st
from openai import OpenAI
from pypdf import PdfReader
from docx import Document as DocxDocument


# ------------------------------------------------------------
# NOVA AI CONFIGURATION
# ------------------------------------------------------------

MODELS = {
    "GPT-OSS 120B": "openai/gpt-oss-120b",
    "GPT-OSS 20B": "openai/gpt-oss-20b",
    "Qwen 3.8 27B": "qwen/qwen3.8-27b",
}
STT_MODEL = "whisper-large-v3-turbo"

st.set_page_config(
    page_title="NOVA AI",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ------------------------------------------------------------
# CUSTOM DESIGN
# ------------------------------------------------------------

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');

    :root {
        --nova-bg: #0b0d12;
        --nova-panel: #12151d;
        --nova-card: #181c27;
        --nova-line: rgba(255,255,255,.09);
        --nova-muted: #9aa3b5;
        --nova-accent: #8b83ff;
    }

    html, body, [class*="css"] {
        font-family: 'DM Sans', sans-serif;
    }

    .stApp {
        background:
            radial-gradient(ellipse at 50% -15%, rgba(102,91,255,.15), transparent 42%),
            var(--nova-bg);
        color: #f4f5fb;
    }

    [data-testid="stSidebar"] {
        background: #10131b;
        border-right: 1px solid var(--nova-line);
    }

    .nova-brand {
        font-family: 'Space Grotesk', sans-serif;
        font-size: 25px;
        font-weight: 700;
        letter-spacing: 2px;
        margin: 5px 0 2px;
    }

    .nova-sub {
        color: var(--nova-muted);
        font-size: 12px;
        letter-spacing: 1.8px;
        text-transform: uppercase;
    }

    .hero {
        padding: 54px 18px 25px;
        text-align: center;
    }

    .hero-mark {
        font-size: 12px;
        letter-spacing: 4px;
        color: #aaa5ff;
        text-transform: uppercase;
        font-weight: 700;
    }

    .hero h1 {
        font-family: 'Space Grotesk', sans-serif;
        font-size: clamp(38px, 6vw, 64px);
        line-height: 1.05;
