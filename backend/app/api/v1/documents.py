from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import ActorContext, get_active_actor
from app.core.config import get_settings
from app.core.rate_limit import client_identifier, rate_limiter
from app.db.session import get_db
from app.models.chat import Conversation
from app.models.document import Document, DocumentChunk
from app.schemas.document import DocumentRead
from app.services.document_service import (
    MIME_BY_EXTENSION,
    chunk_text,
    create_embeddings,
    extract_text_from_bytes,
    generate_document_id,
    remove_stored_file,
    sanitize_filename,
    save_uploaded_bytes,
)
from app.services.guest_store import ensure_db_guest_user, guest_store

router = APIRouter(prefix="/documents", tags=["documents"])
settings = get_settings()


@router.get("", response_model=list[DocumentRead])
def list_documents(
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> list[DocumentRead]:
    if actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings):
        return [DocumentRead.model_validate(d) for d in guest_store.list_documents(actor.user_id)]

    docs = db.scalars(
        select(Document)
        .where(Document.user_id == actor.user_id)
        .order_by(desc(Document.created_at))
    ).all()
    return [DocumentRead.model_validate(d) for d in docs]


@router.post("/upload", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    conversation_id: str | None = Form(default=None),
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> DocumentRead:
    rate_limiter.check(
        f"upload:{client_identifier(request, actor.user_id)}",
        settings.rate_limit_upload_per_minute,
    )
    safe_name = sanitize_filename(file.filename or "document")
    extension = Path(safe_name).suffix.lower()
    allowed_exts = {e.strip().lower() for e in settings.allowed_upload_extensions.split(",") if e.strip()}
    if extension not in allowed_exts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{extension}'. Allowed: {', '.join(sorted(allowed_exts))}.",
        )

    use_guest_store = bool(
        actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings)
    )

    if conversation_id:
        if use_guest_store:
            conv = guest_store.get_conversation(conversation_id, actor.user_id)
        else:
            conv = db.scalar(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.user_id == actor.user_id,
                )
            )
        if not conv:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target conversation not found.",
            )

    raw_bytes = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.max_upload_size_mb} MB.",
        )

    try:
        extracted_text = extract_text_from_bytes(raw_bytes, extension)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not extract text from file: {exc}",
        ) from exc

    chunks = chunk_text(
        extracted_text,
        chunk_size=settings.rag_chunk_size,
        overlap=settings.rag_chunk_overlap,
    )
    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No readable text content found in the uploaded document.",
        )

    try:
        embeddings = await create_embeddings(chunks, settings=settings)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to generate document embeddings from OpenAI.",
        ) from exc

    doc_id = generate_document_id()
    stored_path = save_uploaded_bytes(
        data=raw_bytes,
        user_id=actor.user_id,
        document_id=doc_id,
        extension=extension,
        settings=settings,
    )
    mime_type = file.content_type or MIME_BY_EXTENSION.get(extension, "application/octet-stream")

    if use_guest_store:
        guest_doc = guest_store.add_document(
            doc_id=doc_id,
            user_id=actor.user_id,
            conversation_id=conversation_id,
            filename=safe_name,
            mime_type=mime_type,
            file_size=len(raw_bytes),
            storage_path=str(stored_path),
            chunks=chunks,
            embeddings=embeddings,
        )
        return DocumentRead.model_validate(guest_doc)

    doc = Document(
        id=doc_id,
        user_id=actor.user_id,
        conversation_id=conversation_id,
        filename=safe_name,
        mime_type=mime_type,
        file_size=len(raw_bytes),
        storage_path=str(stored_path),
        status="ready",
        chunk_count=len(chunks),
    )
    db.add(doc)
    db.flush()

    for index, (chunk_str, vector) in enumerate(zip(chunks, embeddings)):
        db.add(
            DocumentChunk(
                document_id=doc.id,
                user_id=actor.user_id,
                chunk_index=index,
                content=chunk_str,
                embedding=vector,
            )
        )

    db.commit()
    db.refresh(doc)
    return DocumentRead.model_validate(doc)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: str,
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> None:
    if actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings):
        storage_path = guest_store.delete_document(document_id, actor.user_id)
        if not storage_path:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
        remove_stored_file(storage_path)
        return

    doc = db.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == actor.user_id)
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    storage_path = doc.storage_path
    db.delete(doc)
    db.commit()
    remove_stored_file(storage_path)
