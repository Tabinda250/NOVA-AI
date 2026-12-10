from types import SimpleNamespace

import httpx
from openai import AuthenticationError, RateLimitError
import pytest

from app.api.v1 import models as models_router
from app.core.config import Settings
from app.services import ai_service


def test_provider_selection_prefers_groq_and_keeps_openai_optional(monkeypatch) -> None:
    groq_only = Settings(ai_provider="auto", groq_api_key="gsk_test_1234567890", openai_api_key="")
    assert groq_only.effective_default_model == "openai/gpt-oss-120b"
    assert ai_service.resolve_provider("openai/gpt-oss-120b", groq_only) == "groq"

    openai_only = Settings(ai_provider="auto", groq_api_key="", openai_api_key="sk-test-1234567890")
    assert openai_only.effective_default_model == "gpt-4o-mini"
    assert ai_service.resolve_provider("gpt-4o-mini", openai_only) == "openai"

    both = Settings(
        ai_provider="auto",
        groq_api_key="gsk_test_1234567890",
        openai_api_key="sk-test-1234567890",
    )
    assert both.effective_default_model == "openai/gpt-oss-120b"
    assert ai_service.resolve_provider("openai/gpt-oss-20b", both) == "groq"
    assert ai_service.resolve_provider("gpt-4o-mini", both) == "openai"

    monkeypatch.setattr(models_router, "settings", groq_only)
    resp = models_router.list_models()
    assert resp.default_model == "openai/gpt-oss-120b"
    ids = [m.id for m in resp.models]
    assert "openai/gpt-oss-120b" in ids
    assert "openai/gpt-oss-20b" in ids


@pytest.mark.asyncio
async def test_groq_client_base_url_streaming_and_rate_limit_errors(monkeypatch) -> None:
    cfg = Settings(
        ai_provider="groq",
        groq_api_key="gsk_test_1234567890",
        groq_base_url="https://api.groq.com/openai/v1",
    )
    client = ai_service.create_ai_client("groq", cfg)
    assert "api.groq.com/openai/v1" in str(client.base_url)

    class FakeStream:
        def __init__(self, items):
            self._items = iter(items)

        def __aiter__(self):
            return self

        async def __anext__(self):
            try:
                return next(self._items)
            except StopIteration as exc:
                raise StopAsyncIteration from exc

    class FakeCompletions:
        def __init__(self, mode: str):
            self.mode = mode

        async def create(self, **kwargs):
            if self.mode == "ok":
                return FakeStream(
                    [
                        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Groq "))]),
                        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="free!"))]),
                    ]
                )
            req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
            if self.mode == "rate":
                raise RateLimitError(
                    "Rate limit reached",
                    response=httpx.Response(429, request=req),
                    body=None,
                )
            raise AuthenticationError(
                "Invalid key",
                response=httpx.Response(401, request=req),
                body=None,
            )

    def make_fake_client(mode: str):
        return SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions(mode)))

    monkeypatch.setattr(ai_service, "create_ai_client", lambda provider, s: make_fake_client("ok"))
    tokens = [
        tok
        async for tok in ai_service.stream_ai_completion(
            model="openai/gpt-oss-120b",
            messages=[{"role": "user", "content": "Hello"}],
            settings=cfg,
        )
    ]
    assert "".join(tokens) == "Groq free!"

    monkeypatch.setattr(ai_service, "create_ai_client", lambda provider, s: make_fake_client("rate"))
    with pytest.raises(ValueError, match="Groq rate limit"):
        async for _ in ai_service.stream_ai_completion(
            model="openai/gpt-oss-120b",
            messages=[{"role": "user", "content": "Hello"}],
            settings=cfg,
        ):
            pass

    monkeypatch.setattr(ai_service, "create_ai_client", lambda provider, s: make_fake_client("auth"))
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        async for _ in ai_service.stream_ai_completion(
            model="openai/gpt-oss-120b",
            messages=[{"role": "user", "content": "Hello"}],
            settings=cfg,
        ):
            pass
