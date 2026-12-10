import logging

from fastapi import Depends, FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.db.session import get_db
from app.services.guest_store import pg_probe_timeout_seconds

logger = logging.getLogger("nova.api")
settings = get_settings()
settings.validate_production_security()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="NOVA AI Backend API",
)


@app.exception_handler(OperationalError)
async def database_operational_error_handler(request: Request, exc: OperationalError) -> JSONResponse:
    logger.error("Database unavailable during %s %s: %s", request.method, request.url.path, type(exc).__name__)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "detail": "Database service is unavailable. Ensure PostgreSQL is running and migrations are applied."
        },
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex.strip() or None,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Nova-Guest-Id"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next) -> Response:
    response: Response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), geolocation=()"
    if request.url.path.startswith("/api/v1/auth"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(api_router)


@app.get("/api/v1/health", tags=["health"])
def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    db_status = "unavailable"
    try:
        bind = db.get_bind()
        if bind.dialect.name == "postgresql":
            import psycopg

            raw_url = settings.normalized_database_url.replace("postgresql+psycopg://", "postgresql://", 1)
            timeout_s = pg_probe_timeout_seconds(settings.normalized_database_url, settings.db_connect_timeout_seconds)
            with psycopg.connect(raw_url, connect_timeout=timeout_s) as conn:
                conn.execute("SELECT 1")
        else:
            db.execute(text("SELECT 1"))
        db_status = "connected"
    except (SQLAlchemyError, Exception):
        db_status = "unavailable"

    return {
        "status": "ok",
        "backend": "ok",
        "database": db_status,
        "guest_mode": "enabled",
        "service": settings.app_name,
        "environment": settings.environment,
    }
