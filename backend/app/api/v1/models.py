from fastapi import APIRouter

from app.core.config import get_settings
from app.schemas.chat import ModelInfo, ModelsListResponse

router = APIRouter(prefix="/models", tags=["models"])
settings = get_settings()

MODEL_CATALOG: dict[str, tuple[str, str]] = {
    "openai/gpt-oss-120b": (
        "GPT-OSS 120B (Groq)",
        "Groq free-tier flagship 120B reasoning & general assistant",
    ),
    "openai/gpt-oss-20b": (
        "GPT-OSS 20B (Groq)",
        "Groq free-tier ultra-fast 20B everyday model",
    ),
    "qwen/qwen3.8-27b": (
        "Qwen 3.8 27B (Groq)",
        "Groq free-tier 27B coding, math & multilingual model",
    ),
    "gpt-4o-mini": ("GPT-4o Mini", "Optional OpenAI fast assistant"),
    "gpt-4o": ("GPT-4o", "Optional OpenAI balanced reasoning"),
    "gpt-4.1-mini": ("GPT-4.1 Mini", "Optional OpenAI low-latency coding"),
    "gpt-4.1": ("GPT-4.1", "Optional OpenAI deep reasoning"),
    "o3-mini": ("o3-mini", "Optional OpenAI analytical reasoning"),
}


@router.get("", response_model=ModelsListResponse)
def list_models() -> ModelsListResponse:
    pref = (settings.ai_provider or "auto").strip().lower()
    configured_ids: list[str] = []

    if pref == "openai":
        configured_ids = settings.openai_model_list
    elif pref == "groq":
        configured_ids = settings.groq_model_list
    else:
        if settings.groq_configured or not settings.openai_configured:
            configured_ids.extend(settings.groq_model_list)
        if settings.openai_configured:
            for mid in settings.openai_model_list:
                if mid not in configured_ids:
                    configured_ids.append(mid)

    models: list[ModelInfo] = []
    for model_id in configured_ids:
        label, desc = MODEL_CATALOG.get(model_id, (model_id, "Configured AI model"))
        models.append(ModelInfo(id=model_id, name=label, description=desc))
    return ModelsListResponse(models=models, default_model=settings.effective_default_model)
