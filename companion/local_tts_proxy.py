"""Proxy TTS Edge-TTS cục bộ siêu nhẹ cho AIRI Desktop (chạy từ IP nhà, 0% GPU).

Mục đích:
- Khi dùng AIRI Desktop trên Windows, trỏ riêng mục Text-to-Speech (OpenAI Compatible) vào:
    Base URL: http://127.0.0.1:5055/v1
    API Key : bất kỳ (vd: local)
    Voice   : ayaka-vi hoặc ayaka-ja
- Tránh hoàn toàn tình trạng Microsoft Edge TTS chặn IP datacenter của Render.
"""

import re
from aiohttp import web
import edge_tts

CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Authorization, Content-Type",
}

_URL_RE = re.compile(r"https?://\S+", flags=re.IGNORECASE)
_NOISE_RE = re.compile(r"[*_`~#>]+")
_SPACE_RE = re.compile(r"\s+")
_JP_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9faf]")


def _clean_text(text: str) -> str:
    cleaned = _URL_RE.sub("", text or "")
    cleaned = _NOISE_RE.sub(" ", cleaned)
    return _SPACE_RE.sub(" ", cleaned).strip()[:800]


def _pick_voice(text: str, hint: str) -> tuple[str, str, str]:
    h = (hint or "").lower()
    if any(tok in h for tok in ("-ja", "_ja", "jp", "nanami", "japanese")) or (
        "vi" not in h and _JP_RE.search(text)
    ):
        return ("ja-JP-NanamiNeural", "+3Hz", "+0%")
    return ("vi-VN-HoaiMyNeural", "+4Hz", "+3%")


async def handle_options(_request: web.Request) -> web.Response:
    return web.Response(status=204, headers=CORS_HEADERS)


async def handle_speech(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"error": {"message": "Invalid JSON"}}, status=400, headers=CORS_HEADERS)

    text = _clean_text(str(body.get("input") or ""))
    if not text:
        return web.json_response({"error": {"message": "Empty input"}}, status=400, headers=CORS_HEADERS)

    voice, pitch, rate = _pick_voice(text, str(body.get("voice") or body.get("model") or ""))
    buf = bytearray()
    async for ch in edge_tts.Communicate(text, voice=voice, rate=rate, pitch=pitch).stream():
        if ch.get("type") == "audio" and ch.get("data"):
            buf.extend(ch["data"])

    if not buf:
        return web.json_response({"error": {"message": "Empty TTS audio"}}, status=502, headers=CORS_HEADERS)
    return web.Response(
        body=bytes(buf),
        content_type="audio/mpeg",
        headers={**CORS_HEADERS, "X-TTS-Provider": f"local-edge-tts:{voice}"},
    )


def create_app() -> web.Application:
    app = web.Application()
    app.router.add_post("/v1/audio/speech", handle_speech)
    app.router.add_options("/v1/audio/speech", handle_options)
    return app


if __name__ == "__main__":
    print("🌸 Ayaka Local Edge-TTS Proxy đang chạy tại: http://127.0.0.1:5055/v1/audio/speech")
    web.run_app(create_app(), host="127.0.0.1", port=5055)
