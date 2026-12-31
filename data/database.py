import asyncpg
import json
import logging
import math
import os
import time
from datetime import datetime, timedelta
from typing import Any, Optional
import pytz

from data.shop_items import (
    AYAKA_GIFTS,
    MAX_LEVEL,
    SHOP_CATALOG,
    SHOP_PETS,
    TITLE_CHANGE_PRICE,
    WEB_CHARACTER_THEMES,
    get_affection_tier,
)

logger = logging.getLogger("AyakaDatabase")

UNIFIED_MC_IDS = ("gs_aether", "gs_lumine", "hsr_caelus", "hsr_stelle")
SESSION_TTL_SECONDS = 86400 * 30


def is_session_expired(created_at: Optional[float], now_ts: Optional[float] = None) -> bool:
    """Kiểm tra phiên đăng nhập Web Dashboard đã quá hạn 30 ngày hay chưa."""
    if created_at is None:
        return True
    try:
        ts = float(created_at)
    except (TypeError, ValueError):
        return True
    if ts <= 0:
        return True
    current = float(now_ts) if now_ts is not None else time.time()
    return (current - ts) > SESSION_TTL_SECONDS


def normalize_schedule_time(raw: str) -> Optional[str]:
    """Chuẩn hóa giờ nhắc nhở về dạng HH:MM (24h), trả về None nếu không hợp lệ."""
    text = (raw or "").strip()
    if ":" not in text:
        return None
    parts = text.split(":", 1)
    if len(parts) != 2:
        return None
    try:
        hour = int(parts[0].strip())
        minute = int(parts[1].strip())
    except ValueError:
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return f"{hour:02d}:{minute:02d}"


def normalize_character_id(char_id: str) -> str:
    """Gộp các biến thể nguyên tố cũ của Nhà Lữ Hành / Nhà Khai Phá về ID chung."""
    for base_id in UNIFIED_MC_IDS:
        if char_id == base_id or char_id.startswith(f"{base_id}_"):
            return base_id
    return char_id

