    .stTextArea textarea,
    .stSelectbox div[data-baseweb="select"] {
        background: #171b25 !important;
        border-color: var(--nova-line) !important;
        border-radius: 10px !important;
    }

    div[data-testid="stMetric"] {
        background: var(--nova-card);
        padding: 14px;
        border: 1px solid var(--nova-line);
        border-radius: 13px;
    }

    hr {
        border-color: var(--nova-line) !important;
    }

    .small-muted {
        color: var(--nova-muted);
        font-size: 12px;
    }

    .stChatInput textarea {
        background: #171b25 !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ------------------------------------------------------------
# SESSION STATE
# ------------------------------------------------------------

def init_state():
    defaults = {
        "chats": {},
        "active_chat": None,
        "documents": [],
        "api_key": "",
        "model_label": "GPT-OSS 120B",
        "temperature": 0.7,
        "response_style": "Balanced",
        "system_instructions": "",
        "pending_prompt": "",
        "show_profile": False,
        "profile_name": "",
        "profile_email": "",
        "profile_about": "",
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def new_chat():
    chat_id = str(uuid.uuid4())
    st.session_state.chats[chat_id] = {
        "title": "New conversation",
        "messages": [],
        "created": datetime.now().strftime("%d %b %Y, %I:%M %p"),
    }
    st.session_state.active_chat = chat_id


def get_client():
    key = st.session_state.api_key.strip()

    if not key:
        try:
            key = st.secrets.get("GROQ_API_KEY", "").strip()
        except Exception:
            key = ""

    if not key:
        return None

    return OpenAI(
        api_key=key,
        base_url="https://api.groq.com/openai/v1",
    )


# ------------------------------------------------------------
# DOCUMENT PROCESSING
# ------------------------------------------------------------

def extract_file(upload):
    name = upload.name
    raw = upload.getvalue()
    extension = name.lower().rsplit(".", 1)[-1]

    if extension == "txt":
        return raw.decode("utf-8", errors="replace")

    if extension == "pdf":
        reader = PdfReader(io.BytesIO(raw))
        return "\n".join(
            page.extract_text() or "" for page in reader.pages
        )

    if extension == "docx":
        document = DocxDocument(io.BytesIO(raw))
        pieces = [
            paragraph.text
            for paragraph in document.paragraphs
            if paragraph.text.strip()
        ]

        for table in document.tables:
            for row in table.rows:
                pieces.append(
                    " | ".join(cell.text.strip() for cell in row.cells)
                )

        return "\n".join(pieces)

    raise ValueError("Supported formats are PDF, TXT and DOCX.")


def split_chunks(text, size=1000, overlap=180):
    text = re.sub(r"\s+", " ", text).strip()

    if not text:
        return []

    step = max(1, size - overlap)
    return [
        text[index:index + size]
        for index in range(0, len(text), step)
    ]


def retrieve_context(query, documents, top_k=4):
    query_terms = set(re.findall(r"[a-z0-9]{2,}", query.lower()))
    scored_chunks = []

    for document in documents:
        for chunk in document["chunks"]:
            chunk_terms = set(re.findall(r"[a-z0-9]{2,}", chunk.lower()))

            if not query_terms or not chunk_terms:
                continue

            score = len(query_terms & chunk_terms) / (
                len(query_terms) ** 0.5 * len(chunk_terms) ** 0.5
            )

            if score > 0:
                scored_chunks.append(
                    (score, document["name"], chunk)
                )

    scored_chunks.sort(key=lambda item: item[0], reverse=True)

    return [
        f"[Document: {name}]\n{chunk}"
