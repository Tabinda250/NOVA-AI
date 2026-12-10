from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", str(ROOT_ENV)),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "NOVA AI"
    environment: str = "development"
    debug: bool = True

    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000,tauri://localhost,http://tauri.localhost"
    cors_origin_regex: str = ""

    database_url: str = "postgresql+psycopg://nova:nova_dev_password@localhost:5432/nova_ai"
    db_connect_timeout_seconds: int = 3
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_timeout_seconds: int = 10
    db_pool_recycle_seconds: int = 1800
    guest_storage_mode: str = "auto"  # auto | postgres | local
    guest_storage_path: str = "./guest_data/nova_guest.sqlite3"

    jwt_secret_key: str = "dev-only-change-before-production-minimum-32-chars"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 14
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    ai_provider: str = "auto"

    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_default_model: str = "openai/gpt-oss-120b"
    groq_available_models: str = "openai/gpt-oss-120b,openai/gpt-oss-20b,qwen/qwen3.8-27b"
    groq_stt_model: str = "whisper-large-v3-turbo"

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    default_chat_model: str = "gpt-4o-mini"
    available_chat_models: str = "gpt-4o-mini,gpt-4o,gpt-4.1-mini,gpt-4.1,o3-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_tts_model: str = "gpt-4o-mini-tts"
    openai_stt_model: str = "gpt-4o-mini-transcribe"

    upload_dir: str = "./uploads"
    max_upload_size_mb: int = 20
    allowed_upload_extensions: str = ".pdf,.txt,.docx"
    rag_chunk_size: int = 1000
    rag_chunk_overlap: int = 180
    rag_top_k: int = 5

    rate_limit_auth_per_minute: int = 15
    rate_limit_chat_per_minute: int = 40
    rate_limit_upload_per_minute: int = 15

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def normalized_database_url(self) -> str:
        url = (self.database_url or "").strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @property
    def groq_configured(self) -> bool:
        key = (self.groq_api_key or "").strip()
        return bool(key) and key != "gsk_your_groq_api_key_here"

    @property
    def openai_configured(self) -> bool:
        key = (self.openai_api_key or "").strip()
        return bool(key) and key != "sk-your-openai-api-key-here"

    @property
    def groq_model_list(self) -> list[str]:
        return [m.strip() for m in self.groq_available_models.split(",") if m.strip()]

    @property
    def openai_model_list(self) -> list[str]:
        return [m.strip() for m in self.available_chat_models.split(",") if m.strip()]

    @property
    def all_supported_models(self) -> set[str]:
        return set(self.groq_model_list) | set(self.openai_model_list)

    @property
    def effective_default_model(self) -> str:
        pref = (self.ai_provider or "auto").strip().lower()
        if pref == "openai":
            return self.default_chat_model
        if pref == "groq":
            return self.groq_default_model
        if self.groq_configured:
            return self.groq_default_model
        if self.openai_configured:
            return self.default_chat_model
        return self.groq_default_model

    def validate_production_security(self) -> None:
        if self.environment.lower() == "production":
            if (
                len(self.jwt_secret_key) < 32
                or "change-me" in self.jwt_secret_key
                or "dev-only" in self.jwt_secret_key
            ):
                raise RuntimeError(
                    "Unsafe JWT_SECRET_KEY in production. Set a random secret >= 32 characters."
                )


@lru_cache
def get_settings() -> Settings:
    return Settings()
