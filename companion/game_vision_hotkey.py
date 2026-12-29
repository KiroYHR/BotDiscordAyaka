"""Trợ lý Gaming PC siêu nhẹ cho Kamisato Ayaka (<40MB RAM, 0% GPU).

Tính năng:
- Phím tắt Ctrl+Alt+S: Chụp màn hình game -> hỏi Ayaka (Vision) -> đọc câu trả lời bằng giọng nói.
- Phím tắt Ctrl+Alt+V: Chụp màn hình + thu micro 5 giây -> Groq Whisper STT -> hỏi Ayaka -> đọc giọng nói.
- Phím tắt Ctrl+Alt+Q: Thoát công cụ gọn gàng.
- Chế độ test nhanh CLI:
    python companion/game_vision_hotkey.py --test-screen "Đội hình này build sao?" --no-audio
    python companion/game_vision_hotkey.py --speak "Xin chào Nhà Lữ Hành!"
"""

import argparse
import asyncio
import base64
import io
import os
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import Optional

import aiohttp
from dotenv import load_dotenv

COMPANION_DIR = Path(__file__).resolve().parent
LOCAL_ENV = COMPANION_DIR / "companion.env"
if LOCAL_ENV.exists():
    load_dotenv(LOCAL_ENV)
else:
    load_dotenv()

API_BASE = os.getenv("AYAKA_API_BASE", "https://botdiscordayaka.onrender.com/v1").strip().rstrip("/")
API_KEY = os.getenv("AIRI_API_KEY", "").strip()
VOICE_NAME = os.getenv("AYAKA_VOICE", "ayaka-anime-jp").strip()
AYAKA_USER = os.getenv("AYAKA_USER", "Kiro").strip()
DEFAULT_VISION_PROMPT = os.getenv(
    "VISION_DEFAULT_PROMPT",
    "Hãy quan sát màn hình game hiện tại (nhân vật, đội hình, quái, câu đố hoặc giao diện) và gợi ý ngắn gọn hữu ích cho tớ nhé!",
).strip()
MIC_RECORD_SECONDS = float(os.getenv("MIC_RECORD_SECONDS", "5"))
PREFER_LOCAL_EDGE_TTS = os.getenv("PREFER_LOCAL_EDGE_TTS", "true").strip().lower() in ("1", "true", "yes")


def _auth_headers() -> dict[str, str]:
    headers = {"X-Ayaka-User": AYAKA_USER}
    if API_KEY:
        headers["Authorization"] = f"Bearer {API_KEY}"
    return headers


def capture_screen_jpeg_b64(max_edge: int = 1280, quality: int = 82) -> str:
    """Chụp toàn màn hình hiện tại, nén JPEG nhỏ gọn để gửi Vision siêu nhanh."""
    from PIL import Image, ImageGrab

    img = ImageGrab.grab()
    if img.mode != "RGB":
        img = img.convert("RGB")
    w, h = img.size
    longest = max(w, h)
    if longest > max_edge:
        scale = max_edge / float(longest)
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def record_mic_wav_bytes(seconds: float = 5.0, sample_rate: int = 16000) -> bytes:
    """Thu âm từ micro mặc định của Windows trong N giây và trả về bytes WAV."""
    import numpy as np
    import sounddevice as sd

    print(f"[Mic] Đang nghe trong {seconds:.0f} giây... hãy nói câu hỏi của cậu!")
    frames = int(seconds * sample_rate)
    audio = sd.rec(frames, samplerate=sample_rate, channels=1, dtype="int16")
    sd.wait()

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(np.asarray(audio).tobytes())
    return buf.getvalue()


