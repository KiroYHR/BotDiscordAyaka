import os
from dotenv import load_dotenv

load_dotenv()

DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN", "").strip()
WEATHER_API_KEY = os.getenv("WEATHER_API_KEY", "").strip()

DISCORD_CLIENT_ID = os.getenv("DISCORD_CLIENT_ID", "").strip()
DISCORD_CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET", "").strip()
WEB_BASE_URL = os.getenv("WEB_BASE_URL", "https://botdiscordayaka.onrender.com").strip().rstrip("/")
DISCORD_REDIRECT_URI = os.getenv("DISCORD_REDIRECT_URI", f"{WEB_BASE_URL}/callback")

if not DISCORD_BOT_TOKEN:
    raise ValueError("Lỗi: DISCORD_BOT_TOKEN chưa được cấu hình trong file .env")
