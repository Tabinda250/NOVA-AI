from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import ActorContext, get_active_actor
from app.core.config import get_settings
from app.db.session import get_db
from app.models.user import UserPreference
from app.schemas.preferences import UserPreferencesRead, UserPreferencesUpdate
from app.services.guest_store import ensure_db_guest_user, guest_store

router = APIRouter(prefix="/preferences", tags=["preferences"])
settings = get_settings()


def _get_or_create_preferences(db: Session, user_id: str) -> UserPreference:
    prefs = db.get(UserPreference, user_id)
    if not prefs:
        prefs = UserPreference(user_id=user_id, default_model=settings.effective_default_model)
        db.add(prefs)
        db.commit()
        db.refresh(prefs)
    return prefs


@router.get("", response_model=UserPreferencesRead)
def get_preferences(
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> UserPreferencesRead:
    if actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings):
        return UserPreferencesRead.model_validate(guest_store.get_preferences(actor.user_id))

    prefs = _get_or_create_preferences(db, actor.user_id)
    return UserPreferencesRead.model_validate(prefs)


@router.patch("", response_model=UserPreferencesRead)
def update_preferences(
    payload: UserPreferencesUpdate,
    actor: ActorContext = Depends(get_active_actor),
    db: Session = Depends(get_db),
) -> UserPreferencesRead:
    updates = payload.model_dump(exclude_unset=True)
    if actor.is_guest and not ensure_db_guest_user(db, actor.user_id, actor.name, actor.email, settings):
        return UserPreferencesRead.model_validate(
            guest_store.update_preferences(actor.user_id, updates)
        )

    prefs = _get_or_create_preferences(db, actor.user_id)
    for field, value in updates.items():
        setattr(prefs, field, value)
    db.commit()
    db.refresh(prefs)
    return UserPreferencesRead.model_validate(prefs)
