from datetime import datetime, timezone
import logging
import time

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.rate_limit import client_identifier, rate_limiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.session import get_db
from app.models.user import User, UserPreference, UserSession
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    UserRead,
)

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger("nova.auth")
settings = get_settings()
REFRESH_COOKIE_NAME = "nova_refresh_token"


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_expire_days * 86400,
        path="/api/v1/auth",
    )


def _issue_tokens(
    db: Session,
    user: User,
    request: Request,
    response: Response,
) -> AuthTokenResponse:
    access_token = create_access_token(user.id)
    raw_refresh, refresh_hash, expires_at = create_refresh_token()

    session = UserSession(
        user_id=user.id,
        refresh_token_hash=refresh_hash,
        user_agent=(request.headers.get("user-agent") or "")[:255] or None,
        expires_at=expires_at,
    )
    db.add(session)
    db.commit()

    _set_refresh_cookie(response, raw_refresh)
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        user=UserRead.model_validate(user),
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    rate_limiter.check(
        f"auth:{client_identifier(request)}",
        settings.rate_limit_auth_per_minute,
    )
    normalized_email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=normalized_email,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()

    prefs = UserPreference(
        user_id=user.id,
        default_model=settings.default_chat_model,
    )
    db.add(prefs)
    db.commit()
    db.refresh(user)

    return _issue_tokens(db, user, request, response)


@router.post("/login", response_model=AuthTokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    t_start = time.perf_counter()
    rate_limiter.check(
        f"auth:{client_identifier(request)}",
        settings.rate_limit_auth_per_minute,
    )
    normalized_email = payload.email.strip().lower()

    t_lookup_start = time.perf_counter()
    user = db.scalar(select(User).where(User.email == normalized_email))
    lookup_ms = (time.perf_counter() - t_lookup_start) * 1000

    t_verify_start = time.perf_counter()
    password_ok = bool(user and verify_password(payload.password, user.password_hash))
    verify_ms = (time.perf_counter() - t_verify_start) * 1000

    if not user or not password_ok:
        total_ms = (time.perf_counter() - t_start) * 1000
        logger.info(
            "auth.login status=401 lookup_ms=%.2f argon2_ms=%.2f total_ms=%.2f",
            lookup_ms,
            verify_ms,
            total_ms,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled.",
        )

    t_issue_start = time.perf_counter()
    token_response = _issue_tokens(db, user, request, response)
    issue_ms = (time.perf_counter() - t_issue_start) * 1000
    total_ms = (time.perf_counter() - t_start) * 1000
    logger.info(
        "auth.login status=200 user_id=%s lookup_ms=%.2f argon2_ms=%.2f issue_ms=%.2f total_ms=%.2f",
        user.id,
        lookup_ms,
        verify_ms,
        issue_ms,
        total_ms,
    )
    return token_response


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_session(
    request: Request,
    response: Response,
    payload: RefreshRequest | None = None,
    cookie_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    rate_limiter.check(
        f"auth:{client_identifier(request)}",
        settings.rate_limit_auth_per_minute,
    )
    raw_token = (payload.refresh_token if payload else None) or cookie_token
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing.",
        )

    token_hash = hash_token(raw_token)
    session = db.scalar(select(UserSession).where(UserSession.refresh_token_hash == token_hash))
    now = datetime.now(timezone.utc)

    if not session or session.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session invalid or revoked.",
        )

    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session expired.",
        )

    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account unavailable.",
        )

    # Rotate refresh session
    session.revoked_at = now
    db.flush()
    return _issue_tokens(db, user, request, response)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    payload: RefreshRequest | None = None,
    cookie_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> None:
    raw_token = (payload.refresh_token if payload else None) or cookie_token
    if raw_token:
        token_hash = hash_token(raw_token)
        session = db.scalar(select(UserSession).where(UserSession.refresh_token_hash == token_hash))
        if session and session.revoked_at is None:
            session.revoked_at = datetime.now(timezone.utc)
            db.commit()

    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/api/v1/auth")


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all_sessions(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    now = datetime.now(timezone.utc)
    active_sessions = db.scalars(
        select(UserSession).where(
            UserSession.user_id == current_user.id,
            UserSession.revoked_at.is_(None),
        )
    ).all()
    for sess in active_sessions:
        sess.revoked_at = now
    db.commit()
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/api/v1/auth")


@router.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)
