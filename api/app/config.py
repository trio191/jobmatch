"""App settings, read from environment variables or api/.env."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "JobMatch API"
    # SQLite works out of the box locally. For production use Postgres, e.g.
    # postgresql+psycopg://user:pass@host:5432/jobmatch
    database_url: str = "sqlite:///./jobmatch.db"

    jwt_secret: str = "change-me-in-production"
    jwt_expire_minutes: int = 60 * 24 * 7

    # Comma-separated list of frontend origins allowed by CORS
    cors_origins: str = "http://localhost:3000"

    # Comma-separated emails that can trigger job fetching from the dashboard
    admin_emails: str = ""

    # Optional. Without a key, CV parsing and match insights fall back to rule-based logic.
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"

    # "auto" tries fastembed (local ONNX model, free) and falls back to "hash" if unavailable.
    embedding_backend: str = "auto"
    embedding_model: str = "BAAI/bge-small-en-v1.5"

    # Job ingestion
    enabled_sources: str = "remotive,arbeitnow,remoteok,jobicy"
    arbeitnow_pages: int = 10
    job_max_age_days: int = 30
    ingest_on_startup: bool = True
    scheduler_enabled: bool = True
    ingest_hour: int = 6  # local hour (timezone below) for the daily fetch
    timezone: str = "Asia/Karachi"

    # Matching
    match_candidate_pool: int = 400  # jobs fully scored per request after the fast semantic pass
    insights_top_n: int = 5  # only this many top jobs per user ever reach the LLM

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def admin_email_list(self) -> list[str]:
        return [e.strip().lower() for e in self.admin_emails.split(",") if e.strip()]

    @property
    def source_list(self) -> list[str]:
        return [s.strip().lower() for s in self.enabled_sources.split(",") if s.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