class AyakaDatabase:
    def __init__(self):
        # Lấy DATABASE_URL từ biến môi trường (Lấy từ Supabase/Neon)
        self.db_url = os.getenv("DATABASE_URL")
        self.pool = None
        self._ram_chat_history: dict[str, list[dict[str, str]]] = {}
        self._ram_seen_giftcodes: dict[str, set[str]] = {}
        self._ram_music_history: dict[str, list[dict[str, Any]]] = {}
        self._ram_music_favorites: dict[str, list[dict[str, Any]]] = {}
        self._ram_user_memories: dict[str, list[dict[str, Any]]] = {}
        self._ram_memory_seq: int = 0
        self._ram_affection: dict[str, int] = {}
        self._ram_guild_roles: dict[str, dict[str, dict[str, str]]] = {}
        self._ram_users: dict[str, dict[str, Any]] = {}
        self._ram_event_rewards: dict[str, dict[str, Any]] = {}

    async def init_db(self):
        """Khởi tạo database và các bảng nếu chưa có."""
        if not self.db_url:
            logger.warning("Không tìm thấy DATABASE_URL trong .env. Bot sẽ chạy với trí nhớ rỗng (RAM)!")
            return

        try:
            # Tạo Connection Pool cho PostgreSQL (giới hạn 5 kết nối để không vượt quá giới hạn 15 của Supabase free tier)
            self.pool = await asyncpg.create_pool(self.db_url, min_size=1, max_size=5)
            
            async with self.pool.acquire() as db:
                # Bảng Users (Level, EXP) - dùng DOUBLE PRECISION thay cho REAL nếu cần, nhưng PostgreSQL hỗ trợ REAL.
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS users (
                        user_id TEXT PRIMARY KEY,
                        exp INTEGER DEFAULT 0,
                        level INTEGER DEFAULT 1,
                        last_message_time REAL DEFAULT 0
                    )
                ''')
                
                # Bảng lưu phiên đăng nhập Web Dashboard
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS web_sessions (
                        session_id TEXT PRIMARY KEY,
                        user_id TEXT,
                        discord_data TEXT,
                        created_at REAL
                    )
                ''')
                
                # Cập nhật schema cho bảng users
                try:
                    await db.execute('ALTER TABLE users ADD COLUMN IF NOT EXISTS affection INTEGER DEFAULT 0')
                    await db.execute('ALTER TABLE users ADD COLUMN IF NOT EXISTS streak INTEGER DEFAULT 0')
                    await db.execute('ALTER TABLE users ADD COLUMN IF NOT EXISTS last_daily_claim REAL DEFAULT 0')
                    await db.execute('ALTER TABLE users ADD COLUMN IF NOT EXISTS last_monthly_claim REAL DEFAULT 0')
                    await db.execute('ALTER TABLE users ADD COLUMN IF NOT EXISTS primogems INTEGER DEFAULT 0')
                    await db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS selected_character TEXT DEFAULT 'ayaka'")
                    await db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS rank_theme TEXT DEFAULT 'ayaka'")
                    await db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS equipped_pet TEXT DEFAULT ''")
                    await db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS custom_display_name TEXT DEFAULT ''")
                    await db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS custom_title TEXT DEFAULT ''")
                    await db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS custom_title_role_id TEXT DEFAULT ''")
                    await db.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS nick_badge_enabled INTEGER DEFAULT 1")
                except Exception as e:
                    logger.warning(f"Lỗi khi Alter Table users (có thể đã tồn tại): {e}")
                
                # Bảng Gacha Pity
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS gacha_pity (
                        user_id TEXT PRIMARY KEY,
                        pity_4star INTEGER DEFAULT 0,
                        pity_5star INTEGER DEFAULT 0,
                        total_pulls INTEGER DEFAULT 0
                    )
                ''')
                
                # Bảng Gacha Inventory
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS gacha_inventory (
                        id SERIAL PRIMARY KEY,
                        user_id TEXT,
                        character_id TEXT,
                        game TEXT,
                        copies INTEGER DEFAULT 1,
                        UNIQUE(user_id, character_id)
                    )
                ''')
                
                # Bảng Chat History (Trí nhớ AI)
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS chat_history (
                        channel_id TEXT PRIMARY KEY,
                        history_json TEXT
                    )
                ''')
                
                # Bảng Guild Config (Cấu hình máy chủ)
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS guild_config (
                        guild_id TEXT PRIMARY KEY,
                        prefix TEXT DEFAULT '!',
                        ai_channel_id TEXT,
                        temp_voice_hub_id TEXT DEFAULT ''
                    )
                ''')
                try:
                    await db.execute("ALTER TABLE guild_config ADD COLUMN IF NOT EXISTS temp_voice_hub_id TEXT DEFAULT ''")
                except Exception as e:
                    logger.warning(f"Lỗi Alter Table guild_config: {e}")

                # Bảng Nhắc Hẹn Cá Nhân (!remind)
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS reminders (
                        id SERIAL PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        guild_id TEXT,
                        channel_id TEXT NOT NULL,
                        message TEXT NOT NULL,
                        remind_at REAL NOT NULL,
                        created_at REAL NOT NULL
                    )
                ''')
                
                # Bảng Lịch Trình (Scheduled Tasks)
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS scheduled_tasks (
                        id SERIAL PRIMARY KEY,
                        guild_id TEXT NOT NULL,
                        channel_id TEXT NOT NULL,
                        time_str TEXT NOT NULL,
                        prompt TEXT NOT NULL,
                        weather_location TEXT
                    )
                ''')

                # Bảng Túi Đồ & Vật Phẩm Cửa Hàng (Theme !rank, Thú cưng, Buff)
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS user_inventory (
                        id SERIAL PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        item_id TEXT NOT NULL,
                        item_type TEXT NOT NULL,
                        quantity INTEGER DEFAULT 1,
                        acquired_at REAL DEFAULT 0,
                        UNIQUE(user_id, item_id)
                    )
                ''')

                # Bảng Lịch Sử Chuyển Nguyên Thạch (!give - giới hạn 500/tháng/người nhận)
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS give_transfers (
                        id SERIAL PRIMARY KEY,
                        sender_id TEXT NOT NULL,
                        receiver_id TEXT NOT NULL,
                        month_key TEXT NOT NULL,
                        amount INTEGER NOT NULL,
                        created_at REAL DEFAULT 0
                    )
                ''')

                # Bảng Giftcode đã gửi thông báo tự động (chống trùng khi Render restart)
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS seen_giftcodes (
                        game TEXT NOT NULL,
                        code TEXT NOT NULL,
                        seen_at REAL DEFAULT 0,
                        PRIMARY KEY (game, code)
                    )
                ''')

                # Bảng Lịch Sử Nghe Nhạc (Giai đoạn 17)
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS music_history (
                        id SERIAL PRIMARY KEY,
                        guild_id TEXT NOT NULL,
                        user_id TEXT NOT NULL DEFAULT '',
                        video_id TEXT NOT NULL DEFAULT '',
                        title TEXT NOT NULL,
                        artist TEXT DEFAULT '',
                        webpage_url TEXT NOT NULL,
                        thumbnail TEXT DEFAULT '',
                        duration INTEGER DEFAULT 0,
                        play_count INTEGER DEFAULT 1,
                        last_played_at REAL NOT NULL,
                        UNIQUE(guild_id, webpage_url)
                    )
                ''')

                # Bảng Bài Hát Yêu Thích (Giai đoạn 17)
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS music_favorites (
                        id SERIAL PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        video_id TEXT NOT NULL DEFAULT '',
                        title TEXT NOT NULL,
                        artist TEXT DEFAULT '',
                        webpage_url TEXT NOT NULL,
                        thumbnail TEXT DEFAULT '',
                        duration INTEGER DEFAULT 0,
                        added_at REAL NOT NULL,
                        UNIQUE(user_id, webpage_url)
                    )
                ''')

                # Bảng Trí Nhớ Dài Hạn Về Người Dùng (Giai đoạn 17)
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS user_memories (
                        id SERIAL PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        fact TEXT NOT NULL,
                        created_at REAL NOT NULL,
                        updated_at REAL NOT NULL
                    )
                ''')

                # Bảng Cấu Hình Chia Role Tự Động Theo Server (Giai đoạn 18)
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS guild_roles (
                        guild_id TEXT NOT NULL,
                        role_key TEXT NOT NULL,
                        role_id TEXT NOT NULL,
                        role_type TEXT NOT NULL DEFAULT 'game',
                        PRIMARY KEY (guild_id, role_key)
                    )
                ''')

                # Bảng Khóa Sự Kiện Phát Quà Toàn Server (Chống phát trùng khi restart)
                await db.execute('''
                    CREATE TABLE IF NOT EXISTS event_rewards (
                        event_key TEXT PRIMARY KEY,
                        amount INTEGER NOT NULL,
                        recipient_count INTEGER DEFAULT 0,
                        distributed_at REAL NOT NULL
                    )
                ''')

                # Bật Row-Level Security (RLS) để khóa truy cập công khai qua Supabase API
                for table in (
                    "users",
                    "web_sessions",
                    "gacha_pity",
                    "gacha_inventory",
                    "chat_history",
                    "guild_config",
                    "scheduled_tasks",
                    "user_inventory",
                    "give_transfers",
                    "reminders",
                    "seen_giftcodes",
                    "music_history",
                    "music_favorites",
                    "user_memories",
                    "guild_roles",
                    "event_rewards",
                ):
                    try:
                        await db.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
                    except Exception as rls_err:
                        logger.warning(f"Không thể bật RLS cho bảng {table}: {rls_err}")
            logger.info("Đã kết nối và khởi tạo Database PostgreSQL thành công!")
        except Exception as e:
            logger.error(f"Lỗi khởi tạo Database PostgreSQL: {e}")

    # --- Các hàm lưu Giftcode đã thông báo (tự động báo code mới mỗi 60 phút) ---
    async def get_seen_giftcodes(self, game: str) -> set[str]:
        """Lấy tập mã Giftcode (viết hoa) đã ghi nhận cho từng game HoYoverse."""
        gkey = str(game or "").strip().lower()
        if not self.pool:
            return set(self._ram_seen_giftcodes.get(gkey, set()))
        try:
            async with self.pool.acquire() as db:
                rows = await db.fetch('SELECT code FROM seen_giftcodes WHERE game = $1', gkey)
                return {str(r["code"]).upper() for r in rows}
        except Exception as e:
            logger.error(f"Lỗi get_seen_giftcodes({gkey}): {e}")
            return set(self._ram_seen_giftcodes.get(gkey, set()))

    async def mark_giftcodes_seen(self, game: str, codes: list[str]) -> None:
        """Ghi nhận các mã Giftcode đã xử lý để không bao giờ gửi trùng."""
        gkey = str(game or "").strip().lower()
        clean_codes = sorted({str(c).strip().upper() for c in codes if str(c).strip()})
        if not clean_codes:
            return
        self._ram_seen_giftcodes.setdefault(gkey, set()).update(clean_codes)
        if not self.pool:
            return
        now_ts = datetime.now(pytz.timezone("Asia/Ho_Chi_Minh")).timestamp()
        try:
            async with self.pool.acquire() as db:
                await db.executemany(
                    '''
                    INSERT INTO seen_giftcodes (game, code, seen_at)
                    VALUES ($1, $2, $3)
                    ON CONFLICT (game, code) DO NOTHING
                    ''',
                    [(gkey, code, float(now_ts)) for code in clean_codes],
                )
        except Exception as e:
            logger.error(f"Lỗi mark_giftcodes_seen({gkey}): {e}")

    # --- Các hàm Lịch Sử Trò Chuyện (tái sử dụng bảng chat_history đã bật RLS) ---
    @staticmethod
    def _sanitize_chat_messages(raw: Any, limit: int = 12) -> list[dict[str, str]]:
        if not isinstance(raw, list):
            return []
        cleaned: list[dict[str, str]] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            role = str(item.get("role") or "").strip().lower()
            content = str(item.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                cleaned.append({"role": role, "content": content[:1200]})
        return cleaned[-limit:] if limit > 0 else cleaned

    async def get_chat_history(self, session_key: str, limit: int = 12) -> list[dict[str, str]]:
        """Lấy lịch sử hội thoại gần nhất của cặp channel/user từ PostgreSQL (fallback RAM)."""
        key = str(session_key)
        if not self.pool:
            return list(self._ram_chat_history.get(key, [])[-limit:])
        try:
            async with self.pool.acquire() as db:
                raw_json = await db.fetchval(
                    'SELECT history_json FROM chat_history WHERE channel_id = $1',
                    key,
                )
                if not raw_json:
                    return []
                return self._sanitize_chat_messages(json.loads(raw_json), limit=limit)
        except Exception as e:
            logger.error(f"Lỗi get_chat_history: {e}")
            return list(self._ram_chat_history.get(key, [])[-limit:])

    async def save_chat_history(self, session_key: str, messages: list[dict[str, str]], max_messages: int = 12) -> None:
        """Lưu lịch sử hội thoại gần nhất vào bảng chat_history (giới hạn dung lượng gọn nhẹ)."""
        key = str(session_key)
        trimmed = self._sanitize_chat_messages(messages, limit=max_messages)
        if key not in self._ram_chat_history and len(self._ram_chat_history) >= 100:
            oldest_key = next(iter(self._ram_chat_history))
            self._ram_chat_history.pop(oldest_key, None)
        self._ram_chat_history[key] = trimmed
        if not self.pool:
            return
        try:
            payload = json.dumps(trimmed, ensure_ascii=False)
            async with self.pool.acquire() as db:
                await db.execute(
                    '''
                    INSERT INTO chat_history (channel_id, history_json)
                    VALUES ($1, $2)
                    ON CONFLICT (channel_id) DO UPDATE SET history_json = EXCLUDED.history_json
                    ''',
                    key,
                    payload,
                )
        except Exception as e:
            logger.error(f"Lỗi save_chat_history: {e}")

    async def clear_chat_history(self, session_key: str) -> None:
        """Xóa lịch sử hội thoại của một phiên."""
        key = str(session_key)
        self._ram_chat_history.pop(key, None)
        if not self.pool:
            return
        try:
            async with self.pool.acquire() as db:
                await db.execute('DELETE FROM chat_history WHERE channel_id = $1', key)
        except Exception as e:
            logger.error(f"Lỗi clear_chat_history: {e}")

    # --- Các hàm Nhắc Hẹn (!remind) & Temp Voice Hub (!tempvoice) ---
    async def add_reminder(
        self,
        user_id: str,
        guild_id: Optional[str],
        channel_id: str,
        message: str,
        remind_at: float,
    ) -> Optional[int]:
        """Tạo lời nhắc cá nhân mới trong PostgreSQL."""
        if not self.pool:
            return None
        now_ts = datetime.now(pytz.timezone("Asia/Ho_Chi_Minh")).timestamp()
        try:
            async with self.pool.acquire() as db:
                rem_id = await db.fetchval(
                    '''
                    INSERT INTO reminders (user_id, guild_id, channel_id, message, remind_at, created_at)
                    VALUES ($1, $2, $3, $4, $5, $6)
                    RETURNING id
                    ''',
                    str(user_id),
                    str(guild_id) if guild_id else "",
                    str(channel_id),
                    message,
                    float(remind_at),
                    float(now_ts),
                )
                return int(rem_id) if rem_id is not None else None
        except Exception as e:
            logger.error(f"Lỗi add_reminder: {e}")
            return None

    async def get_due_reminders(self, now_ts: float) -> list[dict[str, Any]]:
        """Lấy danh sách các lời nhắc đã tới hạn."""
        if not self.pool:
            return []
        try:
            async with self.pool.acquire() as db:
                rows = await db.fetch(
                    'SELECT id, user_id, guild_id, channel_id, message, remind_at, created_at FROM reminders WHERE remind_at <= $1 ORDER BY remind_at ASC',
                    float(now_ts),
                )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"Lỗi get_due_reminders: {e}")
            return []

    async def get_user_reminders(self, user_id: str) -> list[dict[str, Any]]:
        """Lấy các lời nhắc chưa kích hoạt của một người dùng."""
        if not self.pool:
            return []
        try:
            async with self.pool.acquire() as db:
                rows = await db.fetch(
                    'SELECT id, user_id, guild_id, channel_id, message, remind_at, created_at FROM reminders WHERE user_id = $1 ORDER BY remind_at ASC',
                    str(user_id),
                )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"Lỗi get_user_reminders: {e}")
            return []

    async def delete_reminder(self, reminder_id: int, user_id: Optional[str] = None) -> bool:
        """Xóa lời nhắc theo ID (nếu truyền user_id thì kiểm tra đúng chủ sở hữu)."""
        if not self.pool:
            return False
        try:
            async with self.pool.acquire() as db:
                if user_id is not None:
                    res = await db.execute(
                        'DELETE FROM reminders WHERE id = $1 AND user_id = $2',
                        int(reminder_id),
                        str(user_id),
                    )
                else:
                    res = await db.execute('DELETE FROM reminders WHERE id = $1', int(reminder_id))
                return res != "DELETE 0"
        except Exception as e:
            logger.error(f"Lỗi delete_reminder: {e}")
            return False

    async def set_temp_voice_hub(self, guild_id: str, channel_id: str) -> bool:
        """Lưu ID kênh Voice Hub tự tạo phòng cho máy chủ."""
        if not self.pool:
            return False
        try:
            async with self.pool.acquire() as db:
                await db.execute(
                    '''
                    INSERT INTO guild_config (guild_id, temp_voice_hub_id)
                    VALUES ($1, $2)
                    ON CONFLICT (guild_id) DO UPDATE SET temp_voice_hub_id = EXCLUDED.temp_voice_hub_id
                    ''',
                    str(guild_id),
                    str(channel_id),
                )
            return True
        except Exception as e:
            logger.error(f"Lỗi set_temp_voice_hub: {e}")
            return False

    async def get_temp_voice_hub(self, guild_id: str) -> str:
        """Lấy ID kênh Voice Hub hiện tại của máy chủ."""
        if not self.pool:
            return ""
        try:
            async with self.pool.acquire() as db:
                val = await db.fetchval(
                    'SELECT temp_voice_hub_id FROM guild_config WHERE guild_id = $1',
                    str(guild_id),
                )
                return str(val or "")
        except Exception as e:
            logger.error(f"Lỗi get_temp_voice_hub: {e}")
            return ""

    async def get_all_temp_voice_hubs(self) -> dict[str, str]:
        """Nạp toàn bộ danh sách Voice Hub đã cấu hình để lắng nghe sự kiện voice."""
        if not self.pool:
            return {}
        try:
            async with self.pool.acquire() as db:
                rows = await db.fetch(
                    "SELECT guild_id, temp_voice_hub_id FROM guild_config WHERE temp_voice_hub_id IS NOT NULL AND temp_voice_hub_id <> ''"
                )
                return {str(r["guild_id"]): str(r["temp_voice_hub_id"]) for r in rows}
        except Exception as e:
            logger.error(f"Lỗi get_all_temp_voice_hubs: {e}")
            return {}

    # --- Các hàm cho Hệ thống Level (EXP) ---
    async def add_exp(self, user_id: str, amount: int) -> dict:
        """Cộng EXP cho user (kẹp trần MAX_LEVEL = 10). Trả về dict thông tin level up nếu có."""
        user_id = str(user_id)
        if not self.pool:
            return {"leveled_up": False, "new_level": 1, "exp": 0, "is_max_level": False}

        async with self.pool.acquire() as db:
            row = await db.fetchrow('SELECT exp, level FROM users WHERE user_id = $1', user_id)

            if row is None:
                exp = amount
                level = 1
                await db.execute('INSERT INTO users (user_id, exp, level) VALUES ($1, $2, $3)', user_id, exp, level)
            else:
                exp = int(row['exp'] or 0) + amount
                level = int(row['level'] or 1)
                await db.execute('UPDATE users SET exp = $1 WHERE user_id = $2', exp, user_id)

            # Tính level mới theo đường cong cũ, kẹp trần tối đa MAX_LEVEL (10)
            raw_level = max(1, math.floor((-1 + math.sqrt(9 + 0.16 * exp)) / 2))
            new_level = min(MAX_LEVEL, raw_level)
            leveled_up = False

            if new_level != level:
                await db.execute('UPDATE users SET level = $1 WHERE user_id = $2', new_level, user_id)
                leveled_up = new_level > level

            return {
                "leveled_up": leveled_up,
                "new_level": new_level,
                "exp": exp,
                "is_max_level": new_level >= MAX_LEVEL,
            }

    async def get_user_stats(self, user_id: str):
        """Lấy thông tin cấp độ của user (kẹp trần MAX_LEVEL)."""
        if not self.pool:
            u = self._ram_users.get(str(user_id))
            if u:
                return {"exp": int(u.get("exp") or 0), "level": min(MAX_LEVEL, int(u.get("level") or 1))}
            return {"exp": 0, "level": 1}
        async with self.pool.acquire() as db:
            row = await db.fetchrow('SELECT exp, level FROM users WHERE user_id = $1', str(user_id))
            if row:
                return {"exp": int(row['exp'] or 0), "level": min(MAX_LEVEL, int(row['level'] or 1))}
            return {"exp": 0, "level": 1}

    async def get_user_profile(self, user_id: str) -> Optional[dict[str, Any]]:
        """Lấy toàn bộ profile user cho Web Dashboard & Discord (kẹp trần MAX_LEVEL)."""
        user_id = str(user_id)
        if not self.pool:
            u = self._ram_users.get(user_id)
            if not u:
                return None
            out = dict(u)
            out["level"] = min(MAX_LEVEL, max(1, int(out.get("level") or 1)))
            out["nick_badge_enabled"] = int(out.get("nick_badge_enabled", 1) if out.get("nick_badge_enabled") is not None else 1)
            return out
        async with self.pool.acquire() as db:
            row = await db.fetchrow('SELECT * FROM users WHERE user_id = $1', user_id)
            if row:
                out = dict(row)
                out["level"] = min(MAX_LEVEL, max(1, int(out.get("level") or 1)))
                out["nick_badge_enabled"] = int(out.get("nick_badge_enabled", 1) if out.get("nick_badge_enabled") is not None else 1)
                return out
            return None

    async def consume_title_change_and_save(
        self,
        user_id: str,
        new_title: str,
        role_id: str = "",
    ) -> dict[str, Any]:
        """Đổi Danh Hiệu riêng: miễn phí khi đạt MAX_LEVEL (10), ngược lại tốn 1 title_ticket hoặc 1.600 💎."""
        uid = str(user_id or "").strip()
        clean_title = " ".join(str(new_title or "").strip().split())[:32]
        if not uid or not clean_title:
            return {"success": False, "msg": "Danh hiệu không hợp lệ."}

        if not self.pool:
            u = self._ram_users.setdefault(uid, {
                "user_id": uid,
                "level": 1,
                "exp": 0,
                "primogems": 0,
                "title_tickets": 0,
                "custom_title": "",
                "custom_title_role_id": "",
            })
            lvl = min(MAX_LEVEL, max(1, int(u.get("level") or 1)))
            prev_role_id = str(u.get("custom_title_role_id") or "")
            if lvl >= MAX_LEVEL:
                cost_mode = "max_level_free"
            elif int(u.get("title_tickets") or 0) > 0:
                u["title_tickets"] = int(u["title_tickets"]) - 1
                cost_mode = "ticket"
            elif int(u.get("primogems") or 0) >= TITLE_CHANGE_PRICE:
                u["primogems"] = int(u["primogems"]) - TITLE_CHANGE_PRICE
                cost_mode = "primogems"
            else:
                return {
                    "success": False,
                    "msg": (
                        f"Cậu cần đạt **Cấp {MAX_LEVEL} 👑** (đổi miễn phí), có **1 Vé Đổi Danh Hiệu (`title_ticket`)**, "
                        f"hoặc **{TITLE_CHANGE_PRICE:,} 💎 Nguyên Thạch** (hiện có **{int(u.get('primogems') or 0):,} 💎**)."
                    ),
                }
            u["custom_title"] = clean_title
            if role_id:
                u["custom_title_role_id"] = str(role_id)
            return {
                "success": True,
                "cost_mode": cost_mode,
                "title": clean_title,
                "balance": int(u.get("primogems") or 0),
                "level": lvl,
                "prev_role_id": prev_role_id,
            }

        try:
            async with self.pool.acquire() as db:
                async with db.transaction():
                    await db.execute('INSERT INTO users (user_id, primogems, level) VALUES ($1, 0, 1) ON CONFLICT (user_id) DO NOTHING', uid)
                    row = await db.fetchrow(
                        'SELECT level, primogems, COALESCE(custom_title_role_id, \'\') AS prev_role_id FROM users WHERE user_id = $1 FOR UPDATE',
                        uid,
                    )
                    lvl = min(MAX_LEVEL, max(1, int(row["level"] or 1)))
                    primos = int(row["primogems"] or 0)
                    prev_role_id = str(row["prev_role_id"] or "")

                    if lvl >= MAX_LEVEL:
                        cost_mode = "max_level_free"
                        new_bal = primos
                    else:
                        new_qty = await db.fetchval(
                            '''
                            UPDATE user_inventory
                            SET quantity = quantity - 1
                            WHERE user_id = $1 AND item_id = 'title_ticket' AND quantity > 0
                            RETURNING quantity
                            ''',
                            uid,
                        )
                        if new_qty is not None:
                            cost_mode = "ticket"
                            new_bal = primos
                            if new_qty <= 0:
                                await db.execute(
                                    "DELETE FROM user_inventory WHERE user_id = $1 AND item_id = 'title_ticket' AND quantity <= 0",
                                    uid,
                                )
                        elif primos >= TITLE_CHANGE_PRICE:
                            cost_mode = "primogems"
                            new_bal = int(await db.fetchval(
                                'UPDATE users SET primogems = primogems - $1 WHERE user_id = $2 RETURNING primogems',
                                TITLE_CHANGE_PRICE, uid,
                            ))
                        else:
                            return {
                                "success": False,
                                "msg": (
                                    f"Cậu cần đạt **Cấp {MAX_LEVEL} 👑** (đổi miễn phí), có **1 Vé Đổi Danh Hiệu (`title_ticket`)**, "
                                    f"hoặc **{TITLE_CHANGE_PRICE:,} 💎 Nguyên Thạch** (hiện có **{primos:,} 💎**)."
                                ),
                            }

                    if role_id:
                        await db.execute(
                            'UPDATE users SET custom_title = $1, custom_title_role_id = $2 WHERE user_id = $3',
                            clean_title, str(role_id), uid,
                        )
                    else:
                        await db.execute(
                            'UPDATE users SET custom_title = $1 WHERE user_id = $2',
                            clean_title, uid,
                        )

            return {
                "success": True,
                "cost_mode": cost_mode,
                "title": clean_title,
                "balance": int(new_bal),
                "level": lvl,
                "prev_role_id": prev_role_id,
            }
        except Exception as e:
            logger.error(f"Lỗi consume_title_change_and_save: {e}")
            return {"success": False, "msg": "Có lỗi xảy ra khi đổi danh hiệu lúc này."}

    async def update_custom_title_role_id(self, user_id: str, role_id: str) -> None:
        uid = str(user_id or "").strip()
        rid = str(role_id or "").strip()
        if not uid:
            return
        if not self.pool:
            if uid in self._ram_users:
                self._ram_users[uid]["custom_title_role_id"] = rid
            return
        try:
            async with self.pool.acquire() as db:
                await db.execute('UPDATE users SET custom_title_role_id = $1 WHERE user_id = $2', rid, uid)
        except Exception as e:
            logger.error(f"Lỗi update_custom_title_role_id: {e}")

    async def set_nick_badge_enabled(self, user_id: str, enabled: bool) -> bool:
        """Bật/tắt tự động gắn huy hiệu thành tựu lên biệt danh Discord."""
        uid = str(user_id or "").strip()
        if not uid:
            return False
        flag = 1 if enabled else 0
        if not self.pool:
            u = self._ram_users.setdefault(uid, {"user_id": uid, "level": 1, "exp": 0, "primogems": 0})
            u["nick_badge_enabled"] = flag
            return True
        try:
            async with self.pool.acquire() as db:
                await db.execute(
                    '''
                    INSERT INTO users (user_id, nick_badge_enabled)
                    VALUES ($1, $2)
                    ON CONFLICT (user_id) DO UPDATE SET nick_badge_enabled = EXCLUDED.nick_badge_enabled
                    ''',
                    uid,
                    flag,
                )
            return True
        except Exception as e:
            logger.error(f"Lỗi set_nick_badge_enabled: {e}")
            return False

    async def get_event_reward_status(self, event_key: str) -> Optional[dict[str, Any]]:
        """Kiểm tra trạng thái 1 sự kiện phát quà toàn server đã được phát hay chưa."""
        key = str(event_key or "").strip()
        if not key:
            return None
        if not self.pool:
            row = self._ram_event_rewards.get(key)
            return dict(row) if row else None
        try:
            async with self.pool.acquire() as db:
                row = await db.fetchrow(
                    'SELECT event_key, amount, recipient_count, distributed_at FROM event_rewards WHERE event_key = $1',
                    key,
                )
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"Lỗi get_event_reward_status: {e}")
            return None

    async def distribute_event_primogems_once(
        self,
        event_key: str,
        user_ids: list[str],
        amount: int,
        include_existing_db_users: bool = True,
        exclude_user_ids: Optional[set[str]] = None,
    ) -> dict[str, Any]:
        """Phát Nguyên Thạch toàn server đúng 1 lần duy nhất (khóa nguyên tử qua bảng event_rewards)."""
        key = str(event_key or "").strip()
        amt = int(amount)
        if not key or amt <= 0:
            return {"distributed": False, "already_done": False, "recipient_count": 0, "amount": amt}

        excluded = {str(x).strip() for x in (exclude_user_ids or set()) if str(x).strip()}

        if not self.pool:
            if key in self._ram_event_rewards:
                return {
                    "distributed": False,
                    "already_done": True,
                    "recipient_count": int(self._ram_event_rewards[key].get("recipient_count", 0)),
                    "amount": amt,
                }
            targets = {str(u).strip() for u in user_ids if str(u).strip()}
            if include_existing_db_users:
                targets |= set(self._ram_users.keys())
            targets -= excluded
            for uid in sorted(targets):
                u = self._ram_users.setdefault(uid, {"user_id": uid, "level": 1, "exp": 0, "primogems": 0})
                u["primogems"] = int(u.get("primogems") or 0) + amt
            self._ram_event_rewards[key] = {
                "event_key": key,
                "amount": amt,
                "recipient_count": len(targets),
                "distributed_at": time.time(),
            }
            return {"distributed": True, "already_done": False, "recipient_count": len(targets), "amount": amt}

        try:
            async with self.pool.acquire() as db:
                async with db.transaction():
                    claimed = await db.fetchval(
                        '''
                        INSERT INTO event_rewards (event_key, amount, recipient_count, distributed_at)
                        VALUES ($1, $2, 0, EXTRACT(EPOCH FROM NOW()))
                        ON CONFLICT (event_key) DO NOTHING
                        RETURNING event_key
                        ''',
                        key,
                        amt,
                    )
                    if not claimed:
                        existing_cnt = await db.fetchval(
                            'SELECT recipient_count FROM event_rewards WHERE event_key = $1',
                            key,
                        )
                        return {
                            "distributed": False,
                            "already_done": True,
                            "recipient_count": int(existing_cnt or 0),
                            "amount": amt,
                        }

                    targets = {str(u).strip() for u in user_ids if str(u).strip()}
                    if include_existing_db_users:
                        rows = await db.fetch('SELECT user_id FROM users')
                        targets |= {str(r["user_id"]).strip() for r in rows if r["user_id"]}
                    targets -= excluded

                    for uid in sorted(targets):
                        await db.execute(
                            '''
                            INSERT INTO users (user_id, primogems)
                            VALUES ($1, $2)
                            ON CONFLICT (user_id) DO UPDATE SET primogems = users.primogems + EXCLUDED.primogems
                            ''',
                            uid,
                            amt,
                        )
                    await db.execute(
                        'UPDATE event_rewards SET recipient_count = $1 WHERE event_key = $2',
                        len(targets),
                        key,
                    )
                    return {"distributed": True, "already_done": False, "recipient_count": len(targets), "amount": amt}
        except Exception as e:
            logger.error(f"Lỗi distribute_event_primogems_once ({key}): {e}")
            return {"distributed": False, "already_done": False, "recipient_count": 0, "amount": amt, "error": str(e)}

    async def grant_primogems_bulk(self, user_ids: list[str], amount: int) -> int:
        """Cộng Nguyên Thạch hàng loạt cho danh sách thành viên (dùng cho lệnh chủ bot !grantall)."""
        amt = int(amount)
        targets = sorted({str(u).strip() for u in user_ids if str(u).strip()})
        if amt <= 0 or not targets:
            return 0
        if not self.pool:
            for uid in targets:
                u = self._ram_users.setdefault(uid, {"user_id": uid, "level": 1, "exp": 0, "primogems": 0})
                u["primogems"] = int(u.get("primogems") or 0) + amt
            return len(targets)
        try:
            async with self.pool.acquire() as db:
                async with db.transaction():
                    for uid in targets:
                        await db.execute(
                            '''
                            INSERT INTO users (user_id, primogems)
                            VALUES ($1, $2)
                            ON CONFLICT (user_id) DO UPDATE SET primogems = users.primogems + EXCLUDED.primogems
                            ''',
                            uid,
                            amt,
                        )
            return len(targets)
        except Exception as e:
            logger.error(f"Lỗi grant_primogems_bulk: {e}")
            return 0

    async def claim_daily(self, user_id: str) -> dict[str, Any]:
        """Thực hiện điểm danh hàng ngày nhận Nguyên Thạch và duy trì chuỗi."""
        user_id = str(user_id)
        if not self.pool:
            return {"success": False, "msg": "Không thể kết nối DB."}

        vn_tz = pytz.timezone('Asia/Ho_Chi_Minh')
        now_vn = datetime.now(vn_tz)
        now_ts = now_vn.timestamp()

        # Tính thời điểm 3h sáng gần nhất
        reset_today = vn_tz.localize(datetime.combine(now_vn.date(), datetime.strptime("03:00", "%H:%M").time()))
        last_reset = reset_today - timedelta(days=1) if now_vn < reset_today else reset_today
        last_reset_ts = last_reset.timestamp()
        previous_reset_ts = (last_reset - timedelta(days=1)).timestamp()

        async with self.pool.acquire() as db:
            row = await db.fetchrow(
                'SELECT streak, last_daily_claim, primogems, equipped_pet FROM users WHERE user_id = $1',
                user_id,
            )
            if not row:
                await db.execute(
                    'INSERT INTO users (user_id, streak, last_daily_claim, primogems, affection) VALUES ($1, $2, $3, $4, $5)',
                    user_id, 1, now_ts, 160, 5,
                )
                return {
                    "success": True,
                    "streak": 1,
                    "primos_gained": 160,
                    "pet_bonus": 0,
                    "pet_name": "",
                    "affection_gained": 5,
                }

            last_claim = row['last_daily_claim'] or 0
            streak = row['streak'] or 0
            equipped_pet = row['equipped_pet'] or ''
            pet_info = SHOP_PETS.get(equipped_pet, {})
            pet_bonus = int(pet_info.get('daily_bonus', 0) or 0)
            pet_name = str(pet_info.get('name', ''))

            # Đã điểm danh trong chu kỳ hiện tại (từ 03:00 sáng gần nhất tới nay)
            if last_claim >= last_reset_ts:
                next_reset = last_reset + timedelta(days=1)
                hours_left = int((next_reset.timestamp() - now_ts) / 3600) + 1
                return {"success": False, "msg": f"Cậu đã điểm danh hôm nay rồi! Hãy quay lại sau khoảng {hours_left} giờ nữa nhé (từ 03:00 sáng)."}

            # Mất chuỗi nếu bỏ lỡ 1 chu kỳ ngày trọn vẹn
            streak = 1 if last_claim < previous_reset_ts else streak + 1
            primos_gained = 160 + pet_bonus

            await db.execute(
                '''
                UPDATE users
                SET streak = $1, last_daily_claim = $2, primogems = primogems + $3,
                    affection = COALESCE(affection, 0) + 5
                WHERE user_id = $4
                ''',
                streak, now_ts, primos_gained, user_id,
            )

            return {
                "success": True,
                "streak": streak,
                "primos_gained": primos_gained,
                "pet_bonus": pet_bonus,
                "pet_name": pet_name,
                "affection_gained": 5,
            }

    async def claim_monthly(self, user_id: str) -> dict[str, Any]:
        user_id = str(user_id)
        if not self.pool: return {"success": False, "msg": "Không thể kết nối DB."}
        
        vn_tz = pytz.timezone('Asia/Ho_Chi_Minh')
        now_vn = datetime.now(vn_tz)
        now_ts = now_vn.timestamp()
        
        # Reset vào ngày 1 hàng tháng lúc 03:00 Sáng
        reset_this_month = vn_tz.localize(datetime(now_vn.year, now_vn.month, 1, 3, 0))
        
        if now_vn < reset_this_month:
            # Nếu hiện tại < 3h sáng ngày 1, thì reset của tháng này vẫn là mùng 1 tháng trước
            prev_month = now_vn.month - 1 if now_vn.month > 1 else 12
            prev_year = now_vn.year if now_vn.month > 1 else now_vn.year - 1
            last_reset = vn_tz.localize(datetime(prev_year, prev_month, 1, 3, 0))
        else:
            last_reset = reset_this_month
            
        last_reset_ts = last_reset.timestamp()
        
        async with self.pool.acquire() as db:
            row = await db.fetchrow('SELECT last_monthly_claim FROM users WHERE user_id = $1', user_id)
            
            # Khởi tạo user nếu chưa có
            if not row:
                await db.execute('INSERT INTO users (user_id, last_monthly_claim, primogems) VALUES ($1, $2, $3)', user_id, now_ts, 1600)
                return {"success": True, "primos_gained": 1600}
                
            last_claim = row['last_monthly_claim'] or 0
            if last_claim >= last_reset_ts:
                # Tính tháng tiếp theo
                next_month = last_reset.month + 1 if last_reset.month < 12 else 1
                next_year = last_reset.year if last_reset.month < 12 else last_reset.year + 1
                next_reset = vn_tz.localize(datetime(next_year, next_month, 1, 3, 0))
                days_left = (next_reset - now_vn).days
                return {"success": False, "msg": f"Cậu đã nhận quà tháng này rồi! Hãy quay lại sau khoảng {days_left} ngày nữa nhé."}
                
            await db.execute('UPDATE users SET last_monthly_claim = $1, primogems = primogems + $2 WHERE user_id = $3', now_ts, 1600, user_id)
            return {"success": True, "primos_gained": 1600}

    async def get_top_users(self, limit: int = 50) -> list:
        """Lấy danh sách người dùng top EXP (kẹp trần MAX_LEVEL)."""
        if not self.pool: return []
        async with self.pool.acquire() as db:
            rows = await db.fetch('SELECT user_id, exp, level FROM users ORDER BY exp DESC LIMIT $1', limit)
            return [
                {"user_id": r["user_id"], "exp": int(r["exp"] or 0), "level": min(MAX_LEVEL, max(1, int(r["level"] or 1)))}
                for r in rows
            ]

    # --- Các hàm cho Lịch Trình (Scheduled Tasks) ---
    async def add_schedule(self, guild_id: str, channel_id: str, time_str: str, prompt: str, weather_location: Optional[str] = None) -> tuple[bool, str]:
        """Thêm một lịch trình mới vào DB."""
        if not self.pool:
            return False, "Database không được khởi tạo (pool is None)."
        normalized_time = normalize_schedule_time(time_str)
        if not normalized_time:
            return False, f"Giờ kích hoạt `{time_str}` không hợp lệ (cần dạng HH:MM, vd 06:00 hoặc 22:00)."
        try:
            async with self.pool.acquire() as db:
                await db.execute('''
                    INSERT INTO scheduled_tasks (guild_id, channel_id, time_str, prompt, weather_location)
                    VALUES ($1, $2, $3, $4, $5)
                ''', str(guild_id), str(channel_id), normalized_time, prompt, weather_location)
            return True, "Thành công"
        except Exception as e:
            logger.error(f"Lỗi khi thêm lịch trình: {e}")
            return False, str(e)

    async def get_schedules(self, guild_id: Optional[str] = None) -> list[dict[str, Any]]:
        """Lấy danh sách lịch trình. Nếu truyền guild_id thì lấy theo server."""
        if not self.pool:
            return []
        async with self.pool.acquire() as db:
            if guild_id:
                rows = await db.fetch('SELECT * FROM scheduled_tasks WHERE guild_id = $1 ORDER BY time_str ASC, id ASC', str(guild_id))
            else:
                rows = await db.fetch('SELECT * FROM scheduled_tasks ORDER BY time_str ASC, id ASC')
            return [dict(row) for row in rows]

    async def get_schedule_by_id(self, schedule_id: int) -> Optional[dict[str, Any]]:
        """Lấy thông tin một lịch trình theo ID."""
        if not self.pool:
            return None
        try:
            async with self.pool.acquire() as db:
                row = await db.fetchrow('SELECT * FROM scheduled_tasks WHERE id = $1', int(schedule_id))
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"Lỗi get_schedule_by_id: {e}")
            return None

    async def delete_schedule(self, schedule_id: int) -> bool:
        """Xóa một lịch trình theo ID."""
        if not self.pool: return False
        try:
            async with self.pool.acquire() as db:
                result = await db.execute('DELETE FROM scheduled_tasks WHERE id = $1', schedule_id)
                return result != "DELETE 0"
        except Exception as e:
            logger.error(f"Lỗi khi xóa lịch trình: {e}")
            return False

    async def save_session(self, session_id, user_id, discord_data):
        """Lưu phiên bản web dashboard session."""
        if not self.pool:
            return
        try:
            discord_data_str = json.dumps(discord_data)
            async with self.pool.acquire() as db:
                await db.execute('''
                    INSERT INTO web_sessions (session_id, user_id, discord_data, created_at)
                    VALUES ($1, $2, $3, EXTRACT(EPOCH FROM NOW()))
                    ON CONFLICT (session_id) 
                    DO UPDATE SET user_id = EXCLUDED.user_id, discord_data = EXCLUDED.discord_data, created_at = EXTRACT(EPOCH FROM NOW())
                ''', session_id, user_id, discord_data_str)
        except Exception as e:
            logger.error(f"Lỗi save_session: {e}")

    async def get_session(self, session_id):
        """Lấy thông tin session (tự hủy nếu quá hạn 30 ngày)."""
        if not self.pool or not session_id:
            return None
        try:
            async with self.pool.acquire() as db:
                row = await db.fetchrow(
                    'SELECT user_id, discord_data, created_at FROM web_sessions WHERE session_id = $1',
                    session_id,
                )
                if row:
                    if is_session_expired(row["created_at"]):
                        await db.execute('DELETE FROM web_sessions WHERE session_id = $1', session_id)
                        return None
                    return {
                        "user_id": row["user_id"],
                        "discord_data": json.loads(row["discord_data"])
                    }
        except Exception as e:
            logger.error(f"Lỗi get_session: {e}")
        return None

    async def delete_session(self, session_id: str):
        """Xóa phiên đăng nhập Web Dashboard."""
        if not self.pool or not session_id:
            return
        try:
            async with self.pool.acquire() as db:
                await db.execute('DELETE FROM web_sessions WHERE session_id = $1', session_id)
        except Exception as e:
            logger.error(f"Lỗi delete_session: {e}")

    async def get_gacha_summary(self, user_id: str) -> dict:
        """Lấy thống kê Pity và số lượng nhân vật sở hữu (đã gộp bản thể)."""
        summary = {"pity_4star": 0, "pity_5star": 0, "total_pulls": 0, "owned_count": 0}
        if not self.pool:
            return summary
        uid = str(user_id)
        try:
            async with self.pool.acquire() as db:
                pity_row = await db.fetchrow(
                    'SELECT pity_4star, pity_5star, total_pulls FROM gacha_pity WHERE user_id = $1',
                    uid
                )
                if pity_row:
                    summary["pity_4star"] = pity_row["pity_4star"] or 0
                    summary["pity_5star"] = pity_row["pity_5star"] or 0
                    summary["total_pulls"] = pity_row["total_pulls"] or 0
                rows = await db.fetch(
                    'SELECT character_id FROM gacha_inventory WHERE user_id = $1 AND copies > 0',
                    uid
                )
                unique_ids = set()
                for r in rows:
                    unique_ids.add(normalize_character_id(r["character_id"]))
                summary["owned_count"] = len(unique_ids)
        except Exception as e:
            logger.error(f"Lỗi get_gacha_summary: {e}")
        return summary

    # --- Các hàm Kinh Tế (!give), Cửa Hàng (!shop / !buy / !equip / !bag) & Hồ Sơ Web ---
    async def get_user_inventory(self, user_id: str) -> list[dict[str, Any]]:
        """Lấy toàn bộ vật phẩm, theme, thú cưng mà user đang sở hữu."""
        if not self.pool:
            return []
        try:
            async with self.pool.acquire() as db:
                rows = await db.fetch(
                    'SELECT item_id, item_type, quantity, acquired_at FROM user_inventory WHERE user_id = $1 AND quantity > 0 ORDER BY id ASC',
                    str(user_id),
                )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"Lỗi get_user_inventory: {e}")
            return []

    async def get_item_quantity(self, user_id: str, item_id: str) -> int:
        if not self.pool:
            return 0
        try:
            async with self.pool.acquire() as db:
                qty = await db.fetchval(
                    'SELECT quantity FROM user_inventory WHERE user_id = $1 AND item_id = $2',
                    str(user_id), item_id,
                )
                return int(qty or 0)
        except Exception as e:
            logger.error(f"Lỗi get_item_quantity: {e}")
            return 0

    async def consume_buff(self, user_id: str, item_id: str) -> bool:
        """Tiêu hao 1 vật phẩm buff một cách nguyên tử, trả về True nếu dùng thành công."""
        if not self.pool:
            return False
        uid = str(user_id)
        try:
            async with self.pool.acquire() as db:
                new_qty = await db.fetchval(
                    '''
                    UPDATE user_inventory
                    SET quantity = quantity - 1
                    WHERE user_id = $1 AND item_id = $2 AND quantity > 0
                    RETURNING quantity
                    ''',
                    uid, item_id,
                )
                if new_qty is None:
                    return False
                if new_qty <= 0:
                    await db.execute(
                        'DELETE FROM user_inventory WHERE user_id = $1 AND item_id = $2 AND quantity <= 0',
                        uid, item_id,
                    )
                return True
        except Exception as e:
            logger.error(f"Lỗi consume_buff: {e}")
            return False

    async def buy_shop_item(self, user_id: str, item_id: str) -> dict[str, Any]:
        """Mua theme !rank, thú cưng hoặc buff từ Cửa Hàng."""
        item_key = (item_id or "").strip().lower()
        item = SHOP_CATALOG.get(item_key)
        if not item:
            return {"success": False, "msg": f"Không tìm thấy vật phẩm mã `{item_id}`. Gõ `!shop` để xem danh sách."}
        if item.get("price", 0) <= 0:
            return {"success": False, "msg": f"Mục **{item['name']}** vốn đã mở khóa miễn phí sẵn rồi!"}
        if not self.pool:
            return {"success": False, "msg": "Không thể kết nối cơ sở dữ liệu."}

        uid = str(user_id)
        price = int(item["price"])
        item_type = item["type"]
        now_ts = datetime.now(pytz.timezone("Asia/Ho_Chi_Minh")).timestamp()

        try:
            async with self.pool.acquire() as db:
                async with db.transaction():
                    await db.execute('INSERT INTO users (user_id, primogems) VALUES ($1, 0) ON CONFLICT (user_id) DO NOTHING', uid)
                    row = await db.fetchrow('SELECT primogems FROM users WHERE user_id = $1 FOR UPDATE', uid)
                    primos = int(row["primogems"] or 0)

                    if item_type in ("theme", "pet"):
                        owned_qty = await db.fetchval(
                            'SELECT quantity FROM user_inventory WHERE user_id = $1 AND item_id = $2',
                            uid, item_key,
                        )
                        if owned_qty and owned_qty > 0:
                            return {"success": False, "msg": f"Cậu đã sở hữu **{item['name']}** rồi! Dùng `!equip {item_key}` để trang bị nhé."}

                    if primos < price:
                        return {
                            "success": False,
                            "msg": f"Cậu cần **{price:,} 💎** để mua **{item['name']}**, nhưng hiện chỉ có **{primos:,} 💎**.",
                        }

                    new_balance = await db.fetchval(
                        'UPDATE users SET primogems = primogems - $1 WHERE user_id = $2 RETURNING primogems',
                        price, uid,
                    )
                    await db.execute(
                        '''
                        INSERT INTO user_inventory (user_id, item_id, item_type, quantity, acquired_at)
                        VALUES ($1, $2, $3, 1, $4)
                        ON CONFLICT (user_id, item_id)
                        DO UPDATE SET quantity = user_inventory.quantity + 1, acquired_at = EXCLUDED.acquired_at
                        ''',
                        uid, item_key, item_type, now_ts,
                    )
                    if item_type == "theme":
                        await db.execute('UPDATE users SET rank_theme = $1 WHERE user_id = $2', item_key, uid)
                    elif item_type == "pet":
                        await db.execute('UPDATE users SET equipped_pet = $1 WHERE user_id = $2', item_key, uid)

            return {"success": True, "item": item, "balance": int(new_balance)}
        except Exception as e:
            logger.error(f"Lỗi buy_shop_item: {e}")
            return {"success": False, "msg": "Có lỗi xảy ra khi giao dịch trong Cửa Hàng."}

    async def equip_item(self, user_id: str, item_id: str) -> dict[str, Any]:
        """Trang bị theme !rank hoặc thú cưng đã sở hữu (hoặc tháo thú cưng với mã 'none')."""
        item_key = (item_id or "").strip().lower()
        if not self.pool:
            return {"success": False, "msg": "Không thể kết nối cơ sở dữ liệu."}
        uid = str(user_id)

        try:
            async with self.pool.acquire() as db:
                await db.execute('INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING', uid)

                if item_key in ("none", "unequip", "off"):
                    await db.execute("UPDATE users SET equipped_pet = '' WHERE user_id = $1", uid)
                    return {"success": True, "msg": "Đã cất thú cưng đồng hành vào túi đồ.", "type": "pet", "item_id": ""}

                if item_key == "ayaka":
                    await db.execute("UPDATE users SET rank_theme = 'ayaka' WHERE user_id = $1", uid)
                    return {"success": True, "msg": "Đã trang bị nền thẻ **Đêm Tuyết Inazuma**!", "type": "theme", "item_id": "ayaka"}

                item = SHOP_CATALOG.get(item_key)
                if not item or item["type"] not in ("theme", "pet"):
                    return {"success": False, "msg": f"Không tìm thấy theme hoặc thú cưng mã `{item_id}`."}

                qty = await db.fetchval(
                    'SELECT quantity FROM user_inventory WHERE user_id = $1 AND item_id = $2',
                    uid, item_key,
                )
                if not qty or qty <= 0:
                    return {"success": False, "msg": f"Cậu chưa sở hữu **{item['name']}**. Hãy mua bằng `!buy {item_key}` ({item['price']} 💎)."}

                if item["type"] == "theme":
                    await db.execute('UPDATE users SET rank_theme = $1 WHERE user_id = $2', item_key, uid)
                    return {"success": True, "msg": f"Đã trang bị nền thẻ !rank: **{item['name']}** 🎨", "type": "theme", "item_id": item_key}
                else:
                    await db.execute('UPDATE users SET equipped_pet = $1 WHERE user_id = $2', item_key, uid)
                    return {"success": True, "msg": f"Đã chọn đồng hành cùng **{item['name']}** {item.get('icon', '')}!", "type": "pet", "item_id": item_key}
        except Exception as e:
            logger.error(f"Lỗi equip_item: {e}")
            return {"success": False, "msg": "Không thể trang bị vật phẩm lúc này."}

    async def transfer_primogems(self, sender_id: str, receiver_id: str, amount: int, monthly_limit_per_pair: int = 500) -> dict[str, Any]:
        """Chuyển Nguyên Thạch giữa 2 người dùng, giới hạn tối đa 500/tháng cho mỗi người nhận khác nhau."""
        sender_id = str(sender_id)
        receiver_id = str(receiver_id)
        if sender_id == receiver_id:
            return {"success": False, "msg": "Cậu không thể tự tặng Nguyên Thạch cho chính mình được đâu~ 🌸"}
        if amount <= 0:
            return {"success": False, "msg": "Số Nguyên Thạch tặng phải lớn hơn **0**."}
        if amount > monthly_limit_per_pair:
            return {"success": False, "msg": f"Mỗi tháng cậu chỉ được tặng tối đa **{monthly_limit_per_pair} 💎** cho từng người khác nhau để tránh spam."}
        if not self.pool:
            return {"success": False, "msg": "Không thể kết nối cơ sở dữ liệu."}

        now_vn = datetime.now(pytz.timezone("Asia/Ho_Chi_Minh"))
        month_key = now_vn.strftime("%Y-%m")
        now_ts = now_vn.timestamp()

        try:
            async with self.pool.acquire() as db:
                async with db.transaction():
                    await db.execute('INSERT INTO users (user_id, primogems) VALUES ($1, 0) ON CONFLICT (user_id) DO NOTHING', sender_id)
                    await db.execute('INSERT INTO users (user_id, primogems) VALUES ($1, 0) ON CONFLICT (user_id) DO NOTHING', receiver_id)

                    u1, u2 = sorted([sender_id, receiver_id])
                    locked_rows = await db.fetch(
                        'SELECT user_id, primogems FROM users WHERE user_id IN ($1, $2) ORDER BY user_id FOR UPDATE',
                        u1, u2,
                    )
                    balances = {r["user_id"]: int(r["primogems"] or 0) for r in locked_rows}
                    sender_primos = balances.get(sender_id, 0)

                    already_sent = await db.fetchval(
                        'SELECT COALESCE(SUM(amount), 0) FROM give_transfers WHERE sender_id = $1 AND receiver_id = $2 AND month_key = $3',
                        sender_id, receiver_id, month_key,
                    )
                    already_sent = int(already_sent or 0)
                    remaining = max(0, monthly_limit_per_pair - already_sent)

                    if already_sent + amount > monthly_limit_per_pair:
                        return {
                            "success": False,
                            "msg": (
                                f"Tháng này (`{month_key}`) cậu đã tặng người này **{already_sent}/{monthly_limit_per_pair} 💎** rồi.\n"
                                f"Hạn mức còn lại cho người này trong tháng: **{remaining} 💎**."
                            ),
                        }

                    if sender_primos < amount:
                        return {
                            "success": False,
                            "msg": f"Túi của cậu chỉ còn **{sender_primos:,} 💎**, chưa đủ để tặng **{amount:,} 💎**.",
                        }

                    new_sender_bal = await db.fetchval(
                        'UPDATE users SET primogems = primogems - $1 WHERE user_id = $2 RETURNING primogems',
                        amount, sender_id,
                    )
                    new_receiver_bal = await db.fetchval(
                        'UPDATE users SET primogems = primogems + $1 WHERE user_id = $2 RETURNING primogems',
                        amount, receiver_id,
                    )
                    await db.execute(
                        'INSERT INTO give_transfers (sender_id, receiver_id, month_key, amount, created_at) VALUES ($1, $2, $3, $4, $5)',
                        sender_id, receiver_id, month_key, amount, now_ts,
                    )

            sent_now = already_sent + amount
            return {
                "success": True,
                "sender_balance": int(new_sender_bal),
                "receiver_balance": int(new_receiver_bal),
                "sent_this_month": sent_now,
                "remaining": max(0, monthly_limit_per_pair - sent_now),
                "month_key": month_key,
            }
        except Exception as e:
            logger.error(f"Lỗi transfer_primogems: {e}")
            return {"success": False, "msg": "Có lỗi xảy ra khi chuyển Nguyên Thạch."}

    # --- Các hàm Lịch Sử Nghe Nhạc & Bài Hát Yêu Thích (Giai đoạn 17) ---
    @staticmethod
    def _extract_song_row(song: dict[str, Any]) -> Optional[dict[str, Any]]:
        webpage_url = str(song.get("webpage_url") or song.get("url") or "").strip()
        title = str(song.get("clean_title") or song.get("title") or "").strip()
        if not webpage_url or not title:
            return None
        return {
            "video_id": str(song.get("video_id") or "").strip()[:32],
            "title": title[:240],
            "artist": str(song.get("artist") or "").strip()[:160],
            "webpage_url": webpage_url[:500],
            "thumbnail": str(song.get("thumbnail") or song.get("art_url") or "").strip()[:500],
            "duration": max(0, int(round(float(song.get("duration") or 0)))),
        }

    async def record_music_play(self, guild_id: str, user_id: str, song: dict[str, Any]) -> None:
        """Ghi nhận 1 lượt phát bài hát vào bảng music_history (tăng play_count nếu trùng URL)."""
        row = self._extract_song_row(song)
        if not row:
            return
        gid = str(guild_id or "").strip()
        uid = str(user_id or "").strip()
        now_ts = datetime.now(pytz.timezone("Asia/Ho_Chi_Minh")).timestamp()

        if not self.pool:
            items = self._ram_music_history.setdefault(gid, [])
            for existing in items:
                if existing["webpage_url"] == row["webpage_url"]:
                    existing["play_count"] = int(existing.get("play_count", 1)) + 1
                    existing["last_played_at"] = now_ts
                    existing["user_id"] = uid or existing.get("user_id", "")
                    existing.update({k: v for k, v in row.items() if v})
                    return
            items.append({
                "guild_id": gid,
                "user_id": uid,
                **row,
                "play_count": 1,
                "last_played_at": now_ts,
            })
            if len(items) > 100:
                items.sort(key=lambda x: x["last_played_at"], reverse=True)
                del items[100:]
            return

        try:
            async with self.pool.acquire() as db:
                await db.execute(
                    '''
                    INSERT INTO music_history (
                        guild_id, user_id, video_id, title, artist, webpage_url, thumbnail, duration, play_count, last_played_at
                    )
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, 1, $9)
                    ON CONFLICT (guild_id, webpage_url) DO UPDATE SET
                        user_id = CASE WHEN EXCLUDED.user_id <> '' THEN EXCLUDED.user_id ELSE music_history.user_id END,
                        video_id = CASE WHEN EXCLUDED.video_id <> '' THEN EXCLUDED.video_id ELSE music_history.video_id END,
                        title = EXCLUDED.title,
                        artist = CASE WHEN EXCLUDED.artist <> '' THEN EXCLUDED.artist ELSE music_history.artist END,
                        thumbnail = CASE WHEN EXCLUDED.thumbnail <> '' THEN EXCLUDED.thumbnail ELSE music_history.thumbnail END,
                        duration = CASE WHEN EXCLUDED.duration > 0 THEN EXCLUDED.duration ELSE music_history.duration END,
                        play_count = music_history.play_count + 1,
                        last_played_at = EXCLUDED.last_played_at
                    ''',
                    gid, uid, row["video_id"], row["title"], row["artist"],
                    row["webpage_url"], row["thumbnail"], row["duration"], float(now_ts),
                )
        except Exception as e:
            logger.error(f"Lỗi record_music_play: {e}")

    async def get_music_history(self, guild_id: str, limit: int = 20, sort_by: str = "recent") -> list[dict[str, Any]]:
        """Lấy danh sách bài hát đã từng nghe (recent = gần nhất, top = nghe nhiều nhất)."""
        gid = str(guild_id or "").strip()
        lim = max(1, min(50, int(limit)))
        if not self.pool:
            items = list(self._ram_music_history.get(gid, []))
            if sort_by == "top":
                items.sort(key=lambda x: (int(x.get("play_count", 0)), float(x.get("last_played_at", 0))), reverse=True)
            else:
                items.sort(key=lambda x: float(x.get("last_played_at", 0)), reverse=True)
            return items[:lim]

        order_sql = "play_count DESC, last_played_at DESC" if sort_by == "top" else "last_played_at DESC"
        try:
            async with self.pool.acquire() as db:
                rows = await db.fetch(
                    f'''
                    SELECT video_id, title, artist, webpage_url, thumbnail, duration, play_count, last_played_at
                    FROM music_history
                    WHERE guild_id = $1
                    ORDER BY {order_sql}
                    LIMIT $2
                    ''',
                    gid, lim,
                )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"Lỗi get_music_history: {e}")
            return []

    async def add_music_favorite(self, user_id: str, song: dict[str, Any]) -> bool:
        """Lưu bài hát vào danh sách yêu thích của user. Trả True nếu thêm mới, False nếu đã tồn tại."""
        row = self._extract_song_row(song)
        if not row:
            return False
        uid = str(user_id or "").strip()
        now_ts = datetime.now(pytz.timezone("Asia/Ho_Chi_Minh")).timestamp()

        if not self.pool:
            favs = self._ram_music_favorites.setdefault(uid, [])
            if any(f["webpage_url"] == row["webpage_url"] for f in favs):
                return False
            favs.append({"user_id": uid, **row, "added_at": now_ts})
            return True

        try:
            async with self.pool.acquire() as db:
                res = await db.execute(
                    '''
                    INSERT INTO music_favorites (
                        user_id, video_id, title, artist, webpage_url, thumbnail, duration, added_at
                    )
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                    ON CONFLICT (user_id, webpage_url) DO NOTHING
                    ''',
                    uid, row["video_id"], row["title"], row["artist"],
                    row["webpage_url"], row["thumbnail"], row["duration"], float(now_ts),
                )
                return res != "INSERT 0 0"
        except Exception as e:
            logger.error(f"Lỗi add_music_favorite: {e}")
            return False

    async def remove_music_favorite(self, user_id: str, webpage_url: str) -> bool:
        """Xóa 1 bài hát khỏi danh sách yêu thích theo URL."""
        uid = str(user_id or "").strip()
        url = str(webpage_url or "").strip()
        if not url:
            return False
        if not self.pool:
            favs = self._ram_music_favorites.get(uid, [])
            before = len(favs)
            self._ram_music_favorites[uid] = [f for f in favs if f["webpage_url"] != url]
            return len(self._ram_music_favorites[uid]) < before

        try:
            async with self.pool.acquire() as db:
                res = await db.execute(
                    'DELETE FROM music_favorites WHERE user_id = $1 AND webpage_url = $2',
                    uid, url,
                )
                return res != "DELETE 0"
        except Exception as e:
            logger.error(f"Lỗi remove_music_favorite: {e}")
            return False

    async def get_music_favorites(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        """Lấy danh sách bài hát yêu thích của user (mới lưu lên đầu)."""
        uid = str(user_id or "").strip()
        lim = max(1, min(100, int(limit)))
        if not self.pool:
            favs = list(self._ram_music_favorites.get(uid, []))
            favs.sort(key=lambda x: float(x.get("added_at", 0)), reverse=True)
            return favs[:lim]

        try:
            async with self.pool.acquire() as db:
                rows = await db.fetch(
                    '''
                    SELECT video_id, title, artist, webpage_url, thumbnail, duration, added_at
                    FROM music_favorites
                    WHERE user_id = $1
                    ORDER BY added_at DESC
                    LIMIT $2
                    ''',
                    uid, lim,
                )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"Lỗi get_music_favorites: {e}")
            return []

    async def is_music_favorite(self, user_id: str, webpage_url: str) -> bool:
        uid = str(user_id or "").strip()
        url = str(webpage_url or "").strip()
        if not url:
            return False
        if not self.pool:
            return any(f["webpage_url"] == url for f in self._ram_music_favorites.get(uid, []))
        try:
            async with self.pool.acquire() as db:
                val = await db.fetchval(
                    'SELECT 1 FROM music_favorites WHERE user_id = $1 AND webpage_url = $2',
                    uid, url,
                )
                return val is not None
        except Exception as e:
            logger.error(f"Lỗi is_music_favorite: {e}")
            return False

    # --- Các hàm Trí Nhớ Dài Hạn Về Người Dùng (Giai đoạn 17) ---
    async def add_user_memory(self, user_id: str, fact: str, max_items: int = 25) -> dict[str, Any]:
        """Lưu 1 mẩu trí nhớ dài hạn về user (chống trùng, giới hạn max_items)."""
        uid = str(user_id or "").strip()
        clean = " ".join(str(fact or "").strip().split())[:240]
        if not uid or not clean:
            return {"success": False, "msg": "Nội dung cần ghi nhớ không hợp lệ."}
        now_ts = datetime.now(pytz.timezone("Asia/Ho_Chi_Minh")).timestamp()
        norm_cmp = clean.lower()

        if not self.pool:
            items = self._ram_user_memories.setdefault(uid, [])
            for existing in items:
                if existing["fact"].lower() == norm_cmp:
                    existing["updated_at"] = now_ts
                    return {"success": True, "id": existing["id"], "fact": existing["fact"], "duplicate": True}
            self._ram_memory_seq += 1
            entry = {
                "id": self._ram_memory_seq,
                "user_id": uid,
                "fact": clean,
                "created_at": now_ts,
                "updated_at": now_ts,
            }
            items.append(entry)
            if len(items) > max_items:
                items.sort(key=lambda x: x["updated_at"])
                del items[: len(items) - max_items]
            return {"success": True, "id": entry["id"], "fact": clean, "duplicate": False}

        try:
            async with self.pool.acquire() as db:
                existing = await db.fetchrow(
                    'SELECT id, fact FROM user_memories WHERE user_id = $1 AND LOWER(fact) = LOWER($2) LIMIT 1',
                    uid, clean,
                )
                if existing:
                    await db.execute('UPDATE user_memories SET updated_at = $1 WHERE id = $2', float(now_ts), existing["id"])
                    return {"success": True, "id": int(existing["id"]), "fact": str(existing["fact"]), "duplicate": True}

                mem_id = await db.fetchval(
                    '''
                    INSERT INTO user_memories (user_id, fact, created_at, updated_at)
                    VALUES ($1, $2, $3, $3)
                    RETURNING id
                    ''',
                    uid, clean, float(now_ts),
                )
                # Giữ tối đa max_items bản ghi mới nhất
                await db.execute(
                    '''
                    DELETE FROM user_memories
                    WHERE user_id = $1 AND id NOT IN (
                        SELECT id FROM user_memories WHERE user_id = $1 ORDER BY updated_at DESC, id DESC LIMIT $2
                    )
                    ''',
                    uid, int(max_items),
                )
                return {"success": True, "id": int(mem_id), "fact": clean, "duplicate": False}
        except Exception as e:
            logger.error(f"Lỗi add_user_memory: {e}")
            return {"success": False, "msg": "Không thể lưu trí nhớ lúc này."}

    async def get_user_memories(self, user_id: str, limit: int = 20) -> list[dict[str, Any]]:
        """Lấy các mẩu trí nhớ dài hạn mới nhất của user."""
        uid = str(user_id or "").strip()
        lim = max(1, min(50, int(limit)))
        if not self.pool:
            items = list(self._ram_user_memories.get(uid, []))
            items.sort(key=lambda x: (float(x.get("updated_at", 0)), int(x.get("id", 0))), reverse=True)
            return items[:lim]

        try:
            async with self.pool.acquire() as db:
                rows = await db.fetch(
                    '''
                    SELECT id, fact, created_at, updated_at
                    FROM user_memories
                    WHERE user_id = $1
                    ORDER BY updated_at DESC, id DESC
                    LIMIT $2
                    ''',
                    uid, lim,
                )
                return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"Lỗi get_user_memories: {e}")
            return []

    async def delete_user_memory(self, user_id: str, query_or_id: str) -> dict[str, Any]:
        """Xóa trí nhớ dài hạn theo ID hoặc từ khóa (hỗ trợ cả có/không dấu tiếng Việt)."""
        from core.guardrails import strip_accents

        uid = str(user_id or "").strip()
        raw = str(query_or_id or "").strip()
        if not uid or not raw:
            return {"deleted": 0, "removed_facts": []}

        target_id = int(raw) if raw.isdigit() else None
        norm_kw = strip_accents(raw)

        if not self.pool:
            items = self._ram_user_memories.get(uid, [])
            kept: list[dict[str, Any]] = []
            removed: list[str] = []
            for item in items:
                if target_id is not None:
                    matched = int(item["id"]) == target_id
                else:
                    matched = bool(norm_kw) and norm_kw in strip_accents(item["fact"])
                if matched:
                    removed.append(str(item["fact"]))
                else:
                    kept.append(item)
            self._ram_user_memories[uid] = kept
            return {"deleted": len(removed), "removed_facts": removed}

        try:
            async with self.pool.acquire() as db:
                if target_id is not None:
                    rows = await db.fetch(
                        'DELETE FROM user_memories WHERE user_id = $1 AND id = $2 RETURNING fact',
                        uid, target_id,
                    )
                    removed = [str(r["fact"]) for r in rows]
                    return {"deleted": len(removed), "removed_facts": removed}

                rows = await db.fetch('SELECT id, fact FROM user_memories WHERE user_id = $1', uid)
                to_del = [r for r in rows if norm_kw and norm_kw in strip_accents(str(r["fact"]))]
                if not to_del:
                    return {"deleted": 0, "removed_facts": []}
                ids = [int(r["id"]) for r in to_del]
                await db.execute('DELETE FROM user_memories WHERE user_id = $1 AND id = ANY($2::int[])', uid, ids)
                return {"deleted": len(to_del), "removed_facts": [str(r["fact"]) for r in to_del]}
        except Exception as e:
            logger.error(f"Lỗi delete_user_memory: {e}")
            return {"deleted": 0, "removed_facts": []}

    # --- Các hàm Độ Thiện Cảm & Tặng Quà Ayaka (Giai đoạn 17) ---
    async def add_affection(self, user_id: str, delta: int) -> dict[str, Any]:
        """Cộng điểm Thiện Cảm với Kamisato Ayaka."""
        uid = str(user_id or "").strip()
        inc = int(delta or 0)
        if not self.pool:
            old_pts = int(self._ram_affection.get(uid, 0))
            new_pts = max(0, old_pts + inc)
            self._ram_affection[uid] = new_pts
            old_tier = get_affection_tier(old_pts)
            new_tier = get_affection_tier(new_pts)
            return {"affection": new_pts, "tier": new_tier, "leveled_up": new_tier["level"] > old_tier["level"]}

        try:
            async with self.pool.acquire() as db:
                await db.execute('INSERT INTO users (user_id, affection) VALUES ($1, 0) ON CONFLICT (user_id) DO NOTHING', uid)
                old_pts = int(await db.fetchval('SELECT COALESCE(affection, 0) FROM users WHERE user_id = $1', uid) or 0)
                new_pts = int(await db.fetchval(
                    'UPDATE users SET affection = GREATEST(0, COALESCE(affection, 0) + $1) WHERE user_id = $2 RETURNING affection',
                    inc, uid,
                ) or 0)
            old_tier = get_affection_tier(old_pts)
            new_tier = get_affection_tier(new_pts)
            return {"affection": new_pts, "tier": new_tier, "leveled_up": new_tier["level"] > old_tier["level"]}
        except Exception as e:
            logger.error(f"Lỗi add_affection: {e}")
            tier = get_affection_tier(0)
            return {"affection": 0, "tier": tier, "leveled_up": False}

    async def give_ayaka_gift(self, user_id: str, gift_id: str) -> dict[str, Any]:
        """Tặng quà bằng Nguyên Thạch để tăng Độ Thiện Cảm với Ayaka."""
        key = str(gift_id or "").strip().lower()
        gift = AYAKA_GIFTS.get(key)
        if not gift:
            return {"success": False, "msg": f"Không tìm thấy món quà mã `{gift_id}`. Gõ `!affection` để xem danh sách quà nhé!"}
        if not self.pool:
            return {"success": False, "msg": "Không thể kết nối cơ sở dữ liệu."}

        uid = str(user_id or "").strip()
        price = int(gift["price"])
        gain = int(gift["affection"])
        try:
            async with self.pool.acquire() as db:
                async with db.transaction():
                    await db.execute(
                        'INSERT INTO users (user_id, primogems, affection) VALUES ($1, 0, 0) ON CONFLICT (user_id) DO NOTHING',
                        uid,
                    )
                    row = await db.fetchrow(
                        'SELECT primogems, COALESCE(affection, 0) AS affection FROM users WHERE user_id = $1 FOR UPDATE',
                        uid,
                    )
                    primos = int(row["primogems"] or 0)
                    old_aff = int(row["affection"] or 0)
                    if primos < price:
                        return {
                            "success": False,
                            "msg": f"Cậu cần **{price:,} 💎** để tặng **{gift['name']}**, nhưng hiện chỉ có **{primos:,} 💎**.",
                        }
                    updated = await db.fetchrow(
                        '''
                        UPDATE users
                        SET primogems = primogems - $1, affection = COALESCE(affection, 0) + $2
                        WHERE user_id = $3
                        RETURNING primogems, affection
                        ''',
                        price, gain, uid,
                    )
                    new_bal = int(updated["primogems"] or 0)
                    new_aff = int(updated["affection"] or 0)

            old_tier = get_affection_tier(old_aff)
            new_tier = get_affection_tier(new_aff)
            leveled_up = new_tier["level"] > old_tier["level"]
            return {
                "success": True,
                "gift": gift,
                "affection": new_aff,
                "balance": new_bal,
                "tier": new_tier,
                "leveled_up": leveled_up,
                "msg": f"Cảm ơn cậu đã tặng **{gift['icon']} {gift['name']}** (+{gain} ❤️ Thiện Cảm)!",
            }
        except Exception as e:
            logger.error(f"Lỗi give_ayaka_gift: {e}")
            return {"success": False, "msg": "Có lỗi xảy ra khi tặng quà lúc này."}

    # --- Các hàm Cấu Hình Role Tự Động Theo Server (Giai đoạn 18) ---
    async def set_guild_role(
        self,
        guild_id: str,
        role_key: str,
        role_id: str,
        role_type: str = "game",
    ) -> bool:
        gid = str(guild_id or "").strip()
        rkey = str(role_key or "").strip().lower()
        rid = str(role_id or "").strip()
        rtype = str(role_type or "game").strip().lower()
        if not (gid and rkey and rid):
            return False
        self._ram_guild_roles.setdefault(gid, {})[rkey] = {"role_id": rid, "role_type": rtype}
        if not self.pool:
            return True
        try:
            async with self.pool.acquire() as db:
                await db.execute(
                    '''
                    INSERT INTO guild_roles (guild_id, role_key, role_id, role_type)
                    VALUES ($1, $2, $3, $4)
                    ON CONFLICT (guild_id, role_key)
                    DO UPDATE SET role_id = EXCLUDED.role_id, role_type = EXCLUDED.role_type
                    ''',
                    gid, rkey, rid, rtype,
                )
            return True
        except Exception as e:
            logger.error(f"Lỗi set_guild_role: {e}")
            return False

    async def get_guild_roles(
        self,
        guild_id: str,
        role_type: Optional[str] = None,
    ) -> dict[str, dict[str, str]]:
        gid = str(guild_id or "").strip()
        rtype_filter = str(role_type).strip().lower() if role_type else None
        if not self.pool:
            bucket = self._ram_guild_roles.get(gid, {})
            return {
                k: dict(v)
                for k, v in bucket.items()
                if rtype_filter is None or v.get("role_type") == rtype_filter
            }
        try:
            async with self.pool.acquire() as db:
                if rtype_filter:
                    rows = await db.fetch(
                        'SELECT role_key, role_id, role_type FROM guild_roles WHERE guild_id = $1 AND role_type = $2',
                        gid, rtype_filter,
                    )
                else:
                    rows = await db.fetch(
                        'SELECT role_key, role_id, role_type FROM guild_roles WHERE guild_id = $1',
                        gid,
                    )
                return {
                    str(r["role_key"]): {"role_id": str(r["role_id"]), "role_type": str(r["role_type"])}
                    for r in rows
                }
        except Exception as e:
            logger.error(f"Lỗi get_guild_roles: {e}")
            return {}

    async def delete_guild_role(self, guild_id: str, role_key: str) -> bool:
        gid = str(guild_id or "").strip()
        rkey = str(role_key or "").strip().lower()
        removed_ram = self._ram_guild_roles.get(gid, {}).pop(rkey, None) is not None
        if not self.pool:
            return removed_ram
        try:
            async with self.pool.acquire() as db:
                res = await db.execute(
                    'DELETE FROM guild_roles WHERE guild_id = $1 AND role_key = $2',
                    gid, rkey,
                )
                return res != "DELETE 0"
        except Exception as e:
            logger.error(f"Lỗi delete_guild_role: {e}")
            return False

    async def clear_guild_roles(self, guild_id: str, role_type: Optional[str] = None) -> int:
        gid = str(guild_id or "").strip()
        rtype_filter = str(role_type).strip().lower() if role_type else None
        if not self.pool:
            bucket = self._ram_guild_roles.get(gid, {})
            if rtype_filter is None:
                count = len(bucket)
                self._ram_guild_roles.pop(gid, None)
                return count
            keys = [k for k, v in bucket.items() if v.get("role_type") == rtype_filter]
            for k in keys:
                bucket.pop(k, None)
            return len(keys)
        try:
            async with self.pool.acquire() as db:
                if rtype_filter:
                    res = await db.execute(
                        'DELETE FROM guild_roles WHERE guild_id = $1 AND role_type = $2',
                        gid, rtype_filter,
                    )
                else:
                    res = await db.execute(
                        'DELETE FROM guild_roles WHERE guild_id = $1',
                        gid,
                    )
                parts = str(res or "").split()
                return int(parts[-1]) if parts and parts[-1].isdigit() else 0
        except Exception as e:
            logger.error(f"Lỗi clear_guild_roles: {e}")
            return 0

    async def update_web_profile(self, user_id: str, custom_display_name: Optional[str] = None, selected_character: Optional[str] = None) -> dict[str, Any]:
        """Cập nhật tên hiển thị tùy chỉnh và nhân vật chủ đề giao diện Web."""
        if not self.pool:
            return {"success": False, "msg": "Không thể kết nối cơ sở dữ liệu."}
        uid = str(user_id)

        updates = []
        params = []
        idx = 1

        if custom_display_name is not None:
            clean_name = " ".join(custom_display_name.strip().split())[:32]
            updates.append(f"custom_display_name = ${idx}")
            params.append(clean_name)
            idx += 1

        if selected_character is not None:
            char_key = selected_character.strip().lower()
            if char_key not in WEB_CHARACTER_THEMES:
                return {"success": False, "msg": f"Nhân vật chủ đề `{selected_character}` không hợp lệ."}
            updates.append(f"selected_character = ${idx}")
            params.append(char_key)
            idx += 1

        if not updates:
            return {"success": False, "msg": "Không có thay đổi nào để lưu."}

        params.append(uid)
        try:
            async with self.pool.acquire() as db:
                await db.execute('INSERT INTO users (user_id) VALUES ($1) ON CONFLICT (user_id) DO NOTHING', uid)
                await db.execute(f"UPDATE users SET {', '.join(updates)} WHERE user_id = ${idx}", *params)
            return {"success": True, "msg": "Đã lưu tùy chỉnh hồ sơ thành công! 🌸"}
        except Exception as e:
            logger.error(f"Lỗi update_web_profile: {e}")
            return {"success": False, "msg": "Không thể lưu hồ sơ lúc này."}

# Tạo một instance duy nhất (Singleton pattern) để dùng chung
db_manager = AyakaDatabase()