def play_mp3_windows(mp3_bytes: bytes) -> None:
    """Phát file MP3 bằng Windows WPF MediaPlayer có sẵn (không cần cài thêm thư viện audio)."""
    if not mp3_bytes:
        return
    tmp_path = ""
    try:
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tf:
            tf.write(mp3_bytes)
            tmp_path = tf.name

        if sys.platform == "win32":
            escaped = tmp_path.replace("'", "''")
            ps_script = (
                "Add-Type -AssemblyName presentationCore; "
                "$p = New-Object System.Windows.Media.MediaPlayer; "
                f"$p.Open([Uri]'{escaped}'); "
                "$w = 0; while (-not $p.NaturalDuration.HasTimeSpan -and $w -lt 50) { Start-Sleep -Milliseconds 100; $w++ }; "
                "$p.Play(); "
                "$dur = if ($p.NaturalDuration.HasTimeSpan) { $p.NaturalDuration.TimeSpan.TotalMilliseconds + 250 } else { 3000 }; "
                "Start-Sleep -Milliseconds ([int]$dur); "
                "$p.Close()"
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            print(f"[Audio] Đã lưu MP3 tạm tại: {tmp_path}")
    finally:
        if tmp_path and sys.platform == "win32":
            try:
                os.remove(tmp_path)
            except OSError:
                pass


async def transcribe_audio(wav_bytes: bytes) -> str:
    url = f"{API_BASE}/audio/transcriptions"
    form = aiohttp.FormData()
    form.add_field("file", wav_bytes, filename="question.wav", content_type="audio/wav")
    form.add_field("language", "vi")
    async with aiohttp.ClientSession() as session:
        async with session.post(
            url,
            headers=_auth_headers(),
            data=form,
            timeout=aiohttp.ClientTimeout(total=30),
        ) as resp:
            if resp.status != 200:
                print(f"[STT Lỗi] HTTP {resp.status}: {(await resp.text())[:200]}")
                return ""
            data = await resp.json()
            return str(data.get("text") or "").strip()


async def ask_ayaka_vision(question: str, image_b64: str) -> str:
    url = f"{API_BASE}/chat/completions"
    payload = {
        "model": "ayaka-gaming-fast",
        "stream": False,
        "user": AYAKA_USER,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": question or DEFAULT_VISION_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"},
                    },
                ],
            }
        ],
    }
    headers = {**_auth_headers(), "Content-Type": "application/json"}
    async with aiohttp.ClientSession() as session:
        async with session.post(
            url,
            headers=headers,
            json=payload,
            timeout=aiohttp.ClientTimeout(total=40),
        ) as resp:
            if resp.status != 200:
                print(f"[Vision Lỗi] HTTP {resp.status}: {(await resp.text())[:250]}")
                return ""
            data = await resp.json()
            choices = data.get("choices") or []
            if not choices:
                return ""
            return str((choices[0].get("message") or {}).get("content") or "").strip()


async def _synthesize_local_edge_tts(text: str) -> bytes:
    """Tổng hợp giọng Microsoft Neural mượt trực tiếp từ IP nhà (không bị chặn datacenter)."""
    import re
    import edge_tts

    cleaned = re.sub(r"https?://\S+", "", text or "")
    cleaned = re.sub(r"[*_`~#>]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()[:800]
    if not cleaned:
        return b""

    hint = VOICE_NAME.lower()
    is_ja = any(tok in hint for tok in ("-ja", "_ja", "jp", "nanami")) or (
        "vi" not in hint and bool(re.search(r"[\u3040-\u30ff\u4e00-\u9faf]", cleaned))
    )
    voice, pitch, rate = (
        ("ja-JP-NanamiNeural", "+3Hz", "+0%") if is_ja else ("vi-VN-HoaiMyNeural", "+4Hz", "+3%")
    )
    buf = bytearray()
    async for ch in edge_tts.Communicate(cleaned, voice=voice, rate=rate, pitch=pitch).stream():
        if ch.get("type") == "audio" and ch.get("data"):
            buf.extend(ch["data"])
    return bytes(buf)


async def synthesize_speech(text: str, remote_only: bool = False) -> tuple[bytes, str]:
    remote_audio = b""
    remote_provider = "error"

    if API_KEY:
        url = f"{API_BASE}/audio/speech"
        payload = {"input": text, "voice": VOICE_NAME, "response_format": "mp3"}
        headers = {**_auth_headers(), "Content-Type": "application/json"}
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=35),
                ) as resp:
                    if resp.status == 200:
                        remote_audio = await resp.read()
                        remote_provider = resp.headers.get("X-TTS-Provider", "remote")
                        if remote_audio and (remote_only or remote_provider.startswith("fish-audio") or remote_provider == "edge-tts"):
                            return remote_audio, remote_provider
                    else:
                        print(f"[TTS Lỗi] HTTP {resp.status}: {(await resp.text())[:200]}")
        except Exception as exc:
            print(f"[TTS Remote Lỗi] {exc}")

    if remote_only:
        return remote_audio, remote_provider

    # Nếu Render rơi về google-tts (hoặc lỗi) thì nâng cấp sang edge-tts cục bộ mượt hơn
    if PREFER_LOCAL_EDGE_TTS:
        try:
            local_audio = await _synthesize_local_edge_tts(text)
            if local_audio:
                return local_audio, "local-edge-tts"
        except Exception as exc:
            print(f"[Local TTS Lỗi] {exc}")

    return remote_audio, remote_provider


