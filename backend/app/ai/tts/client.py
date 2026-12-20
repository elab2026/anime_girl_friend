"""TTS client — gọi route cafe-tts (EdgeTTS) qua LiteLLM."""

import httpx

from app.ai.llm.gateway_client import GatewayError, raise_for, request
from app.core.config import settings


async def synthesize(
    text: str,
    voice: str | None = None,
    speed: float = 1.0,
    timeout: float = 30.0,
) -> bytes:
    """Gọi POST /v1/audio/speech → bytes MP3."""
    payload = {
        "model": settings.litellm_model_tts,
        "voice": voice or settings.tts_default_voice,
        "input": text,
        "speed": speed,
    }
    try:
        resp = await request("POST", "audio/speech", json=payload, timeout=timeout)
    except httpx.TimeoutException as exc:
        raise GatewayError("TTS timeout") from exc
    except httpx.HTTPError as exc:
        raise GatewayError(f"TTS lỗi kết nối: {exc}") from exc
    raise_for(resp)
    return resp.content
