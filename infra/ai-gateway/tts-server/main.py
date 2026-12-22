import edge_tts
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

app = FastAPI(title="OpenAI-Compatible EdgeTTS")
DEFAULT_VOICE = "vi-VN-HoaiMyNeural"


class SpeechRequest(BaseModel):
    model: str = "edge-tts"
    input: str
    voice: str = DEFAULT_VOICE
    speed: float = 1.0
    response_format: str = "mp3"


@app.post("/v1/audio/speech")
async def create_speech(req: SpeechRequest):
    text = req.input.strip()
    if not text:
        raise HTTPException(status_code=400, detail="input không được rỗng")

    # Tự fallback về giọng Việt nếu LiteLLM Test Connect gửi voice mặc định như "alloy"
    voice = req.voice if "Neural" in req.voice else DEFAULT_VOICE
    rate_pct = int(round((req.speed - 1.0) * 100))
    rate = f"{rate_pct:+d}%"

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    audio_data = bytearray()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_data.extend(chunk["data"])

    return Response(content=bytes(audio_data), media_type="audio/mpeg")
