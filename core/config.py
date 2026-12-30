import os
from dotenv import load_dotenv

load_dotenv()

DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN", "").strip()
WEATHER_API_KEY = os.getenv("WEATHER_API_KEY", "").strip()

# LLM miễn phí tùy chọn cho Giai đoạn 14 (để trống sẽ tự chạy bộ NLP nội bộ)
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
GROQ_FALLBACK_MODEL = os.getenv("GROQ_FALLBACK_MODEL", "qwen/qwen3.8-27b").strip()
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "").strip()
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "").strip()
CF_MODEL = os.getenv("CF_MODEL", "@cf/meta/llama-3.1-8b-instruct").strip()

# Project AIRI Desktop Companion Bridge (Giai đoạn 15)
AIRI_API_KEY = os.getenv("AIRI_API_KEY", "").strip()
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct").strip()
GROQ_VISION_FALLBACK_MODEL = os.getenv("GROQ_VISION_FALLBACK_MODEL", "meta-llama/llama-4-maverick-17b-128e-instruct").strip()
GROQ_WHISPER_MODEL = os.getenv("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo").strip()
FISH_AUDIO_API_KEY = os.getenv("FISH_AUDIO_API_KEY", "").strip()
FISH_AUDIO_AYAKA_REF_ID = os.getenv("FISH_AUDIO_AYAKA_REF_ID", "").strip()
FISH_AUDIO_MODEL = os.getenv("FISH_AUDIO_MODEL", "s2.1-pro-free").strip()
AIRI_ANIME_JP_DUB = os.getenv("AIRI_ANIME_JP_DUB", "true").strip().lower() in ("1", "true", "yes")
AIRI_TTS_VI_VOICE = os.getenv("AIRI_TTS_VI_VOICE", "vi-VN-HoaiMyNeural").strip()
AIRI_TTS_JA_VOICE = os.getenv("AIRI_TTS_JA_VOICE", "ja-JP-NanamiNeural").strip()

DISCORD_CLIENT_ID = os.getenv("DISCORD_CLIENT_ID", "").strip()
DISCORD_CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET", "").strip()
WEB_BASE_URL = os.getenv("WEB_BASE_URL", "https://botdiscordayaka.onrender.com").strip().rstrip("/")
DISCORD_REDIRECT_URI = os.getenv("DISCORD_REDIRECT_URI", f"{WEB_BASE_URL}/callback")

# Giai đoạn 16 — Định danh chủ sở hữu & server chính cho đồng bộ ký ức Discord <-> AIRI 3D
DISCORD_OWNER_ID = os.getenv("DISCORD_OWNER_ID", "").strip()
PRIMARY_GUILD_ID = os.getenv("PRIMARY_GUILD_ID", "").strip()

if not DISCORD_BOT_TOKEN:
    raise ValueError("Lỗi: DISCORD_BOT_TOKEN chưa được cấu hình trong file .env")
