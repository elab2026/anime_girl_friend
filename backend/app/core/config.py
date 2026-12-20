"""Cấu hình backend đọc từ biến môi trường / file .env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- AI Gateway (LiteLLM) ---
    litellm_base_url: str = "http://localhost:4000/v1"
    litellm_api_key: str = ""
    litellm_model_asr: str = "cafe-asr"
    litellm_model_llm: str = "cafe-llm"
    litellm_model_tts: str = "cafe-tts"

    # --- TTS ---
    tts_default_voice: str = "vi-VN-HoaiMyNeural"


settings = Settings()
