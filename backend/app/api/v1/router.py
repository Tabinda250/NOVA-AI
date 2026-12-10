from fastapi import APIRouter

from app.api.v1 import auth, chat, conversations, documents, models, preferences, voice

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(preferences.router)
api_router.include_router(models.router)
api_router.include_router(conversations.router)
api_router.include_router(chat.router)
api_router.include_router(documents.router)
api_router.include_router(voice.router)