async def run_screen_assist(question: Optional[str], use_mic: bool = False, play_audio: bool = True) -> None:
    if not API_KEY:
        print("[Cảnh báo] Chưa đặt AIRI_API_KEY trong companion/companion.env hoặc biến môi trường!")
        return

    print("[Ayaka] Đang chụp màn hình game...")
    b64_img = capture_screen_jpeg_b64()

    final_q = (question or "").strip()
    if use_mic:
        wav_bytes = record_mic_wav_bytes(MIC_RECORD_SECONDS)
        heard = await transcribe_audio(wav_bytes)
        if heard:
            print(f"[Bạn hỏi] {heard}")
            final_q = heard
        else:
            print("[Mic] Chưa nghe rõ câu hỏi, dùng prompt phân tích màn hình mặc định.")
    if not final_q:
        final_q = DEFAULT_VISION_PROMPT

    print("[Ayaka] Đang quan sát & suy nghĩ...")
    reply = await ask_ayaka_vision(final_q, b64_img)
    if not reply:
        return
    print(f"\n🌸 Kamisato Ayaka: {reply}\n")

    if play_audio:
        mp3_bytes, provider = await synthesize_speech(reply)
        if mp3_bytes:
            print(f"[TTS] Nguồn: {provider} ({len(mp3_bytes)} bytes)")
            play_mp3_windows(mp3_bytes)


def start_hotkey_daemon() -> None:
    import keyboard

    busy_lock = threading.Lock()
    stop_event = threading.Event()

    def _trigger(use_mic: bool) -> None:
        if not busy_lock.acquire(blocking=False):
            print("[Ayaka] Tớ đang xử lý câu hỏi trước, đợi chút nhé!")
            return
        try:
            asyncio.run(run_screen_assist(None, use_mic=use_mic, play_audio=True))
        except Exception as exc:
            print(f"[Lỗi] {exc}")
        finally:
            busy_lock.release()

    def _on_screen() -> None:
        threading.Thread(target=_trigger, args=(False,), daemon=True).start()

    def _on_voice_screen() -> None:
        threading.Thread(target=_trigger, args=(True,), daemon=True).start()

    def _on_quit() -> None:
        print("\n[Ayaka] Tạm biệt Nhà Lữ Hành! Hẹn gặp lại cậu nhé~ 🌸")
        stop_event.set()

    keyboard.add_hotkey("ctrl+alt+s", _on_screen)
    keyboard.add_hotkey("ctrl+alt+v", _on_voice_screen)
    keyboard.add_hotkey("ctrl+alt+q", _on_quit)

    print("🌸 Ayaka Gaming Companion Hotkey đã sẵn sàng!")
    print(f"   • Server: {API_BASE}")
    print("   • Ctrl+Alt+S : Chụp màn hình game & hỏi nhanh Ayaka")
    print(f"   • Ctrl+Alt+V : Chụp màn hình + nói mic ({MIC_RECORD_SECONDS:.0f}s) hỏi Ayaka")
    print("   • Ctrl+Alt+Q : Thoát công cụ\n")

    while not stop_event.is_set():
        time.sleep(0.25)


def main() -> None:
    parser = argparse.ArgumentParser(description="Kamisato Ayaka PC Gaming Vision & Voice Hotkey")
    parser.add_argument("--test-screen", type=str, default=None, help="Chụp màn hình 1 lần và hỏi câu chỉ định")
    parser.add_argument("--speak", type=str, default=None, help="Thử phát giọng đọc Ayaka 1 câu")
    parser.add_argument("--remote-tts", action="store_true", help="Ép gọi thẳng endpoint Render /v1/audio/speech")
    parser.add_argument("--no-audio", action="store_true", help="Chỉ in văn bản, không phát âm thanh")
    args = parser.parse_args()

    if args.speak:
        if args.remote_tts and not API_KEY:
            print("[Cảnh báo] Chưa đặt AIRI_API_KEY!")
            sys.exit(1)
        audio, provider = asyncio.run(synthesize_speech(args.speak, remote_only=args.remote_tts))
        if audio and not args.no_audio:
            play_mp3_windows(audio)
        print(f"[TTS] Nguồn: {provider} | Đã nhận {len(audio)} bytes audio/mpeg.")
        return

    if args.test_screen is not None:
        asyncio.run(run_screen_assist(args.test_screen, use_mic=False, play_audio=(not args.no_audio)))
        return

    start_hotkey_daemon()


if __name__ == "__main__":
    main()
