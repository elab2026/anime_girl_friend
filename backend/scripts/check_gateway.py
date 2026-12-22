"""Kiểm tra nhanh 3 route AI Gateway: cafe-tts, cafe-asr, cafe-llm.

Chạy từ thư mục backend/:
    python scripts/check_gateway.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.asr.client import transcribe  # noqa: E402
from app.ai.llm.client import chat  # noqa: E402
from app.ai.tts.client import synthesize  # noqa: E402

OUT_DIR = Path(__file__).resolve().parents[1] / "storage" / "tts_cache"
TEST_MP3 = OUT_DIR / "gateway_check_test.mp3"
TEST_WAV = OUT_DIR / "gateway_check_test.wav"


async def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print("[1/3] TTS (cafe-tts)...")
    mp3 = await synthesize("Dạ em đã thêm một trà đào cam sả vào giỏ rồi ạ.", speed=1.1)
    TEST_MP3.write_bytes(mp3)
    print(f"      OK {len(mp3)} bytes -> {TEST_MP3}")

    print("[2/3] ASR (cafe-asr)...")
    text = await transcribe(TEST_MP3, language="vi")
    print(f"      OK text='{text}'")

    print("[3/3] LLM (cafe-llm)...")
    result = await chat(
        [
            {"role": "system", "content": "Bạn là trợ lý quán cafe. Trả lời ngắn gọn."},
            {"role": "user", "content": "Chào em"},
        ]
    )
    reply = result["choices"][0]["message"]["content"]
    print(f"      OK reply='{reply[:120]}'")

    print("ALL OK")


if __name__ == "__main__":
    asyncio.run(main())
