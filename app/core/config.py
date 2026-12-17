from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Environment-backed application configuration."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "KAIRA"
    app_env: str = "development"
    log_level: str = "INFO"
    gemini_api_key: SecretStr | None = Field(default=None, repr=False)
    gemini_model: str = "gemini-3.5-flash-lite"
    database_url: SecretStr | None = Field(default=None, repr=False)
    vector_backend: str = "chroma"
    cors_allowed_origins: str = ""
    auth_required: bool = False
    jwt_secret_key: SecretStr | None = Field(default=None, repr=False)
    access_token_expire_minutes: int = Field(default=60, ge=15, le=1440)
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: SecretStr | None = Field(default=None, repr=False)
    chroma_persist_directory: Path = PROJECT_ROOT / "data" / "chroma"
    embedding_cache_directory: Path = PROJECT_ROOT / "data" / "embeddings" / "chroma"
    max_upload_size_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024)
    rag_chunk_size: int = Field(default=1200, ge=200, le=4000)
    rag_chunk_overlap: int = Field(default=150, ge=0, le=1000)
    rag_top_k: int = Field(default=4, ge=1, le=10)

    @field_validator("vector_backend")
    @classmethod
    def validate_vector_backend(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"chroma", "pgvector"}:
            raise ValueError("VECTOR_BACKEND must be 'chroma' or 'pgvector'")
        return normalized

    @field_validator("chroma_persist_directory", "embedding_cache_directory", mode="before")
    @classmethod
    def resolve_chroma_directory(cls, value: str | Path) -> Path:
        directory = Path(value)
        if not directory.is_absolute():
            directory = PROJECT_ROOT / directory
        return directory

    @field_validator("gemini_model")
    @classmethod
    def replace_unavailable_legacy_model(cls, value: str) -> str:
        normalized = value.strip()
        if normalized == "gemini-2.5-flash":
            return "gemini-3.5-flash-lite"
        return normalized

    @model_validator(mode="after")
    def require_auth_secret_in_production(self) -> "Settings":
        if self.app_env.strip().lower() == "production":
            if not self.auth_required:
                raise ValueError("AUTH_REQUIRED must be true when APP_ENV=production")
            if self.jwt_secret_key is None or len(self.jwt_secret_key.get_secret_value()) < 32:
                raise ValueError("JWT_SECRET_KEY must contain at least 32 characters in production")
        if self.auth_required and (self.jwt_secret_key is None or len(self.jwt_secret_key.get_secret_value()) < 32):
            raise ValueError("JWT_SECRET_KEY must contain at least 32 characters when authentication is enabled")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return one cached settings instance for the application process."""
    return Settings()
