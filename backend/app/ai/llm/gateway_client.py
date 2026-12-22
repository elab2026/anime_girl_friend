"""Client dùng chung cho LiteLLM (OpenAI-compatible).

Chứa phần hạ tầng HTTP (URL, auth, bóc lỗi) cho cả ASR, LLM và TTS.
Mỗi mảng có module riêng gọi vào đây:
    app.ai.asr.client   -> transcribe()
    app.ai.llm.client   -> chat()
    app.ai.tts.client   -> synthesize()
"""

from typing import Any

import httpx

from app.core.config import settings


class GatewayError(RuntimeError):
    """Lỗi khi gọi AI Gateway (timeout, 4xx/5xx, mất kết nối...)."""


def url(path: str) -> str:
    return f"{settings.litellm_base_url.rstrip('/')}/{path.lstrip('/')}"


def headers() -> dict[str, str]:
    if not settings.litellm_api_key:
        raise GatewayError("Thiếu LITELLM_API_KEY trong backend/.env")
    return {"Authorization": f"Bearer {settings.litellm_api_key}"}


def raise_for(resp: httpx.Response) -> None:
    if resp.is_success:
        return
    detail = resp.text[:500]
    try:
        detail = resp.json().get("error", {}).get("message", detail)
    except Exception:
        pass
    raise GatewayError(f"Gateway {resp.status_code}: {detail}")


async def request(method: str, path: str, **kwargs: Any) -> httpx.Response:
    kwargs.setdefault("timeout", 60.0)
    async with httpx.AsyncClient() as client:
        return await client.request(method, url(path), headers=headers(), **kwargs)
