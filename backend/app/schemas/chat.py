from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    model: str | None = Field(default=None, max_length=64)
    system_prompt_override: str | None = Field(default=None, max_length=4000)


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    model: str | None = Field(default=None, min_length=1, max_length=64)
    is_pinned: bool | None = None
    system_prompt_override: str | None = Field(default=None, max_length=4000)


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: str
    content: str
    model: str | None = None
    feedback: str | None = None
    attachments_meta: list[dict[str, Any]] | None = None
    created_at: datetime


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    model: str
    system_prompt_override: str | None = None
    is_pinned: bool
    created_at: datetime
    updated_at: datetime
    last_message_preview: str | None = None


class ConversationDetailRead(ConversationRead):
    messages: list[MessageRead]


class MessageFeedbackUpdate(BaseModel):
    feedback: Literal["up", "down"] | None = None


class ChatStreamRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=32000)
    model: str | None = Field(default=None, min_length=1, max_length=64)
    document_ids: list[str] = Field(default_factory=list, max_length=10)


class RegenerateRequest(BaseModel):
    model: str | None = Field(default=None, min_length=1, max_length=64)


class ModelInfo(BaseModel):
    id: str
    name: str
    description: str


class ModelsListResponse(BaseModel):
    models: list[ModelInfo]
    default_model: str
