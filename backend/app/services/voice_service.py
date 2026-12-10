from io import BytesIO

from openai import APIError, AuthenticationError, RateLimitError

from app.core.config import Settings, get_settings
from app.services.ai_service import (
    create_groq_client,
    create_openai_client,
    is_groq_configured,
    is_openai_configured,
)

ALLOWED_AUDIO_EXTENSIONS = {".webm", ".mp3", ".wav", ".m4a", ".ogg", ".mp4", ".mpeg", ".mpga"}
MAX_AUDIO_BYTES = 25 * 1024 * 1024


async def transcribe_audio_bytes(
    *,
    audio_bytes: bytes,
    filename: str,
    settings: Settings | None = None,
) -> str:
    cfg = settings or get_settings()
    if is_groq_configured(cfg) and (cfg.ai_provider != "openai" or not is_openai_configured(cfg)):
        client = create_groq_client(cfg)
        stt_model = cfg.groq_stt_model
        provider_label = "Groq"
    elif is_openai_configured(cfg):
        client = create_openai_client(cfg)
        stt_model = cfg.openai_stt_model
        provider_label = "OpenAI"
    else:
        raise ValueError(
            "Speech-to-text requires GROQ_API_KEY (or optional OPENAI_API_KEY) configured in .env."
        )

    audio_file = BytesIO(audio_bytes)
    audio_file.name = filename or "recording.webm"

    try:
        result = await client.audio.transcriptions.create(
            model=stt_model,
            file=audio_file,
        )
        return (getattr(result, "text", "") or "").strip()
    except AuthenticationError as exc:
        raise ValueError(f"{provider_label} authentication failed during transcription.") from exc
    except RateLimitError as exc:
        raise ValueError(f"{provider_label} rate limit exceeded during transcription.") from exc
    except APIError as exc:
        raise ValueError(f"{provider_label} transcription error: {exc.message}") from exc


async def synthesize_speech_bytes(
    *,
    text: str,
    voice: str = "nova",
    settings: Settings | None = None,
) -> bytes:
    cfg = settings or get_settings()
    if not is_openai_configured(cfg):
        raise ValueError(
            "Text-to-speech requires optional OPENAI_API_KEY configured in .env."
        )

    client = create_openai_client(cfg)
    try:
        response = await client.audio.speech.create(
            model=cfg.openai_tts_model,
            voice=voice,
            input=text,
            response_format="mp3",
        )
        return response.read()
    except AuthenticationError as exc:
        raise ValueError("OpenAI authentication failed. Check OPENAI_API_KEY.") from exc
    except RateLimitError as exc:
        raise ValueError("OpenAI rate limit exceeded during speech synthesis.") from exc
    except APIError as exc:
        raise ValueError(f"OpenAI TTS error: {exc.message}") from exc
