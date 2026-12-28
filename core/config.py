import os
from dotenv import load_dotenv

load_dotenv()

DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN", "").strip()
WEATHER_API_KEY = os.getenv("WEATHER_API_KEY", "").strip()

# LLM miễn phí tùy chọn cho Giai đoạn 14 (để trống sẽ tự chạy bộ NLP nội bộ)
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
GROQ_FALLBACK_MODEL = os.getenv("GROQ_FALLBACK_MODEL", "llama-3.1-8b-instant").strip()
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "").strip()
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "").strip()
CF_MODEL = os.getenv("CF_MODEL", "@cf/meta/llama-3.1-8b-instruct").strip()

DISCORD_CLIENT_ID = os.getenv("DISCORD_CLIENT_ID", "").strip()
DISCORD_CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET", "").strip()
WEB_BASE_URL = os.getenv("WEB_BASE_URL", "https://botdiscordayaka.onrender.com").strip().rstrip("/")
DISCORD_REDIRECT_URI = os.getenv("DISCORD_REDIRECT_URI", f"{WEB_BASE_URL}/callback")

if not DISCORD_BOT_TOKEN:
    raise ValueError("Lỗi: DISCORD_BOT_TOKEN chưa được cấu hình trong file .env")
