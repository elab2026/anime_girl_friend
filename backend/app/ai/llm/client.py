"""LLM client — gọi route cafe-llm (Gemini Flash) qua LiteLLM."""

from typing import Any

import httpx

from app.ai.llm.gateway_client import GatewayError, raise_for, request
from app.core.config import settings


async def chat(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    temperature: float | None = None,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Gọi POST /v1/chat/completions.

    Lưu ý: gemini-3.5-flash-lite không nhận `temperature`, nên chỉ gửi khi có
    truyền tường minh (mặc định bỏ).
    """
    payload: dict[str, Any] = {
        "model": settings.litellm_model_llm,
        "messages": messages,
    }
    if temperature is not None:
        payload["temperature"] = temperature
    if tools:
        payload["tools"] = tools
    try:
        resp = await request("POST", "chat/completions", json=payload, timeout=timeout)
    except httpx.TimeoutException as exc:
        raise GatewayError("LLM timeout") from exc
    except httpx.HTTPError as exc:
        raise GatewayError(f"LLM lỗi kết nối: {exc}") from exc
    raise_for(resp)
    return resp.json()
