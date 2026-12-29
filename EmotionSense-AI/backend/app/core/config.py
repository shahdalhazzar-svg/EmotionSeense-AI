import secrets
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
_PLACEHOLDER_SECRETS = frozenset({
    'CHANGE-ME-BEFORE-DEPLOYMENT-32-CHARS-MINIMUM',
    'replace-with-a-random-secret-of-at-least-32-characters',
})
class Settings(BaseSettings):
    app_name: str = "EmotionSense AI"
    # Ephemeral per-process secret instead of a hardcoded fallback: never sign
    # authentication JWTs with a publicly known key if .env is missing.
    secret_key: str = secrets.token_urlsafe(48)
    @field_validator('secret_key')
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        if len(value) < 32 or value in _PLACEHOLDER_SECRETS:
            raise ValueError('SECRET_KEY must be a unique random value of at least 32 characters')
        return value
    access_token_minutes: int = 60 * 12
    database_url: str = f"sqlite:///{(ROOT / 'database' / 'emotionsense.db').as_posix()}"
    cors_origins: str = "http://127.0.0.1:5500,http://localhost:5500,http://127.0.0.1:8000,http://localhost:8000"
    max_upload_mb: int = 5
    model_path: str = str(ROOT / "ai_engine" / "models" / "active")
    model_name: str = "FacebookAI/xlm-roberta-base"
    model_max_length: int = 256
    model_device: str = "auto"
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
settings = Settings()
