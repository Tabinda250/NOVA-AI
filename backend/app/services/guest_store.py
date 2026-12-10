from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading
import time
import uuid

import numpy as np
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.user import User, UserPreference

settings = get_settings()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _parse_dt(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


@dataclass
class GuestPreferenceRecord:
    user_id: str
    theme: str = "dark"
    default_model: str = settings.effective_default_model
    system_instructions: str = ""
    temperature: float = 0.7
    response_style: str = "balanced"
    voice_name: str = "nova"
    auto_speak: bool = False


@dataclass
class GuestMessageRecord:
    id: str
    conversation_id: str
    role: str
    content: str
    model: str | None = None
    feedback: str | None = None
    attachments_meta: list[dict] | None = None
    created_at: datetime = field(default_factory=utcnow)


@dataclass
class GuestConversationRecord:
    id: str
    user_id: str
    title: str
    model: str
    system_prompt_override: str | None = None
    memory_summary: str | None = None
    is_pinned: bool = False
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
    messages: list[GuestMessageRecord] = field(default_factory=list)


@dataclass
class GuestDocumentChunkRecord:
    id: str
    document_id: str
    user_id: str
    chunk_index: int
    content: str
    embedding: list[float]


@dataclass
class GuestDocumentRecord:
    id: str
    user_id: str
    conversation_id: str | None
    filename: str
    mime_type: str
    file_size: int
    storage_path: str
    status: str
    chunk_count: int
    created_at: datetime = field(default_factory=utcnow)
    chunks: list[GuestDocumentChunkRecord] = field(default_factory=list)


class GuestWorkspaceStore:
    """SQLite-backed isolated guest store that persists across backend restarts."""

    def __init__(self, db_path: str | None = None) -> None:
        self._lock = threading.Lock()
        self._db_path = db_path or settings.guest_storage_path
        self._conn: sqlite3.Connection | None = None
        self._init_db()

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def _init_db(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

        if self._db_path != ":memory:":
            target = Path(self._db_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(target), check_same_thread=False)
            conn.execute("PRAGMA journal_mode=WAL")
        else:
            conn = sqlite3.connect(":memory:", check_same_thread=False)

        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS guest_preferences (
                user_id TEXT PRIMARY KEY,
                theme TEXT NOT NULL,
                default_model TEXT NOT NULL,
                system_instructions TEXT NOT NULL,
                temperature REAL NOT NULL,
                response_style TEXT NOT NULL,
                voice_name TEXT NOT NULL,
                auto_speak INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS guest_conversations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                model TEXT NOT NULL,
                system_prompt_override TEXT,
                memory_summary TEXT,
                is_pinned INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ix_guest_conv_user ON guest_conversations(user_id);

            CREATE TABLE IF NOT EXISTS guest_messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL REFERENCES guest_conversations(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                model TEXT,
                feedback TEXT,
                attachments_meta TEXT,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ix_guest_msg_conv ON guest_messages(conversation_id);

            CREATE TABLE IF NOT EXISTS guest_documents (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                conversation_id TEXT,
                filename TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                storage_path TEXT NOT NULL,
                status TEXT NOT NULL,
                chunk_count INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ix_guest_doc_user ON guest_documents(user_id);

            CREATE TABLE IF NOT EXISTS guest_document_chunks (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL REFERENCES guest_documents(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL,
                chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL,
                embedding TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ix_guest_chunk_doc ON guest_document_chunks(document_id);
            """
        )
        conn.commit()
        self._conn = conn

    def reconfigure(self, db_path: str) -> None:
        with self._lock:
            self._db_path = db_path
            self._init_db()

    def _require_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._init_db()
        assert self._conn is not None
        return self._conn

    def _row_to_pref(self, row: sqlite3.Row) -> GuestPreferenceRecord:
        return GuestPreferenceRecord(
            user_id=row["user_id"],
            theme=row["theme"],
            default_model=row["default_model"],
            system_instructions=row["system_instructions"],
            temperature=float(row["temperature"]),
            response_style=row["response_style"],
            voice_name=row["voice_name"],
            auto_speak=bool(row["auto_speak"]),
        )

    def _load_messages_for_conv(self, conn: sqlite3.Connection, conv_id: str) -> list[GuestMessageRecord]:
        rows = conn.execute(
            "SELECT * FROM guest_messages WHERE conversation_id = ? ORDER BY created_at ASC, rowid ASC",
            (conv_id,),
        ).fetchall()
        return [
            GuestMessageRecord(
                id=r["id"],
                conversation_id=r["conversation_id"],
                role=r["role"],
                content=r["content"],
                model=r["model"],
                feedback=r["feedback"],
                attachments_meta=json.loads(r["attachments_meta"]) if r["attachments_meta"] else None,
                created_at=_parse_dt(r["created_at"]),
            )
            for r in rows
        ]

    def _row_to_conv(self, conn: sqlite3.Connection, row: sqlite3.Row) -> GuestConversationRecord:
        return GuestConversationRecord(
            id=row["id"],
            user_id=row["user_id"],
            title=row["title"],
            model=row["model"],
            system_prompt_override=row["system_prompt_override"],
            memory_summary=row["memory_summary"],
            is_pinned=bool(row["is_pinned"]),
            created_at=_parse_dt(row["created_at"]),
            updated_at=_parse_dt(row["updated_at"]),
            messages=self._load_messages_for_conv(conn, row["id"]),
        )

    def get_preferences(self, user_id: str) -> GuestPreferenceRecord:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute(
                "SELECT * FROM guest_preferences WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            if row:
                return self._row_to_pref(row)
            pref = GuestPreferenceRecord(user_id=user_id, default_model=get_settings().effective_default_model)
            conn.execute(
                """
                INSERT INTO guest_preferences
                (user_id, theme, default_model, system_instructions, temperature, response_style, voice_name, auto_speak)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pref.user_id,
                    pref.theme,
                    pref.default_model,
                    pref.system_instructions,
                    pref.temperature,
                    pref.response_style,
                    pref.voice_name,
                    int(pref.auto_speak),
                ),
            )
            conn.commit()
            return pref

    def update_preferences(self, user_id: str, updates: dict) -> GuestPreferenceRecord:
        current = self.get_preferences(user_id)
        for k, v in updates.items():
            if hasattr(current, k):
                setattr(current, k, v)
        with self._lock:
            conn = self._require_conn()
            conn.execute(
                """
                UPDATE guest_preferences
                SET theme = ?, default_model = ?, system_instructions = ?, temperature = ?,
                    response_style = ?, voice_name = ?, auto_speak = ?
                WHERE user_id = ?
                """,
                (
                    current.theme,
                    current.default_model,
                    current.system_instructions,
                    current.temperature,
                    current.response_style,
                    current.voice_name,
                    int(current.auto_speak),
                    user_id,
                ),
            )
            conn.commit()
            return current

    def list_conversations(self, user_id: str, q: str | None = None) -> list[GuestConversationRecord]:
        with self._lock:
            conn = self._require_conn()
            rows = conn.execute(
                "SELECT * FROM guest_conversations WHERE user_id = ? ORDER BY is_pinned DESC, updated_at DESC",
                (user_id,),
            ).fetchall()
            convs = [self._row_to_conv(conn, r) for r in rows]
            if q and q.strip():
                needle = q.strip().lower()
                convs = [
                    c
                    for c in convs
                    if needle in c.title.lower()
                    or any(needle in (m.content or "").lower() for m in c.messages)
                ]
            return convs

    def create_conversation(
        self,
        user_id: str,
        title: str,
        model: str,
        system_prompt_override: str | None = None,
    ) -> GuestConversationRecord:
        with self._lock:
            conn = self._require_conn()
            now = utcnow()
            conv = GuestConversationRecord(
                id=str(uuid.uuid4()),
                user_id=user_id,
                title=title,
                model=model,
                system_prompt_override=system_prompt_override,
                created_at=now,
                updated_at=now,
            )
            conn.execute(
                """
                INSERT INTO guest_conversations
                (id, user_id, title, model, system_prompt_override, memory_summary, is_pinned, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    conv.id,
                    conv.user_id,
                    conv.title,
                    conv.model,
                    conv.system_prompt_override,
                    conv.memory_summary,
                    int(conv.is_pinned),
                    _iso(conv.created_at),
                    _iso(conv.updated_at),
                ),
            )
            conn.commit()
            return conv

    def get_conversation(self, conv_id: str, user_id: str) -> GuestConversationRecord | None:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute(
                "SELECT * FROM guest_conversations WHERE id = ? AND user_id = ?",
                (conv_id, user_id),
            ).fetchone()
            if not row:
                return None
            return self._row_to_conv(conn, row)

    def update_conversation(self, conv_id: str, user_id: str, updates: dict) -> GuestConversationRecord | None:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute(
                "SELECT * FROM guest_conversations WHERE id = ? AND user_id = ?",
                (conv_id, user_id),
            ).fetchone()
            if not row:
                return None
            conv = self._row_to_conv(conn, row)
            for k, v in updates.items():
                if hasattr(conv, k):
                    setattr(conv, k, v)
            conv.updated_at = utcnow()
            conn.execute(
                """
                UPDATE guest_conversations
                SET title = ?, model = ?, system_prompt_override = ?, memory_summary = ?, is_pinned = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (
                    conv.title,
                    conv.model,
                    conv.system_prompt_override,
                    conv.memory_summary,
                    int(conv.is_pinned),
                    _iso(conv.updated_at),
                    conv_id,
                    user_id,
                ),
            )
            conn.commit()
            return conv

    def delete_conversation(self, conv_id: str, user_id: str) -> bool:
        with self._lock:
            conn = self._require_conn()
            cur = conn.execute(
                "DELETE FROM guest_conversations WHERE id = ? AND user_id = ?",
                (conv_id, user_id),
            )
            conn.commit()
            return cur.rowcount > 0

    def add_message(
        self,
        *,
        conv_id: str,
        user_id: str,
        role: str,
        content: str,
        model: str | None = None,
        attachments_meta: list[dict] | None = None,
        message_id: str | None = None,
        auto_title: str | None = None,
    ) -> GuestMessageRecord | None:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute(
                "SELECT id, title, model FROM guest_conversations WHERE id = ? AND user_id = ?",
                (conv_id, user_id),
            ).fetchone()
            if not row:
                return None
            now = utcnow()
            msg = GuestMessageRecord(
                id=message_id or str(uuid.uuid4()),
                conversation_id=conv_id,
                role=role,
                content=content,
                model=model,
                attachments_meta=attachments_meta,
                created_at=now,
            )
            conn.execute(
                """
                INSERT INTO guest_messages
                (id, conversation_id, role, content, model, feedback, attachments_meta, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    msg.id,
                    msg.conversation_id,
                    msg.role,
                    msg.content,
                    msg.model,
                    msg.feedback,
                    json.dumps(msg.attachments_meta) if msg.attachments_meta else None,
                    _iso(msg.created_at),
                ),
            )
            new_title = auto_title if auto_title else row["title"]
            new_model = model if model else row["model"]
            conn.execute(
                "UPDATE guest_conversations SET updated_at = ?, title = ?, model = ? WHERE id = ?",
                (_iso(now), new_title, new_model, conv_id),
            )
            conn.commit()
            return msg

    def pop_trailing_assistant_messages(self, conv_id: str, user_id: str) -> bool:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute(
                "SELECT id FROM guest_conversations WHERE id = ? AND user_id = ?",
                (conv_id, user_id),
            ).fetchone()
            if not row:
                return False
            msgs = conn.execute(
                "SELECT id, role FROM guest_messages WHERE conversation_id = ? ORDER BY created_at ASC, rowid ASC",
                (conv_id,),
            ).fetchall()
            to_delete: list[str] = []
            for m in reversed(msgs):
                if m["role"] == "assistant":
                    to_delete.append(m["id"])
                else:
                    break
            if to_delete:
                conn.executemany("DELETE FROM guest_messages WHERE id = ?", [(mid,) for mid in to_delete])
                conn.commit()
            return True

    def update_message_feedback(self, message_id: str, user_id: str, feedback: str | None) -> bool:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute(
                """
                SELECT m.id FROM guest_messages m
                JOIN guest_conversations c ON m.conversation_id = c.id
                WHERE m.id = ? AND c.user_id = ?
                """,
                (message_id, user_id),
            ).fetchone()
            if not row:
                return False
            conn.execute("UPDATE guest_messages SET feedback = ? WHERE id = ?", (feedback, message_id))
            conn.commit()
            return True

    def list_documents(self, user_id: str) -> list[GuestDocumentRecord]:
        with self._lock:
            conn = self._require_conn()
            rows = conn.execute(
                "SELECT * FROM guest_documents WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
            return [
                GuestDocumentRecord(
                    id=r["id"],
                    user_id=r["user_id"],
                    conversation_id=r["conversation_id"],
                    filename=r["filename"],
                    mime_type=r["mime_type"],
                    file_size=int(r["file_size"]),
                    storage_path=r["storage_path"],
                    status=r["status"],
                    chunk_count=int(r["chunk_count"]),
                    created_at=_parse_dt(r["created_at"]),
                )
                for r in rows
            ]

    def get_documents_by_ids(self, user_id: str, doc_ids: list[str]) -> list[GuestDocumentRecord]:
        if not doc_ids:
            return []
        with self._lock:
            conn = self._require_conn()
            placeholders = ",".join("?" for _ in doc_ids)
            rows = conn.execute(
                f"SELECT * FROM guest_documents WHERE user_id = ? AND id IN ({placeholders})",
                [user_id, *doc_ids],
            ).fetchall()
            return [
                GuestDocumentRecord(
                    id=r["id"],
                    user_id=r["user_id"],
                    conversation_id=r["conversation_id"],
                    filename=r["filename"],
                    mime_type=r["mime_type"],
                    file_size=int(r["file_size"]),
                    storage_path=r["storage_path"],
                    status=r["status"],
                    chunk_count=int(r["chunk_count"]),
                    created_at=_parse_dt(r["created_at"]),
                )
                for r in rows
            ]

    def add_document(
        self,
        *,
        doc_id: str,
        user_id: str,
        conversation_id: str | None,
        filename: str,
        mime_type: str,
        file_size: int,
        storage_path: str,
        chunks: list[str],
        embeddings: list[list[float]],
    ) -> GuestDocumentRecord:
        with self._lock:
            conn = self._require_conn()
            now = utcnow()
            doc = GuestDocumentRecord(
                id=doc_id,
                user_id=user_id,
                conversation_id=conversation_id,
                filename=filename,
                mime_type=mime_type,
                file_size=file_size,
                storage_path=storage_path,
                status="ready",
                chunk_count=len(chunks),
                created_at=now,
            )
            conn.execute(
                """
                INSERT INTO guest_documents
                (id, user_id, conversation_id, filename, mime_type, file_size, storage_path, status, chunk_count, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc.id,
                    doc.user_id,
                    doc.conversation_id,
                    doc.filename,
                    doc.mime_type,
                    doc.file_size,
                    doc.storage_path,
                    doc.status,
                    doc.chunk_count,
                    _iso(doc.created_at),
                ),
            )
            for idx, (chunk_str, vec) in enumerate(zip(chunks, embeddings)):
                conn.execute(
                    """
                    INSERT INTO guest_document_chunks (id, document_id, user_id, chunk_index, content, embedding)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (str(uuid.uuid4()), doc.id, user_id, idx, chunk_str, json.dumps(vec)),
                )
            conn.commit()
            return doc

    def delete_document(self, doc_id: str, user_id: str) -> str | None:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute(
                "SELECT storage_path FROM guest_documents WHERE id = ? AND user_id = ?",
                (doc_id, user_id),
            ).fetchone()
            if not row:
                return None
            path = row["storage_path"]
            conn.execute("DELETE FROM guest_documents WHERE id = ? AND user_id = ?", (doc_id, user_id))
            conn.commit()
            return path

    def get_embedding_dim(
        self,
        *,
        user_id: str,
        document_ids: list[str] | None = None,
    ) -> int | None:
        with self._lock:
            conn = self._require_conn()
            sql = (
                "SELECT c.embedding FROM guest_document_chunks c "
                "JOIN guest_documents d ON c.document_id = d.id "
                "WHERE c.user_id = ? AND d.user_id = ? AND d.status = 'ready'"
            )
            params: list[object] = [user_id, user_id]
            if document_ids:
                placeholders = ",".join("?" for _ in document_ids)
                sql += f" AND c.document_id IN ({placeholders})"
                params.extend(document_ids)
            sql += " LIMIT 1"
            row = conn.execute(sql, params).fetchone()
        if not row or not row["embedding"]:
            return None
        emb = json.loads(row["embedding"])
        return len(emb) if emb else None

    def search_chunks(
        self,
        *,
        user_id: str,
        query_vec: np.ndarray,
        document_ids: list[str] | None = None,
        top_k: int = 5,
    ) -> list[str]:
        with self._lock:
            conn = self._require_conn()
            sql = (
                "SELECT d.filename, c.content, c.embedding FROM guest_document_chunks c "
                "JOIN guest_documents d ON c.document_id = d.id "
                "WHERE c.user_id = ? AND d.user_id = ? AND d.status = 'ready'"
            )
            params: list[object] = [user_id, user_id]
            if document_ids:
                placeholders = ",".join("?" for _ in document_ids)
                sql += f" AND c.document_id IN ({placeholders})"
                params.extend(document_ids)
            rows = conn.execute(sql, params).fetchall()

        if not rows:
            return []

        expected_dim = len(query_vec)
        candidates: list[tuple[str, str, list[float]]] = []
        for r in rows:
            emb = json.loads(r["embedding"]) if r["embedding"] else []
            if emb and len(emb) == expected_dim:
                candidates.append((r["filename"], r["content"], emb))
        if not candidates:
            return []

        matrix = np.asarray([emb for _, _, emb in candidates], dtype=np.float32)
        q_norm = np.linalg.norm(query_vec)
        m_norms = np.linalg.norm(matrix, axis=1)
        denom = np.where((q_norm * m_norms) == 0, 1e-12, q_norm * m_norms)
        scores = (matrix @ query_vec) / denom
        top_indices = np.argsort(scores)[::-1][:top_k]

        results: list[str] = []
        for idx in top_indices:
            score = float(scores[idx])
            if score < 0.12 and not document_ids:
                continue
            filename, content, _ = candidates[int(idx)]
            results.append(f"[Document: {filename}]\n{content}")
        return results

    def reset(self) -> None:
        with self._lock:
            conn = self._require_conn()
            conn.execute("DELETE FROM guest_document_chunks")
            conn.execute("DELETE FROM guest_documents")
            conn.execute("DELETE FROM guest_messages")
            conn.execute("DELETE FROM guest_conversations")
            conn.execute("DELETE FROM guest_preferences")
            conn.commit()


guest_store = GuestWorkspaceStore()

_pg_probe_lock = threading.Lock()
_pg_probe_result = False
_pg_probe_expires_at = 0.0
_PG_PROBE_TTL_SECONDS = 60.0


def reset_postgres_probe_cache() -> None:
    global _pg_probe_result, _pg_probe_expires_at
    with _pg_probe_lock:
        _pg_probe_result = False
        _pg_probe_expires_at = 0.0


def pg_probe_timeout_seconds(db_url: str, configured: int = 3) -> int:
    lowered = (db_url or "").lower()
    if "@localhost" in lowered or "@127.0.0.1" in lowered or "@[::1]" in lowered:
        return 1
    return max(2, min(configured, 4))


def should_use_postgres_for_guest(cfg: Settings | None = None) -> bool:
    """Use managed/running PostgreSQL for guest persistence when available; else persistent local SQLite."""
    global _pg_probe_result, _pg_probe_expires_at
    s = cfg or get_settings()
    mode = (s.guest_storage_mode or "auto").strip().lower()
    if mode == "local":
        return False
    db_url = s.normalized_database_url
    if not db_url.startswith("postgresql"):
        return False

    now = time.monotonic()
    with _pg_probe_lock:
        if now < _pg_probe_expires_at:
            return _pg_probe_result

    reachable = False
    try:
        import psycopg

        raw_url = db_url.replace("postgresql+psycopg://", "postgresql://", 1)
        timeout_s = pg_probe_timeout_seconds(db_url, s.db_connect_timeout_seconds)
        with psycopg.connect(raw_url, connect_timeout=timeout_s) as conn:
            conn.execute("SELECT 1")
        reachable = True
    except Exception:
        reachable = False

    with _pg_probe_lock:
        _pg_probe_result = reachable
        _pg_probe_expires_at = time.monotonic() + _PG_PROBE_TTL_SECONDS
    return reachable


def ensure_db_guest_user(db: Session, user_id: str, name: str, email: str, cfg: Settings | None = None) -> bool:
    """Ensure guest user row exists in PostgreSQL when PostgreSQL is reachable."""
    s = cfg or get_settings()
    if not should_use_postgres_for_guest(s):
        return False
    try:
        user = db.get(User, user_id)
        if not user:
            user = User(
                id=user_id,
                email=email,
                name=name,
                password_hash="!guest-no-password-login",
                is_active=True,
            )
            db.add(user)
            db.flush()
            db.add(UserPreference(user_id=user_id, default_model=s.effective_default_model))
            db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return db.get(User, user_id) is not None
    except OperationalError:
        db.rollback()
        return False
