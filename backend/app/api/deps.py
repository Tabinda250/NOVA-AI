from dataclasses import dataclass
import re
import uuid

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)
GUEST_HEADER_NAME = "X-Nova-Guest-Id"
VALID_GUEST_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{8,64}$")


@dataclass(frozen=True)
class ActorContext:
    user_id: str
    is_guest: bool
    name: str = "Guest"
    email: str = "guest@nova.local"


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = decode_access_token(credentials.credentials)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found or inactive.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_active_actor(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> ActorContext:
    """Resolve an authenticated user if a valid token is sent, otherwise an isolated guest session."""
    if credentials and credentials.credentials:
        user_id = decode_access_token(credentials.credentials)
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired access token.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        try:
            user = db.get(User, user_id)
            if not user or not user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Account not found or inactive.",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            return ActorContext(
                user_id=user.id,
                is_guest=False,
                name=user.name,
                email=user.email,
            )
        except OperationalError:
            pass

    raw_guest = (request.headers.get(GUEST_HEADER_NAME) or "").strip()
    guest_key = raw_guest if VALID_GUEST_ID_RE.match(raw_guest) else "default-guest"
    guest_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"nova-guest:{guest_key}"))
    return ActorContext(
        user_id=guest_uuid,
        is_guest=True,
        name="Guest",
        email=f"guest-{guest_uuid}@guest.nova.local",
    )
