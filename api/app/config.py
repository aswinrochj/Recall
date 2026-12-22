"""App settings, read from environment variables / .env (never hard-coded)."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEV_SECRET = "dev-only-insecure-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Recall API"
    environment: str = "development"  # development | test | production
    database_url: str = "postgresql://recall:recall@localhost:5432/recall"
    redis_url: str = "redis://localhost:6379/0"

    # Signs the session cookie. Must be a long random value in production.
    secret_key: str = DEV_SECRET
    cookie_secure: bool = False  # True in production (HTTPS only)

    # Google sign-in, restricted to one college email domain.
    google_client_id: str = ""
    google_client_secret: str = ""
    allowed_email_domain: str = ""  # e.g. "mycollege.edu.in"; empty = sign-in disabled
    admin_emails: Annotated[list[str], NoDecode] = []
    oauth_redirect_url: str = "http://localhost:8000/auth/callback"
    web_url: str = "http://localhost:3000"

    # Local-only shortcut to sign in without Google. Refused in production.
    dev_login_enabled: bool = False

    # Topic clustering: cosine-distance threshold chosen by app.ml.eval_clustering.
    topic_threshold: float = 0.35

    # Model files and evaluation reports (paths relative to the api folder)
    artifact_dir: str = "ml/models"
    report_dir: str = "ml/reports"

    # Uploads: "local" disk folder, or "database" when API and worker cannot share a disk.
    storage_backend: Literal["local", "database"] = "local"
    upload_dir: str = "uploads"
    max_upload_mb: int = 20
    max_pages: int = 10

    @field_validator("admin_emails", mode="before")
    @classmethod
    def split_emails(cls, value: object) -> object:
        if isinstance(value, str):
            return [e.strip().lower() for e in value.split(",") if e.strip()]
        return value

    @model_validator(mode="after")
    def refuse_unsafe_production(self) -> "Settings":
        if not self.secret_key:  # empty SECRET_KEY= in .env means "not set"
            self.secret_key = DEV_SECRET
        if self.environment == "production":
            if self.secret_key == DEV_SECRET or len(self.secret_key) < 32:
                raise ValueError("SECRET_KEY must be set to a long random value in production")
            if self.dev_login_enabled:
                raise ValueError("DEV_LOGIN_ENABLED must be false in production")
        return self

    @property
    def sqlalchemy_url(self) -> str:
        """SQLAlchemy needs the driver name (psycopg 3) in the URL."""
        url = self.database_url
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @property
    def google_enabled(self) -> bool:
        return bool(
            self.google_client_id and self.google_client_secret and self.allowed_email_domain
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
