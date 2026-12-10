from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import ActorContext, get_active_actor
from app.core.config import get_settings
from app.core.rate_limit import client_identifier, rate_limiter
from app.db.session import get_db
from app.models.user import UserPreference
from app.schemas.voice import SynthesizeRequest, TranscribeResponse
from app.services.guest_store import ensure_db_guest_user, guest_store
from app.services.voice_service import (
    ALLOWED_AUDIO_EXTENSIONS,
    MAX_AUDIO_BYTES,
    synthesize_speech_bytes,
    transcribe_audio_bytes,
)

router = APIRouter(prefix="/voice", tags=["voice"])
settings = get_settings()


@router.post("/transcribe", response_model=TranscribeResponse)
async def transcribe_audio(
    request: Request,
    file: UploadFile = File(...),
    actor: ActorContext = Depends(get_active_actor),
) -> TranscribeResponse:
    rate_limiter.check(
        f"upload:{client_identifier(request, actor.user_id)}",
        settings.rate_limit_upload_per_minute,
    )
    filename = Path(file.filename or "recording.webm").name
    ext = Path(filename).suffix.lower() or ".webm"
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported audio format '{ext}'.",
        )

    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Audio file is empty.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Audio file exceeds 25 MB limit.",
        )

    try:
        text = await transcribe_audio_bytes(
            audio_bytes=audio_bytes,
            filename=filename,
            settings=settings,
        )
        return TranscribeResponse(text=text)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/synthesize")
async def synthesize_speech(
    payload: SynthesizeRequest,
    request: Request,
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> Response:
    rate_limiter.check(
        f"upload:{client_identifier(request, actor.user_id)}",
        settings.rate_limit_upload_per_minute,
    )
    chosen_voice = payload.voice
    if not chosen_voice:
        if actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings):
            chosen_voice = guest_store.get_preferences(actor.user_id).voice_name
        else:
            prefs = db.get(UserPreference, actor.user_id)
            chosen_voice = prefs.voice_name if prefs else "nova"

    try:
        audio_bytes = await synthesize_speech_bytes(
            text=payload.text.strip(),
            voice=chosen_voice or "nova",
            settings=settings,
        )
        return Response(content=audio_bytes, media_type="audio/mpeg")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
