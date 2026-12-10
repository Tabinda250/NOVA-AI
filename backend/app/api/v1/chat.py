from collections.abc import AsyncIterator
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
import numpy as np
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import ActorContext, get_active_actor
from app.core.config import get_settings
from app.core.rate_limit import client_identifier, rate_limiter
from app.db.session import get_db
from app.models.chat import Conversation, Message
from app.models.document import Document
from app.models.user import UserPreference
from app.schemas.chat import ChatStreamRequest, RegenerateRequest
from app.services.ai_service import (
    build_chat_messages,
    build_rolling_memory_summary,
    build_system_prompt,
    derive_conversation_title,
    stream_ai_completion,
)
from app.services.document_service import (
    LOCAL_EMBEDDING_DIM,
    compute_local_embeddings,
    create_embeddings,
    retrieve_relevant_chunks,
)
from app.services.guest_store import ensure_db_guest_user, guest_store

router = APIRouter(tags=["chat"])
settings = get_settings()


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _resolve_model(requested_model: str | None, fallback_model: str) -> str:
    allowed = settings.all_supported_models
    candidate = (requested_model or fallback_model or settings.effective_default_model).strip()
    if allowed and candidate not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Model '{candidate}' is not enabled on this server.",
        )
    return candidate


def _load_owned_conversation(db: Session, conversation_id: str, user_id: str) -> Conversation:
    conv = db.scalar(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id, Conversation.user_id == user_id)
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return conv


async def _run_sse_generation(
    *,
    request: Request,
    db_bind: Engine | None,
    use_guest_store: bool,
    conversation_id: str,
    user_id: str,
    model: str,
    temperature: float,
    openai_messages: list[dict[str, str]],
    user_message_id: str | None = None,
    auto_title: str | None = None,
) -> AsyncIterator[str]:
    assistant_message_id = str(uuid.uuid4())
    yield _sse_event(
        "start",
        {
            "user_message_id": user_message_id,
            "assistant_message_id": assistant_message_id,
        },
    )

    accumulated: list[str] = []
    stream_error: str | None = None

    try:
        async for delta in stream_ai_completion(
            model=model,
            messages=openai_messages,
            temperature=temperature,
            settings=settings,
        ):
            if await request.is_disconnected():
                break
            accumulated.append(delta)
            yield _sse_event("token", {"delta": delta})
    except ValueError as exc:
        stream_error = str(exc)
    except Exception:
        stream_error = "Unexpected error while streaming AI response."

    full_text = "".join(accumulated)

    if full_text.strip():
        if use_guest_store or db_bind is None:
            guest_store.add_message(
                conv_id=conversation_id,
                user_id=user_id,
                role="assistant",
                content=full_text,
                model=model,
                message_id=assistant_message_id,
                auto_title=auto_title,
            )
        else:
            with Session(bind=db_bind, autoflush=False, autocommit=False, expire_on_commit=False) as write_db:
                assistant_msg = Message(
                    id=assistant_message_id,
                    conversation_id=conversation_id,
                    role="assistant",
                    content=full_text,
                    model=model,
                )
                write_db.add(assistant_msg)
                conv_row = write_db.scalar(
                    select(Conversation).where(
                        Conversation.id == conversation_id,
                        Conversation.user_id == user_id,
                    )
                )
                if conv_row:
                    conv_row.updated_at = datetime.now(timezone.utc)
                    conv_row.model = model
                    if auto_title:
                        conv_row.title = auto_title
                write_db.commit()

        if auto_title:
            yield _sse_event("title", {"title": auto_title})

    if stream_error:
        yield _sse_event("error", {"detail": stream_error})
        return

    yield _sse_event("done", {"message_id": assistant_message_id, "model": model})


