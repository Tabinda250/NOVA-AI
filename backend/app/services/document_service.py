import hashlib
from io import BytesIO
from pathlib import Path
import re
import uuid

import docx
import numpy as np
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.document import Document, DocumentChunk
from app.services.ai_service import create_openai_client, is_openai_configured

MIME_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
LOCAL_EMBEDDING_DIM = 256


def sanitize_filename(filename: str) -> str:
    base = Path(filename or "document").name
    cleaned = re.sub(r"[^\w.\- ]+", "_", base).strip()
    return cleaned or "document"


def extract_text_from_bytes(data: bytes, extension: str) -> str:
    ext = extension.lower()
    if ext == ".txt":
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return data.decode("latin-1", errors="ignore")

    if ext == ".pdf":
        reader = PdfReader(BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(p.strip() for p in pages if p.strip())

    if ext == ".docx":
        document = docx.Document(BytesIO(data))
        blocks: list[str] = []
        for para in document.paragraphs:
            if para.text.strip():
                blocks.append(para.text.strip())
        for table in document.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    blocks.append(" | ".join(cells))
        return "\n\n".join(blocks)

    raise ValueError(f"Unsupported file extension: {ext}")


def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 180) -> list[str]:
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized:
        return []
    if len(normalized) <= chunk_size:
        return [normalized]

    chunks: list[str] = []
    step = max(chunk_size - overlap, 100)
    start = 0
    while start < len(normalized):
        end = min(start + chunk_size, len(normalized))
        chunk = normalized[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(normalized):
            break
        start += step
    return chunks


def compute_local_embeddings(texts: list[str], dim: int = LOCAL_EMBEDDING_DIM) -> list[list[float]]:
    """Deterministic L2-normalized word + character-trigram hashing vectors for zero-cost RAG."""
    vectors: list[list[float]] = []
    for text in texts:
        vec = np.zeros(dim, dtype=np.float32)
        words = re.findall(r"[a-z0-9]{2,}", text.lower())
        features: list[str] = []
        for w in words:
            features.append(f"w:{w}")
            if len(w) >= 4:
                for i in range(len(w) - 2):
                    features.append(f"c:{w[i:i+3]}")
        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        vectors.append(vec.tolist())
    return vectors


async def create_embeddings(texts: list[str], settings: Settings | None = None) -> list[list[float]]:
    cfg = settings or get_settings()
    if is_openai_configured(cfg) and (cfg.ai_provider or "auto").strip().lower() != "groq":
        try:
            client = create_openai_client(cfg)
            response = await client.embeddings.create(
                model=cfg.openai_embedding_model,
                input=texts,
            )
            return [item.embedding for item in response.data]
        except Exception:
            # Fall back to deterministic local embeddings when OpenAI quota/network is unavailable
            pass
    return compute_local_embeddings(texts)


def save_uploaded_bytes(
    *,
    data: bytes,
    user_id: str,
    document_id: str,
    extension: str,
    settings: Settings,
) -> Path:
    base_dir = Path(settings.upload_dir).resolve()
    user_dir = (base_dir / user_id).resolve()
    if not user_dir.is_relative_to(base_dir):
        raise ValueError("Invalid upload path.")
    user_dir.mkdir(parents=True, exist_ok=True)
    target = (user_dir / f"{document_id}{extension}").resolve()
    if not target.is_relative_to(user_dir):
        raise ValueError("Invalid target filename.")
    target.write_bytes(data)
    return target


def remove_stored_file(storage_path: str) -> None:
    try:
        path = Path(storage_path)
        if path.is_file():
            path.unlink()
    except OSError:
        pass


def _cosine_similarity(query_vec: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    q_norm = np.linalg.norm(query_vec)
    m_norms = np.linalg.norm(matrix, axis=1)
    denom = np.where((q_norm * m_norms) == 0, 1e-12, q_norm * m_norms)
    return (matrix @ query_vec) / denom


async def retrieve_relevant_chunks(
    *,
    db: Session,
    user_id: str,
    query: str,
    document_ids: list[str] | None = None,
    top_k: int | None = None,
    settings: Settings | None = None,
) -> list[str]:
    cfg = settings or get_settings()
    k = top_k or cfg.rag_top_k

    stmt = (
        select(DocumentChunk, Document.filename)
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(
            DocumentChunk.user_id == user_id,
            Document.user_id == user_id,
            Document.status == "ready",
        )
    )
    if document_ids:
        stmt = stmt.where(DocumentChunk.document_id.in_(document_ids))

    rows = db.execute(stmt).all()
    if not rows:
        return []

    valid_rows = [(chunk, fname) for chunk, fname in rows if chunk.embedding]
    if not valid_rows:
        return []

    sample_dim = len(valid_rows[0][0].embedding)
    if sample_dim == LOCAL_EMBEDDING_DIM:
        query_vec = np.asarray(compute_local_embeddings([query])[0], dtype=np.float32)
    else:
        query_embeddings = await create_embeddings([query], settings=cfg)
        query_vec = np.asarray(query_embeddings[0], dtype=np.float32)

    same_dim_rows = [(c, fn) for c, fn in valid_rows if len(c.embedding) == len(query_vec)]
    if not same_dim_rows:
        return []

    matrix = np.asarray([chunk.embedding for chunk, _ in same_dim_rows], dtype=np.float32)
    scores = _cosine_similarity(query_vec, matrix)
    top_indices = np.argsort(scores)[::-1][:k]

    excerpts: list[str] = []
    for idx in top_indices:
        score = float(scores[idx])
        if score < 0.12 and not document_ids:
            continue
        chunk, filename = same_dim_rows[int(idx)]
        excerpts.append(f"[Document: {filename}]\n{chunk.content}")
    return excerpts


def generate_document_id() -> str:
    return str(uuid.uuid4())
