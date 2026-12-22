"""Cấu hình backend đọc từ biến môi trường / file backend/.env."""

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

# backend/ locally, /app in Docker. Relative paths resolve from here, not from the working directory.
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- Database (BE Core) ---
    database_url: str = "sqlite:///./data/cafe.db"

    # --- AI Gateway (LiteLLM) ---
    litellm_base_url: str = "http://localhost:4000/v1"
    litellm_api_key: str = ""
    litellm_model_asr: str = "cafe-asr"
    litellm_model_llm: str = "cafe-llm"
    litellm_model_tts: str = "cafe-tts"

    # --- TTS ---
    tts_default_voice: str = "vi-VN-HoaiMyNeural"

    @field_validator("database_url")
    @classmethod
    def resolve_sqlite_path(cls, value: str) -> str:
        url = make_url(value)
        if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
            return value
        path = Path(url.database)
        if path.is_absolute():
            return value
        resolved = (BACKEND_DIR / path).resolve()
        return url.set(database=resolved.as_posix()).render_as_string(hide_password=False)


settings = Settings()
