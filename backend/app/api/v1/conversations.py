import json
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import ActorContext, get_active_actor
from app.core.config import get_settings
from app.db.session import get_db
from app.models.chat import Conversation, Message
from app.models.user import UserPreference
from app.schemas.chat import (
    ConversationCreate,
    ConversationDetailRead,
    ConversationRead,
    ConversationUpdate,
    MessageFeedbackUpdate,
)
from app.services.guest_store import ensure_db_guest_user, guest_store

router = APIRouter(tags=["conversations"])
settings = get_settings()


def _get_owned_conversation(db: Session, conv_id: str, user_id: str) -> Conversation:
    conv = db.scalar(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conv_id, Conversation.user_id == user_id)
    )
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    return conv


def _build_export_response(conv: object, format: Literal["markdown", "json"]) -> Response:
    title = getattr(conv, "title")
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", title).strip("-").lower() or "nova-chat"
    messages = getattr(conv, "messages")

    if format == "json":
        payload = {
            "id": getattr(conv, "id"),
            "title": title,
            "model": getattr(conv, "model"),
            "created_at": getattr(conv, "created_at").isoformat(),
            "updated_at": getattr(conv, "updated_at").isoformat(),
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "model": m.model,
                    "feedback": m.feedback,
                    "created_at": m.created_at.isoformat(),
                }
                for m in messages
            ],
        }
        return Response(
            content=json.dumps(payload, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{safe_slug}.json"'},
        )

    lines = [
        f"# {title}",
        "",
        f"- **Model**: `{getattr(conv, 'model')}`",
        f"- **Exported**: `{getattr(conv, 'updated_at').isoformat()}`",
        "",
        "---",
        "",
    ]
    for msg in messages:
        speaker = "You" if msg.role == "user" else "NOVA AI"
        lines.append(f"### {speaker}")
        lines.append("")
        lines.append(msg.content)
        lines.append("")

    return Response(
        content="\n".join(lines),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_slug}.md"'},
    )


def _with_preview(conv: object) -> ConversationRead:
    item = ConversationRead.model_validate(conv)
    msgs = getattr(conv, "messages", None) or []
    if msgs:
        preview = " ".join((msgs[-1].content or "").split())
        item.last_message_preview = preview[:117] + "..." if len(preview) > 120 else preview
    return item


@router.get("/conversations", response_model=list[ConversationRead])
def list_conversations(
    q: str | None = Query(default=None, max_length=200),
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> list[ConversationRead]:
    if actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings):
        return [_with_preview(c) for c in guest_store.list_conversations(actor.user_id, q)]

    stmt = (
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.user_id == actor.user_id)
    )
    if q and q.strip():
        term = f"%{q.strip()}%"
        matching_msg_conv_ids = select(Message.conversation_id).where(Message.content.ilike(term))
        stmt = stmt.where(
            or_(
                Conversation.title.ilike(term),
                Conversation.id.in_(matching_msg_conv_ids),
            )
        )
    stmt = stmt.order_by(desc(Conversation.is_pinned), desc(Conversation.updated_at))
    rows = db.scalars(stmt).all()
    return [_with_preview(c) for c in rows]


@router.post("/conversations", response_model=ConversationRead, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate,
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> ConversationRead:
    title = (payload.title or "New Chat").strip()[:200] or "New Chat"

    if actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings):
        pref = guest_store.get_preferences(actor.user_id)
        model = (payload.model or pref.default_model or settings.effective_default_model).strip()
        conv = guest_store.create_conversation(
            user_id=actor.user_id,
            title=title,
            model=model,
            system_prompt_override=payload.system_prompt_override,
        )
        return ConversationRead.model_validate(conv)

    prefs = db.get(UserPreference, actor.user_id)
    default_model = prefs.default_model if prefs else settings.effective_default_model
    conv = Conversation(
        user_id=actor.user_id,
        title=title,
        model=(payload.model or default_model).strip(),
        system_prompt_override=payload.system_prompt_override,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return ConversationRead.model_validate(conv)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailRead)
def get_conversation(
    conversation_id: str,
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> ConversationDetailRead:
    if actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings):
        conv = guest_store.get_conversation(conversation_id, actor.user_id)
        if not conv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        return ConversationDetailRead.model_validate(conv)

    conv = _get_owned_conversation(db, conversation_id, actor.user_id)
    return ConversationDetailRead.model_validate(conv)


@router.patch("/conversations/{conversation_id}", response_model=ConversationRead)
def update_conversation(
    conversation_id: str,
    payload: ConversationUpdate,
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> ConversationRead:
    updates = payload.model_dump(exclude_unset=True)
    if "title" in updates and isinstance(updates["title"], str):
        updates["title"] = updates["title"].strip()

    if actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings):
        conv = guest_store.update_conversation(conversation_id, actor.user_id, updates)
        if not conv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        return ConversationRead.model_validate(conv)

    conv = _get_owned_conversation(db, conversation_id, actor.user_id)
    for field, value in updates.items():
        setattr(conv, field, value)
    db.commit()
    db.refresh(conv)
    return ConversationRead.model_validate(conv)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> None:
    if actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings):
        if not guest_store.delete_conversation(conversation_id, actor.user_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        return

    conv = _get_owned_conversation(db, conversation_id, actor.user_id)
    db.delete(conv)
    db.commit()


@router.get("/conversations/{conversation_id}/export")
def export_conversation(
    conversation_id: str,
    format: Literal["markdown", "json"] = Query(default="markdown"),
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> Response:
    if actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings):
        conv = guest_store.get_conversation(conversation_id, actor.user_id)
        if not conv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        return _build_export_response(conv, format)

    conv = _get_owned_conversation(db, conversation_id, actor.user_id)
    return _build_export_response(conv, format)


@router.patch("/messages/{message_id}/feedback")
def update_message_feedback(
    message_id: str,
    payload: MessageFeedbackUpdate,
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> dict[str, str | None]:
    if actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings):
        if not guest_store.update_message_feedback(message_id, actor.user_id, payload.feedback):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")
        return {"id": message_id, "feedback": payload.feedback}

    msg = db.scalar(
        select(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Message.id == message_id, Conversation.user_id == actor.user_id)
    )
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")
    msg.feedback = payload.feedback
    db.commit()
    return {"id": msg.id, "feedback": msg.feedback}