@router.post("/conversations/{conversation_id}/messages/stream")
async def stream_message(
    conversation_id: str,
    payload: ChatStreamRequest,
    request: Request,
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    rate_limiter.check(
        f"chat:{client_identifier(request, actor.user_id)}",
        settings.rate_limit_chat_per_minute,
    )

    if actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings):
        conv_g = guest_store.get_conversation(conversation_id, actor.user_id)
        if not conv_g:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        pref_g = guest_store.get_preferences(actor.user_id)
        model = _resolve_model(payload.model, conv_g.model)
        temperature = pref_g.temperature
        attachments_meta = (
            [
                {"document_id": d.id, "filename": d.filename, "mime_type": d.mime_type}
                for d in guest_store.get_documents_by_ids(actor.user_id, payload.document_ids)
            ]
            if payload.document_ids
            else []
        )
        is_first_turn = len(conv_g.messages) == 0
        auto_title = derive_conversation_title(payload.content) if is_first_turn else None
        user_msg_g = guest_store.add_message(
            conv_id=conv_g.id,
            user_id=actor.user_id,
            role="user",
            content=payload.content.strip(),
            model=model,
            attachments_meta=attachments_meta or None,
        )
        assert user_msg_g is not None
        conv_g = guest_store.get_conversation(conversation_id, actor.user_id) or conv_g
        rolling_memory = build_rolling_memory_summary(conv_g.messages)  # type: ignore[arg-type]
        if rolling_memory:
            conv_g = (
                guest_store.update_conversation(
                    conv_g.id,
                    actor.user_id,
                    {"memory_summary": rolling_memory},
                )
                or conv_g
            )
        rag_blocks: list[str] = []
        if guest_store.list_documents(actor.user_id):
            try:
                sample_dim = guest_store.get_embedding_dim(
                    user_id=actor.user_id,
                    document_ids=payload.document_ids or None,
                )
                if sample_dim == LOCAL_EMBEDDING_DIM:
                    q_vecs = compute_local_embeddings([payload.content])
                else:
                    q_vecs = await create_embeddings([payload.content], settings=settings)
                if q_vecs:
                    rag_blocks = guest_store.search_chunks(
                        user_id=actor.user_id,
                        query_vec=np.asarray(q_vecs[0], dtype=np.float32),
                        document_ids=payload.document_ids or None,
                        top_k=settings.rag_top_k,
                    )
            except ValueError:
                rag_blocks = []
        system_prompt = build_system_prompt(pref_g, conv_g, rag_context_blocks=rag_blocks or None)  # type: ignore[arg-type]
        openai_messages = build_chat_messages(system_prompt, conv_g.messages)  # type: ignore[arg-type]
        return StreamingResponse(
            _run_sse_generation(
                request=request,
                db_bind=None,
                use_guest_store=True,
                conversation_id=conv_g.id,
                user_id=actor.user_id,
                model=model,
                temperature=temperature,
                openai_messages=openai_messages,
                user_message_id=user_msg_g.id,
                auto_title=auto_title,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    conv = _load_owned_conversation(db, conversation_id, actor.user_id)
    prefs = db.get(UserPreference, actor.user_id)
    model = _resolve_model(payload.model, conv.model)
    temperature = prefs.temperature if prefs else 0.7

    attachments_meta = []
    if payload.document_ids:
        owned_docs = db.scalars(
            select(Document).where(
                Document.id.in_(payload.document_ids),
                Document.user_id == actor.user_id,
            )
        ).all()
        attachments_meta = [
            {"document_id": d.id, "filename": d.filename, "mime_type": d.mime_type}
            for d in owned_docs
        ]

    is_first_turn = len(conv.messages) == 0
    auto_title = derive_conversation_title(payload.content) if is_first_turn else None

    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=payload.content.strip(),
        model=model,
        attachments_meta=attachments_meta or None,
    )
    db.add(user_msg)
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user_msg)

    history = [*conv.messages, user_msg]
    rolling_memory = build_rolling_memory_summary(history)
    if rolling_memory:
        conv.memory_summary = rolling_memory
        db.commit()

    rag_blocks = []
    try:
        rag_blocks = await retrieve_relevant_chunks(
            db=db,
            user_id=actor.user_id,
            query=payload.content,
            document_ids=payload.document_ids or None,
            settings=settings,
        )
    except ValueError:
        rag_blocks = []

    system_prompt = build_system_prompt(prefs, conv, rag_context_blocks=rag_blocks or None)
    openai_messages = build_chat_messages(system_prompt, history)

    return StreamingResponse(
        _run_sse_generation(
            request=request,
            db_bind=db.get_bind(),
            use_guest_store=False,
            conversation_id=conv.id,
            user_id=actor.user_id,
            model=model,
            temperature=temperature,
            openai_messages=openai_messages,
            user_message_id=user_msg.id,
            auto_title=auto_title,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/conversations/{conversation_id}/regenerate")
async def regenerate_last_response(
    conversation_id: str,
    payload: RegenerateRequest,
    request: Request,
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    rate_limiter.check(
        f"chat:{client_identifier(request, actor.user_id)}",
        settings.rate_limit_chat_per_minute,
    )

    if actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings):
        conv_g = guest_store.get_conversation(conversation_id, actor.user_id)
        if not conv_g:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        if not conv_g.messages:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Conversation has no messages to regenerate.",
            )
        pref_g = guest_store.get_preferences(actor.user_id)
        model = _resolve_model(payload.model, conv_g.model)
        guest_store.pop_trailing_assistant_messages(conv_g.id, actor.user_id)
        conv_g = guest_store.get_conversation(conversation_id, actor.user_id) or conv_g
        if not conv_g.messages:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No user prompt found to regenerate from.",
            )
        system_prompt = build_system_prompt(pref_g, conv_g)  # type: ignore[arg-type]
        openai_messages = build_chat_messages(system_prompt, conv_g.messages)  # type: ignore[arg-type]
        return StreamingResponse(
            _run_sse_generation(
                request=request,
                db_bind=None,
                use_guest_store=True,
                conversation_id=conv_g.id,
                user_id=actor.user_id,
                model=model,
                temperature=pref_g.temperature,
                openai_messages=openai_messages,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    conv = _load_owned_conversation(db, conversation_id, actor.user_id)
    if not conv.messages:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Conversation has no messages to regenerate.",
        )

    prefs = db.get(UserPreference, actor.user_id)
    model = _resolve_model(payload.model, conv.model)
    temperature = prefs.temperature if prefs else 0.7

    while conv.messages and conv.messages[-1].role == "assistant":
        last_msg = conv.messages.pop()
        db.delete(last_msg)
    db.commit()

    history = list(conv.messages)
    if not history:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No user prompt found to regenerate from.",
        )

    system_prompt = build_system_prompt(prefs, conv)
    openai_messages = build_chat_messages(system_prompt, history)

    return StreamingResponse(
        _run_sse_generation(
            request=request,
            db_bind=db.get_bind(),
            use_guest_store=False,
            conversation_id=conv.id,
            user_id=actor.user_id,
            model=model,
            temperature=temperature,
            openai_messages=openai_messages,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
