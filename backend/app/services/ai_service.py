from collections.abc import AsyncIterator
import logging
from typing import Any, Literal

from openai import APIConnectionError, APIError, AsyncOpenAI, AuthenticationError, RateLimitError

from app.core.config import Settings, get_settings
from app.models.chat import Conversation, Message
from app.models.user import UserPreference

logger = logging.getLogger(__name__)

AIProvider = Literal["groq", "openai"]

STYLE_GUIDANCE: dict[str, str] = {
    "balanced": "Be clear, accurate, and well-structured without unnecessary filler.",
    "concise": "Be concise and direct. Prioritize key facts and short answers.",
    "detailed": "Provide thorough explanations, clear reasoning, and helpful examples.",
    "technical": "Use precise engineering terminology, edge-case rigor, and clean code.",
}

MAX_CONTEXT_MESSAGES = 30
MAX_CONTEXT_CHARS = 24000


def is_groq_configured(settings: Settings) -> bool:
    return settings.groq_configured


def is_openai_configured(settings: Settings) -> bool:
    return settings.openai_configured


def resolve_provider(model: str, settings: Settings) -> AIProvider:
    pref = (settings.ai_provider or "auto").strip().lower()
    if pref == "groq":
        return "groq"
    if pref == "openai":
        return "openai"

    if model in settings.groq_model_list:
        return "groq"
    if model in settings.openai_model_list and is_openai_configured(settings):
        return "openai"
    if is_groq_configured(settings):
        return "groq"
    if is_openai_configured(settings):
        return "openai"
    return "groq"


def supports_temperature(model: str) -> bool:
    lowered = model.lower()
    return not (lowered.startswith("o1") or lowered.startswith("o3") or lowered.startswith("o4"))


def build_system_prompt(
    prefs: UserPreference | None,
    conversation: Conversation,
    rag_context_blocks: list[str] | None = None,
) -> str:
    parts = [
        "You are NOVA AI, a knowledgeable, accurate, and helpful personal AI assistant.",
    ]

    if prefs:
        style_hint = STYLE_GUIDANCE.get(prefs.response_style)
        if style_hint:
            parts.append(f"Response style: {style_hint}")
        if prefs.system_instructions.strip():
            parts.append(f"User custom instructions:\n{prefs.system_instructions.strip()}")

    if conversation.system_prompt_override and conversation.system_prompt_override.strip():
        parts.append(
            f"Conversation-specific instructions:\n{conversation.system_prompt_override.strip()}"
        )

    if conversation.memory_summary and conversation.memory_summary.strip():
        parts.append(
            f"Summary of earlier turns in this conversation:\n{conversation.memory_summary.strip()}"
        )

    if rag_context_blocks:
        joined = "\n\n---\n\n".join(rag_context_blocks)
        parts.append(
            "Relevant excerpts from the user's uploaded documents (cite filename when referencing):\n"
            f"{joined}"
        )

    return "\n\n".join(parts)


def build_rolling_memory_summary(
    history: list[Message],
    max_recent: int = MAX_CONTEXT_MESSAGES,
    max_chars: int = 2400,
) -> str | None:
    """Condense older messages outside the active window into a compact memory digest."""
    if len(history) <= max_recent:
        return None
    older = [m for m in history[:-max_recent] if m.role in {"user", "assistant"}]
    if not older:
        return None

    lines: list[str] = []
    used = 0
    for msg in older:
        speaker = "User" if msg.role == "user" else "Assistant"
        snippet = " ".join((msg.content or "").split())
        if len(snippet) > 180:
            snippet = snippet[:177].rstrip() + "..."
        entry = f"- {speaker}: {snippet}"
        if used + len(entry) + 1 > max_chars:
            break
        lines.append(entry)
        used += len(entry) + 1
    return "\n".join(lines) if lines else None


def build_chat_messages(
    system_prompt: str,
    history: list[Message],
) -> list[dict[str, str]]:
    """Build chat messages list while bounding context length for long chats."""
    selected: list[dict[str, str]] = []
    char_budget = MAX_CONTEXT_CHARS

    for msg in reversed(history[-MAX_CONTEXT_MESSAGES:]):
        if msg.role not in {"user", "assistant"}:
            continue
        content = msg.content or ""
        if selected and (char_budget - len(content) < 0):
            break
        selected.append({"role": msg.role, "content": content})
        char_budget -= len(content)

    selected.reverse()
    return [{"role": "system", "content": system_prompt}, *selected]


def derive_conversation_title(first_message: str) -> str:
    cleaned = " ".join(first_message.strip().split())
    if not cleaned:
        return "New Chat"
    if len(cleaned) <= 52:
        return cleaned
    return cleaned[:49].rstrip() + "..."


def create_openai_client(settings: Settings) -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
    )


def create_groq_client(settings: Settings) -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=settings.groq_api_key,
        base_url=settings.groq_base_url,
    )


def create_ai_client(provider: AIProvider, settings: Settings) -> AsyncOpenAI:
    if provider == "groq":
        return create_groq_client(settings)
    return create_openai_client(settings)


async def stream_ai_completion(
    *,
    model: str,
    messages: list[dict[str, str]],
    temperature: float = 0.7,
    settings: Settings | None = None,
) -> AsyncIterator[str]:
    cfg = settings or get_settings()
    provider = resolve_provider(model, cfg)
    provider_label = "Groq" if provider == "groq" else "OpenAI"

    if provider == "groq" and not is_groq_configured(cfg):
        if is_openai_configured(cfg):
            provider = "openai"
            provider_label = "OpenAI"
        else:
            raise ValueError(
                "No AI provider API key is configured. Set GROQ_API_KEY in .env (free key at https://console.groq.com/keys)."
            )
    elif provider == "openai" and not is_openai_configured(cfg):
        if is_groq_configured(cfg):
            provider = "groq"
            provider_label = "Groq"
        else:
            raise ValueError(
                "No AI provider API key is configured. Set GROQ_API_KEY (or optional OPENAI_API_KEY) in .env."
            )

    client = create_ai_client(provider, cfg)
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": True,
    }
    if supports_temperature(model):
        kwargs["temperature"] = temperature

    try:
        stream = await client.chat.completions.create(**kwargs)
        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta and delta.content:
                yield delta.content
    except AuthenticationError as exc:
        env_var = "GROQ_API_KEY" if provider == "groq" else "OPENAI_API_KEY"
        raise ValueError(
            f"{provider_label} authentication failed. Check {env_var} on the server."
        ) from exc
    except RateLimitError as exc:
        raise ValueError(
            f"{provider_label} rate limit or quota exceeded. Please wait a moment and try again."
        ) from exc
    except APIConnectionError as exc:
        raise ValueError(
            f"Could not reach the {provider_label} API. Check network connectivity."
        ) from exc
    except APIError as exc:
        logger.exception("%s API error: %s", provider_label, exc)
        raise ValueError(f"{provider_label} API error: {exc.message}") from exc


# Backward-compatible alias
stream_openai_completion = stream_ai_completion
