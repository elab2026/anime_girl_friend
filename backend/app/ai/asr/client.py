"""ASR client — gọi route cafe-asr (Groq Whisper) qua LiteLLM."""

from pathlib import Path

import httpx

from app.ai.llm.gateway_client import GatewayError, raise_for, request
from app.core.config import settings


async def transcribe(wav_path: Path, language: str = "vi", prompt: str | None = None) -> str:
    """Gọi POST /v1/audio/transcriptions → văn bản tiếng Việt."""
    data = {"model": settings.litellm_model_asr, "language": language}
    if prompt:
        data["prompt"] = prompt
    with wav_path.open("rb") as fh:
        files = {"file": (wav_path.name, fh, "audio/wav")}
        try:
            resp = await request("POST", "audio/transcriptions", data=data, files=files)
        except httpx.TimeoutException as exc:
            raise GatewayError("ASR timeout") from exc
        except httpx.HTTPError as exc:
            raise GatewayError(f"ASR lỗi kết nối: {exc}") from exc
    raise_for(resp)
    return (resp.json().get("text") or "").strip()
