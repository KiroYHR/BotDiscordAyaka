import datetime
import hmac
import logging
import os
import secrets
import time
from urllib.parse import urlencode

from typing import Optional

import aiohttp
from aiohttp import web
import discord
import psutil

from core import config
from core.airi_actions import control_discord_music, is_unified_owner, resolve_airi_owner_and_guild
from core.airi_bridge import register_airi_routes
from core.guardrails import build_refusal_reply, check_safety_and_scope
from core.llm_client import get_active_ai_mode_label
from data.database import db_manager, normalize_character_id, normalize_schedule_time
from data.shop_items import (
    AFFECTION_TIERS,
    AYAKA_GIFTS,
    MAX_LEVEL,
    RANK_THEMES,
    SHOP_BUFFS,
    SHOP_PETS,
    WEB_CHARACTER_THEMES,
    get_affection_tier,
    get_level_achievement,
)

logger = logging.getLogger("AyakaWeb")
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DASHBOARD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard")
MAX_SCHEDULES_PER_GUILD = 20
MAX_SCHEDULE_PROMPT_LEN = 500
MAX_WEATHER_LOC_LEN = 80


def _is_https_request(request: web.Request) -> bool:
    proto = request.headers.get("X-Forwarded-Proto", "").split(",")[0].strip().lower()
    return bool(request.secure or proto == "https")


def _apply_security_headers(request: web.Request, response: web.StreamResponse) -> None:
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if _is_https_request(request):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")


@web.middleware
async def _security_headers_middleware(request: web.Request, handler):
    try:
        resp = await handler(request)
        _apply_security_headers(request, resp)
        return resp
    except web.HTTPException as exc:
        _apply_security_headers(request, exc)
        raise


class WebDashboard:
    def __init__(self, bot):
        self.bot = bot
        self.started_at = time.time()
        self._schedule_test_cooldowns: dict[str, float] = {}
        self.app = web.Application(
            middlewares=[_security_headers_middleware],
            client_max_size=12 * 1024 * 1024,
        )
        self.setup_routes()

    def setup_routes(self):
        # API Routes
        self.app.router.add_get("/api/status", self.api_status)
        self.app.router.add_post("/api/daily", self.api_daily)
        self.app.router.add_post("/api/monthly", self.api_monthly)
        self.app.router.add_get("/api/schedules", self.api_get_schedules)
        self.app.router.add_post("/api/schedules", self.api_post_schedules)
        self.app.router.add_delete("/api/schedules", self.api_delete_schedules)
        self.app.router.add_get("/api/schedules/system", self.api_schedules_system)
        self.app.router.add_post("/api/schedules/test", self.api_schedules_test)
        self.app.router.add_get("/api/leaderboard", self.api_leaderboard)
        self.app.router.add_get("/api/gacha/collection", self.api_gacha_collection)
        self.app.router.add_post("/api/gacha/roll", self.api_gacha_roll)
        self.app.router.add_get("/api/music", self.api_music)
        self.app.router.add_post("/api/music/control", self.api_music_control)
        self.app.router.add_post("/api/affection/gift", self.api_affection_gift)
        self.app.router.add_post("/api/memories", self.api_add_memory)
        self.app.router.add_delete("/api/memories", self.api_delete_memory)
        self.app.router.add_get("/api/channels", self.api_channels)

        # Project AIRI OpenAI-Compatible Bridge (Phase 15)
        register_airi_routes(self.app, self.bot)

        # OAuth2 Routes
        self.app.router.add_get("/login", self.login)
        self.app.router.add_get("/callback", self.callback)
        self.app.router.add_get("/logout", self.logout)
        self.app.router.add_get("/api/me", self.api_me)
        self.app.router.add_post("/api/profile/update", self.api_profile_update)
        self.app.router.add_post("/api/shop/buy", self.api_shop_buy)
        self.app.router.add_post("/api/shop/equip", self.api_shop_equip)

        # Static file routes
        self.app.router.add_get("/", self.serve_index)
        self.app.router.add_get("/leaderboard", self.serve_leaderboard)
        self.app.router.add_get("/style.css", self.serve_css)
        self.app.router.add_get("/app.js", self.serve_js)
        self.app.router.add_get("/gacha.js", self.serve_gacha_js)
        self.app.router.add_get("/data/characters.json", self.serve_characters_json)
        self.app.router.add_get("/favicon.ico", self.serve_favicon)

        assets_path = os.path.join(DASHBOARD_DIR, "assets")
        self.app.router.add_static("/assets/", path=assets_path, name="assets")

    async def _get_session(self, request):
        """Lấy session hợp lệ từ cookie session_token."""
        session_id = request.cookies.get("session_token")
        if not session_id:
            return None
        return await db_manager.get_session(session_id)

    async def login(self, request):
        """Chuyển hướng đến Discord OAuth2 (có state chống Login CSRF)."""
        if not config.DISCORD_CLIENT_ID:
            return web.Response(text="Thiếu DISCORD_CLIENT_ID", status=500)

        state = secrets.token_urlsafe(24)
        params = {
            "client_id": config.DISCORD_CLIENT_ID,
            "redirect_uri": config.DISCORD_REDIRECT_URI,
            "response_type": "code",
            "scope": "identify",
            "state": state,
        }
        url = f"https://discord.com/api/oauth2/authorize?{urlencode(params)}"
        response = web.HTTPFound(url)
        response.set_cookie(
            "oauth_state",
            state,
            max_age=300,
            httponly=True,
            samesite="Lax",
            secure=_is_https_request(request),
            path="/",
        )
        return response

    async def callback(self, request):
        """Xử lý Discord callback, xác thực OAuth2 state và tạo session an toàn."""
        code = request.query.get("code")
        if not code:
            return web.Response(text="Lỗi: Không tìm thấy authorization code.", status=400)

        req_state = str(request.query.get("state") or "")
        cookie_state = str(request.cookies.get("oauth_state") or "")
        if not req_state or not cookie_state or not hmac.compare_digest(req_state, cookie_state):
            return web.Response(
                text="Phiên đăng nhập không hợp lệ hoặc đã hết hạn. Vui lòng thử đăng nhập lại!",
                status=400,
            )

        data = {
            "client_id": config.DISCORD_CLIENT_ID,
            "client_secret": config.DISCORD_CLIENT_SECRET,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": config.DISCORD_REDIRECT_URI,
        }
        headers = {"Content-Type": "application/x-www-form-urlencoded"}

        async with aiohttp.ClientSession() as session:
            async with session.post("https://discord.com/api/oauth2/token", data=data, headers=headers) as resp:
                token_data = await resp.json()

                if "access_token" not in token_data:
                    logger.warning(f"OAuth2 token exchange failed: {token_data.get('error', 'unknown')}")
                    return web.Response(text="Xác thực Discord thất bại. Vui lòng thử đăng nhập lại!", status=400)

                access_token = token_data["access_token"]

                auth_headers = {"Authorization": f"Bearer {access_token}"}
                async with session.get("https://discord.com/api/users/@me", headers=auth_headers) as user_resp:
                    user_data = await user_resp.json()

                    if "id" not in user_data:
                        return web.Response(text="Không thể lấy thông tin user từ Discord.", status=400)

                    session_id = secrets.token_urlsafe(32)
                    await db_manager.save_session(session_id, user_data["id"], user_data)

                    response = web.HTTPFound("/")
                    response.del_cookie("oauth_state", path="/")
                    response.set_cookie(
                        "session_token",
                        session_id,
                        max_age=86400 * 30,
                        httponly=True,
                        samesite="Lax",
                        secure=_is_https_request(request),
                        path="/",
                    )
                    return response

    async def logout(self, request):
        """Đăng xuất khỏi Web Dashboard và xóa session."""
        session_id = request.cookies.get("session_token")
        if session_id:
            await db_manager.delete_session(session_id)
        response = web.HTTPFound("/")
        response.del_cookie("session_token", path="/")
        return response

    @staticmethod
    def _build_public_catalogs() -> dict:
        return {
            "rank_themes": [
                {
                    "id": v["id"],
                    "name": v["name"],
                    "price": v["price"],
                    "desc": v["desc"],
                    "preview_gradient": v["preview_gradient"],
                }
                for v in RANK_THEMES.values()
            ],
            "pets": [
                {
                    "id": v["id"],
                    "name": v["name"],
                    "price": v["price"],
                    "icon": v["icon"],
                    "desc": v["desc"],
                    "daily_bonus": v["daily_bonus"],
                    "trivia_bonus": v["trivia_bonus"],
                }
                for v in SHOP_PETS.values()
            ],
            "buffs": [
                {
                    "id": v["id"],
                    "name": v["name"],
                    "price": v["price"],
                    "icon": v["icon"],
                    "desc": v["desc"],
                }
                for v in SHOP_BUFFS.values()
            ],
            "web_themes": list(WEB_CHARACTER_THEMES.values()),
            "gifts": list(AYAKA_GIFTS.values()),
            "affection_tiers": list(AFFECTION_TIERS),
        }

    def _is_owner_session(self, session_data: Optional[dict]) -> bool:
        """Kiểm tra duy nhất bằng Discord Snowflake User ID (không bao giờ so khớp username/tên hiển thị)."""
        if not session_data:
            return False
        uid = str(session_data.get("user_id") or "").strip()
        if not uid:
            return False
        return is_unified_owner(uid, self.bot)

    async def api_me(self, request):
        """Trả về thông tin user đã đăng nhập kèm DB profile, túi đồ và danh mục cửa hàng."""
        catalogs = self._build_public_catalogs()
        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response({"authenticated": False, "is_owner": False, "catalogs": catalogs})

        discord_data = session_data["discord_data"]
        user_id = session_data["user_id"]
        is_owner = self._is_owner_session(session_data)

        db_profile = await db_manager.get_user_profile(user_id)
        if not db_profile:
            db_profile = {
                "exp": 0,
                "level": 1,
                "streak": 0,
                "primogems": 0,
                "selected_character": "ayaka",
                "rank_theme": "ayaka",
                "equipped_pet": "",
                "custom_display_name": "",
            }

        gacha_summary = await db_manager.get_gacha_summary(user_id)
        inv_rows = await db_manager.get_user_inventory(user_id)
        inventory = {r["item_id"]: int(r["quantity"] or 0) for r in inv_rows}
        affection_pts = int(db_profile.get("affection") or 0)
        memories = await db_manager.get_user_memories(user_id, limit=20)

        avatar_hash = discord_data.get("avatar")
        avatar_url = (
            f"https://cdn.discordapp.com/avatars/{user_id}/{avatar_hash}.png"
            if avatar_hash
            else "https://cdn.discordapp.com/embed/avatars/0.png"
        )

        lvl = min(MAX_LEVEL, max(1, int(db_profile.get("level") or 1)))
        return web.json_response({
            "authenticated": True,
            "is_owner": is_owner,
            "id": user_id,
            "username": discord_data.get("username"),
            "global_name": discord_data.get("global_name"),
            "custom_display_name": db_profile.get("custom_display_name") or "",
            "custom_title": db_profile.get("custom_title") or "",
            "achievement": get_level_achievement(lvl),
            "avatar": avatar_url,
            "exp": db_profile.get("exp", 0),
            "level": lvl,
            "max_level": MAX_LEVEL,
            "streak": db_profile.get("streak", 0),
            "primogems": db_profile.get("primogems", 0),
            "affection": affection_pts,
            "affection_tier": get_affection_tier(affection_pts),
            "memories": memories,
            "character": db_profile.get("selected_character") or "ayaka",
            "rank_theme": db_profile.get("rank_theme") or "ayaka",
            "equipped_pet": db_profile.get("equipped_pet") or "",
            "inventory": inventory,
            "pity_4star": gacha_summary["pity_4star"],
            "pity_5star": gacha_summary["pity_5star"],
            "total_pulls": gacha_summary["total_pulls"],
            "owned_count": gacha_summary["owned_count"],
            "catalogs": catalogs,
        })

    async def api_profile_update(self, request):
        """Cập nhật tên hiển thị tùy chỉnh và nhân vật chủ đề giao diện Web."""
        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response({"success": False, "msg": "Vui lòng đăng nhập Discord trước!"}, status=401)
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"success": False, "msg": "Dữ liệu không hợp lệ."}, status=400)

        res = await db_manager.update_web_profile(
            session_data["user_id"],
            custom_display_name=data.get("custom_display_name"),
            selected_character=data.get("selected_character"),
        )
        return web.json_response(res)

    async def api_shop_buy(self, request):
        """Mua vật phẩm cửa hàng (theme !rank, thú cưng, buff) từ Web Dashboard."""
        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response({"success": False, "msg": "Vui lòng đăng nhập Discord trước!"}, status=401)
        try:
            data = await request.json()
            item_id = str(data.get("item_id") or "")
        except Exception:
            return web.json_response({"success": False, "msg": "Thiếu mã vật phẩm."}, status=400)

        res = await db_manager.buy_shop_item(session_data["user_id"], item_id)
        if res.get("success") and "item" in res:
            item = res["item"]
            itype = item["type"]
            if itype == "pet":
                daily_b = int(item.get("daily_bonus", 0) or 0)
                trivia_b = int(item.get("trivia_bonus", 0) or 0)
                trivia_txt = f" và +{trivia_b} 💎 khi thắng !trivia" if trivia_b > 0 else ""
                msg = (
                    f"🎉 Đã nhận nuôi {item.get('icon', '🐾')} {item['name']} và tự động cho đi đồng hành! "
                    f"Thú cưng sẽ hiển thị trên Sidebar Web, thẻ !rank trên Discord và cộng +{daily_b} 💎 mỗi lần !daily{trivia_txt}."
                )
            elif itype == "theme":
                msg = f"🎨 Đã mở khóa và tự động trang bị nền thẻ '{item['name']}'! Gõ !rank trên Discord để xem thẻ mới nhé."
            else:
                msg = f"✨ Đã mua {item.get('icon', '🎁')} {item['name']}! Vật phẩm đã vào túi đồ và sẽ tự động kích hoạt khi cược minigame."
            res = {
                "success": True,
                "balance": res["balance"],
                "msg": msg,
            }
        return web.json_response(res)

    async def api_shop_equip(self, request):
        """Trang bị nền thẻ !rank hoặc thú cưng từ Web Dashboard."""
        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response({"success": False, "msg": "Vui lòng đăng nhập Discord trước!"}, status=401)
        try:
            data = await request.json()
            item_id = str(data.get("item_id") or "")
        except Exception:
            return web.json_response({"success": False, "msg": "Thiếu mã vật phẩm."}, status=400)

        res = await db_manager.equip_item(session_data["user_id"], item_id)
        return web.json_response(res)

    async def api_daily(self, request):
        """Endpoint điểm danh qua web."""
        if not request.cookies.get("session_token"):
            return web.json_response({"success": False, "msg": "Vui lòng đăng nhập trước!"})

        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response({"success": False, "msg": "Phiên đăng nhập hết hạn!"})

        result = await db_manager.claim_daily(session_data["user_id"])
        return web.json_response(result)

    async def api_monthly(self, request):
        """Endpoint nhận quà tháng qua web."""
        if not request.cookies.get("session_token"):
            return web.json_response({"success": False, "msg": "Vui lòng đăng nhập trước!"})

        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response({"success": False, "msg": "Phiên đăng nhập hết hạn!"})

        result = await db_manager.claim_monthly(session_data["user_id"])
        return web.json_response(result)

    async def api_status(self, request):
        """Trả về trạng thái công khai tối thiểu; thông số hệ thống nhạy cảm CHỈ trả cho duy nhất User ID chủ bot."""
        session_data = await self._get_session(request)
        is_owner = self._is_owner_session(session_data)

        guilds = getattr(self.bot, "guilds", [])
        guild_count = len(guilds)
        user_count = sum(g.member_count for g in guilds if getattr(g, "member_count", None))

        payload = {
            "status": "online",
            "bot_name": str(getattr(self.bot, "user", "Kamisato Ayaka")),
            "guilds": guild_count,
            "users": user_count,
            "uptime_seconds": max(0, int(time.time() - self.started_at)),
            "is_owner": is_owner,
        }
        if is_owner:
            raw_latency = getattr(self.bot, "latency", 0)
            latency = round(raw_latency * 1000) if raw_latency and raw_latency == raw_latency else 0
            payload.update({
                "latency": latency,
                "model_name": get_active_ai_mode_label(),
                "db_connected": bool(db_manager.pool),
                "cogs_count": len(getattr(self.bot, "cogs", {})),
                "cpu_percent": psutil.cpu_percent(interval=None),
                "ram_percent": psutil.virtual_memory().percent,
                "ram_used_mb": round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1),
                "opus_loaded": discord.opus.is_loaded(),
                "airi_bridge_enabled": bool(config.AIRI_API_KEY),
                "airi_voice_mode": (
                    "Fish Audio (Ayaka Clone) + Edge-TTS"
                    if (config.FISH_AUDIO_API_KEY and config.FISH_AUDIO_AYAKA_REF_ID)
                    else "Edge-TTS (HoaiMy / Nanami)"
                ),
            })
        return web.json_response(payload)

    async def api_music(self, request):
        """Trả về bài hát đang phát (kèm lời, hàng đợi, trạng thái điều khiển, lịch sử & yêu thích)."""
        from cogs.music_cog import strip_lrc_timestamps

        music_cog = self.bot.get_cog("MusicCog")
        playing_tracks = []
        owner_ctx = resolve_airi_owner_and_guild(self.bot)
        primary_guild = owner_ctx.get("guild")
        primary_gid = str(getattr(primary_guild, "id", "") or "")

        if music_cog:
            for guild_id, current_data in music_cog.current_song.items():
                guild = self.bot.get_guild(guild_id)
                guild_name = guild.name if guild else "Unknown Server"
                queue = music_cog.song_queues.get(guild_id, []) if hasattr(music_cog, "song_queues") else []
                np = music_cog.get_now_playing_state(guild_id) if callable(getattr(music_cog, "get_now_playing_state", None)) else {}

                if isinstance(current_data, dict):
                    synced_lrc = str(np.get("synced_lrc") or current_data.get("synced_lrc") or "")
                    track = {
                        "guild_id": str(guild_id),
                        "server": guild_name,
                        "title": current_data.get("title", "Unknown Title"),
                        "clean_title": np.get("clean_title") or current_data.get("clean_title") or current_data.get("title", ""),
                        "artist": np.get("artist") or current_data.get("artist", ""),
                        "thumbnail": current_data.get("thumbnail", ""),
                        "duration": current_data.get("duration", 0),
                        "duration_ms": int(np.get("duration_ms") or round(float(current_data.get("duration") or 0) * 1000)),
                        "position_ms": int(np.get("position_ms") or 0),
                        "is_paused": bool(np.get("is_paused", False)),
                        "loop_mode": int(np.get("loop_mode", getattr(music_cog, "loop_mode", {}).get(guild_id, 0))),
                        "autoplay": bool(np.get("autoplay", getattr(music_cog, "autoplay_mode", {}).get(guild_id, False))),
                        "volume": int(np.get("volume", round(float(getattr(music_cog, "volumes", {}).get(guild_id, 1.0)) * 100))),
                        "requester": current_data.get("requester", ""),
                        "source": current_data.get("source", "youtube"),
                        "audio_mode": current_data.get("audio_mode", ""),
                        "video_id": str(current_data.get("video_id") or ""),
                        "webpage_url": str(current_data.get("webpage_url") or ""),
                        "synced_lrc": synced_lrc,
                        "plain_lyrics": strip_lrc_timestamps(synced_lrc) if synced_lrc else "",
                        "queue_count": len(queue),
                        "queue": list(np.get("queue") or []),
                    }
                else:
                    track = {
                        "guild_id": str(guild_id),
                        "server": guild_name,
                        "title": str(current_data),
                        "clean_title": str(current_data),
                        "artist": "",
                        "thumbnail": "",
                        "duration": 0,
                        "duration_ms": 0,
                        "position_ms": 0,
                        "is_paused": False,
                        "loop_mode": 0,
                        "autoplay": False,
                        "volume": 100,
                        "requester": "",
                        "source": "",
                        "audio_mode": "",
                        "video_id": "",
                        "webpage_url": "",
                        "synced_lrc": "",
                        "plain_lyrics": "",
                        "queue_count": len(queue),
                        "queue": [],
                    }
                playing_tracks.append(track)

        session_data = await self._get_session(request)
        can_see_guild = bool(
            session_data
            and primary_guild is not None
            and self._user_can_access_guild(str(session_data["user_id"]), primary_guild)
        )
        if not session_data:
            for tr in playing_tracks:
                tr["guild_id"] = ""

        history = await db_manager.get_music_history(primary_gid, limit=15) if (can_see_guild and primary_gid) else []
        favorites = []
        if session_data:
            favorites = await db_manager.get_music_favorites(str(session_data["user_id"]), limit=30)

        return web.json_response({
            "playing": len(playing_tracks) > 0,
            "primary_guild_id": primary_gid if can_see_guild else "",
            "tracks": playing_tracks,
            "history": history,
            "favorites": favorites,
        })

    async def api_music_control(self, request):
        """Điều khiển phát nhạc Discord trực tiếp từ Web Dashboard (yêu cầu đăng nhập & thuộc server)."""
        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response({"ok": False, "message": "Vui lòng đăng nhập Discord trước!"}, status=401)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "message": "Dữ liệu không hợp lệ."}, status=400)

        uid = str(session_data["user_id"])
        action = str(body.get("action") or "").strip().lower()
        query = str(body.get("query") or "").strip()

        if action == "remove_favorite":
            removed = await db_manager.remove_music_favorite(uid, query)
            return web.json_response({
                "ok": removed,
                "message": "Đã xóa bài hát khỏi danh sách Yêu thích." if removed else "Không tìm thấy bài hát để xóa.",
            })

        raw_gid = str(body.get("guild_id") or "").strip()
        target_guild = None
        if raw_gid.isdigit() and callable(getattr(self.bot, "get_guild", None)):
            target_guild = self.bot.get_guild(int(raw_gid))
        if target_guild is None:
            target_guild = resolve_airi_owner_and_guild(self.bot).get("guild")

        if target_guild is not None and not self._user_can_access_guild(uid, target_guild):
            return web.json_response(
                {"ok": False, "message": "Bạn không thuộc máy chủ này nên không thể điều khiển nhạc."},
                status=403,
            )

        member = None
        if target_guild is not None and uid.isdigit() and callable(getattr(target_guild, "get_member", None)):
            member = target_guild.get_member(int(uid))
        actor_ctx = {
            "guild": target_guild,
            "owner_id": uid,
            "owner_member": member,
            "owner_name": str((session_data.get("discord_data") or {}).get("global_name") or (session_data.get("discord_data") or {}).get("username") or "Nhà Lữ Hành"),
            "default_channel_id": resolve_airi_owner_and_guild(self.bot).get("default_channel_id") or 0,
        }
        ok, msg = await control_discord_music(action, query, self.bot, actor_ctx, db=db_manager)
        return web.json_response({"ok": ok, "message": msg})

    async def api_affection_gift(self, request):
        """Tặng quà cho Ayaka từ Web Dashboard để tăng Độ Thiện Cảm."""
        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response({"success": False, "msg": "Vui lòng đăng nhập Discord trước!"}, status=401)
        try:
            body = await request.json()
            gift_id = str(body.get("gift_id") or "").strip()
        except Exception:
            return web.json_response({"success": False, "msg": "Thiếu mã quà tặng."}, status=400)
        res = await db_manager.give_ayaka_gift(str(session_data["user_id"]), gift_id)
        return web.json_response(res)

    async def api_add_memory(self, request):
        """Thêm 1 mẩu trí nhớ dài hạn từ Web Dashboard (chạy qua Priority-0 Guardrail)."""
        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response({"success": False, "msg": "Vui lòng đăng nhập Discord trước!"}, status=401)
        try:
            body = await request.json()
            fact = str(body.get("fact") or "").strip()
        except Exception:
            return web.json_response({"success": False, "msg": "Dữ liệu không hợp lệ."}, status=400)
        if not fact:
            return web.json_response({"success": False, "msg": "Nội dung trí nhớ không được để trống."}, status=400)
        block = check_safety_and_scope(fact)
        if block is not None:
            _, refusal = build_refusal_reply(block.category)
            return web.json_response({"success": False, "msg": refusal}, status=400)
        res = await db_manager.add_user_memory(str(session_data["user_id"]), fact)
        return web.json_response(res)

    async def api_delete_memory(self, request):
        """Xóa 1 mẩu trí nhớ dài hạn từ Web Dashboard."""
        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response({"success": False, "msg": "Vui lòng đăng nhập Discord trước!"}, status=401)
        target = str(request.query.get("id") or request.query.get("q") or "").strip()
        if not target:
            return web.json_response({"success": False, "msg": "Thiếu ID hoặc từ khóa cần xóa."}, status=400)
        res = await db_manager.delete_user_memory(str(session_data["user_id"]), target)
        return web.json_response({"success": int(res.get("deleted") or 0) > 0, **res})

    async def api_channels(self, request):
        """Trả về danh sách kênh văn bản user có quyền xem (yêu cầu đăng nhập Discord)."""
        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response({"error": "Vui lòng đăng nhập Discord."}, status=401)
        uid = str(session_data["user_id"])

        channels = []
        for guild in self.bot.guilds:
            if not self._user_can_access_guild(uid, guild):
                continue
            member = guild.get_member(int(uid)) if uid.isdigit() and callable(getattr(guild, "get_member", None)) else None
            is_owner = is_unified_owner(uid, self.bot, guild)
            for channel in guild.text_channels:
                bot_perms = channel.permissions_for(guild.me)
                if not bot_perms.send_messages:
                    continue
                if not is_owner and member is not None:
                    if not getattr(channel.permissions_for(member), "view_channel", True):
                        continue
                channels.append({
                    "id": str(channel.id),
                    "name": f"#{channel.name} ({guild.name})",
                    "channel_name": f"#{channel.name}",
                    "guild_name": guild.name,
                    "guild_id": str(guild.id),
                })
        return web.json_response(channels)

    async def api_get_schedules(self, request):
        """Lấy danh sách báo thức của server user tham gia (yêu cầu đăng nhập Discord)."""
        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response({"error": "Vui lòng đăng nhập Discord."}, status=401)
        uid = str(session_data["user_id"])

        schedules = await db_manager.get_schedules()
        enriched = []
        for row in schedules:
            item = dict(row)
            item["time_str"] = normalize_schedule_time(str(item.get("time_str") or "")) or str(item.get("time_str") or "")
            guild = None
            channel = None
            channel_ok = False
            try:
                guild = self.bot.get_guild(int(item["guild_id"]))
                if not self._user_can_access_guild(uid, guild):
                    continue
                if guild:
                    channel = guild.get_channel(int(item["channel_id"]))
                    if isinstance(channel, discord.TextChannel) and getattr(guild, "me", None):
                        channel_ok = channel.permissions_for(guild.me).send_messages
            except (TypeError, ValueError):
                continue
            item["guild_name"] = guild.name if guild else f"Server #{item.get('guild_id', '?')}"
            item["channel_name"] = f"#{channel.name}" if channel else f"Kênh #{item.get('channel_id', '?')}"
            item["channel_ok"] = channel_ok
            enriched.append(item)
        return web.json_response(enriched)

    async def api_schedules_system(self, request):
        """Trả về đồng hồ bot (UTC+7) và trạng thái 2 báo thức cố định 06:00 & 22:00 (yêu cầu đăng nhập)."""
        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response({"error": "Vui lòng đăng nhập Discord."}, status=401)
        uid = str(session_data["user_id"])
        allowed_guild_names = {
            g.name for g in getattr(self.bot, "guilds", []) if self._user_can_access_guild(uid, g)
        }

        sys_cog = self.bot.get_cog("SysCog")
        if sys_cog and hasattr(sys_cog, "get_builtin_alarms_status"):
            payload = dict(sys_cog.get_builtin_alarms_status())
            filtered_alarms = []
            for alarm in payload.get("alarms", []):
                acopy = dict(alarm)
                acopy["targets"] = [t for t in alarm.get("targets", []) if t.get("guild") in allowed_guild_names]
                filtered_alarms.append(acopy)
            payload["alarms"] = filtered_alarms
            return web.json_response(payload)

        now_vn = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7)))
        return web.json_response({
            "bot_time": now_vn.strftime("%H:%M (%d/%m/%Y)"),
            "loop_running": False,
            "alarms": [
                {"kind": "6am", "time_str": "06:00", "title": "Chào buổi sáng & Thời tiết TP.HCM", "targets": []},
                {"kind": "10pm", "time_str": "22:00", "title": "Nhắc nhở đi ngủ & kiểm tra Nhựa/Daily", "targets": []},
            ],
        })

    def _user_can_access_guild(self, user_id: str, guild: Optional[discord.Guild]) -> bool:
        """Chỉ cho phép chủ bot hoặc thành viên/chủ server truy cập dữ liệu của server đó."""
        uid = str(user_id or "").strip()
        if not uid:
            return False
        if config.DISCORD_OWNER_ID and uid == str(config.DISCORD_OWNER_ID):
            return True
        if guild is None:
            return False
        if str(getattr(guild, "owner_id", "") or "") == uid:
            return True
        if uid.isdigit() and callable(getattr(guild, "get_member", None)):
            return guild.get_member(int(uid)) is not None
        return False

    def _user_can_manage_schedules(self, user_id: str, guild: Optional[discord.Guild]) -> bool:
        """Chỉ Chủ Phòng Trà hoặc Quản Lý Phòng Trà (Manage Guild / Manage Channels) mới được sửa/gửi thử lịch trình."""
        uid = str(user_id or "").strip()
        if not uid:
            return False
        if is_unified_owner(uid, self.bot, guild):
            return True
        if guild is None or not uid.isdigit() or not callable(getattr(guild, "get_member", None)):
            return False
        member = guild.get_member(int(uid))
        if member is None:
            return False
        perms = getattr(member, "guild_permissions", None)
        return bool(
            getattr(perms, "administrator", False)
            or getattr(perms, "manage_guild", False)
            or getattr(perms, "manage_channels", False)
        )

    async def api_schedules_test(self, request):
        """Gửi thử ngay lập tức báo thức cố định hoặc lịch trình tùy chỉnh (chỉ Chủ/Quản Lý)."""
        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response(
                {"success": False, "msg": "Vui lòng đăng nhập Discord trước khi gửi thử lịch trình!"},
                status=401,
            )

        uid = str(session_data["user_id"])
        now_ts = time.time()
        last_ts = self._schedule_test_cooldowns.get(uid, 0.0)
        wait_sec = int(15 - (now_ts - last_ts))
        if now_ts - last_ts < 15:
            return web.json_response(
                {"success": False, "msg": f"Vui lòng đợi {max(1, wait_sec)} giây trước khi bấm gửi thử tiếp."},
                status=429,
            )

        try:
            body = await request.json()
        except Exception:
            return web.json_response({"success": False, "msg": "Dữ liệu không hợp lệ."}, status=400)

        sys_cog = self.bot.get_cog("SysCog")
        if not sys_cog:
            return web.json_response({"success": False, "msg": "Module lịch trình chưa sẵn sàng."}, status=503)

        kind = str(body.get("kind") or "custom").lower()
        date_str = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7))).strftime("%d/%m/%Y")

        if kind in ("6am", "10pm"):
            guilds = list(getattr(self.bot, "guilds", None) or [])
            if not any(self._user_can_manage_schedules(uid, g) for g in guilds):
                return web.json_response(
                    {"success": False, "error": "Chỉ Chủ Phòng Trà hoặc Quản Lý Phòng Trà mới được chỉnh sửa hoặc gửi thử lịch trình máy chủ."},
                    status=403,
                )
            self._schedule_test_cooldowns[uid] = now_ts
            results = (
                await sys_cog._run_6am_greeting(date_str)
                if kind == "6am"
                else await sys_cog._run_10pm_goodnight(date_str)
            )
            ok_items = [r for r in results if r["ok"]]
            if not ok_items:
                err_detail = results[0]["error"] if results else "Bot chưa ở trong server nào."
                return web.json_response({"success": False, "msg": f"Không thể gửi bản tin: {err_detail}"})
            channels_txt = ", ".join(f"{r['channel']} ({r['guild']})" for r in ok_items)
            return web.json_response({"success": True, "msg": f"Đã gửi thử bản tin lúc {kind.upper()} tới: {channels_txt}"})

        schedule_id = body.get("id")
        if not schedule_id:
            return web.json_response({"success": False, "msg": "Thiếu ID lịch trình."}, status=400)
        schedule = await db_manager.get_schedule_by_id(int(schedule_id))
        if not schedule:
            return web.json_response({"success": False, "msg": "Không tìm thấy lịch trình này trong DB."}, status=404)

        target_guild = self.bot.get_guild(int(schedule["guild_id"])) if str(schedule.get("guild_id") or "").isdigit() else None
        if not self._user_can_manage_schedules(uid, target_guild):
            return web.json_response(
                {"success": False, "error": "Chỉ Chủ Phòng Trà hoặc Quản Lý Phòng Trà mới được chỉnh sửa hoặc gửi thử lịch trình máy chủ."},
                status=403,
            )

        self._schedule_test_cooldowns[uid] = now_ts
        res = await sys_cog._process_single_schedule(schedule)
        if res.get("ok"):
            return web.json_response({"success": True, "msg": f"Đã gửi thử lịch ({schedule['time_str']}) tới {res['channel']} ({res['guild']})!"})
        return web.json_response({"success": False, "msg": f"Không gửi được tới kênh: {res.get('error')}"})

    async def api_post_schedules(self, request):
        """Thêm lịch báo thức mới (chỉ Chủ Phòng Trà hoặc Quản Lý Phòng Trà)."""
        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response(
                {"success": False, "error": "Vui lòng đăng nhập Discord trước khi chỉnh sửa lịch trình!"},
                status=401,
            )

        try:
            data = await request.json()
            guild_id = data.get("guild_id")
            channel_id = data.get("channel_id")
            time_str = normalize_schedule_time(str(data.get("time_str") or ""))
            prompt = str(data.get("prompt") or "").strip()
            weather_location = str(data.get("weather_location") or "").strip()

            if not all([guild_id, channel_id, prompt]):
                return web.json_response({"success": False, "error": "Thiếu dữ liệu bắt buộc!"})
            if not time_str:
                return web.json_response({"success": False, "error": "Giờ kích hoạt không hợp lệ (dạng HH:MM)."})
            if len(prompt) > MAX_SCHEDULE_PROMPT_LEN:
                return web.json_response(
                    {"success": False, "error": f"Nội dung nhắc nhở tối đa {MAX_SCHEDULE_PROMPT_LEN} ký tự."},
                    status=400,
                )
            if len(weather_location) > MAX_WEATHER_LOC_LEN:
                return web.json_response(
                    {"success": False, "error": f"Tên địa điểm thời tiết tối đa {MAX_WEATHER_LOC_LEN} ký tự."},
                    status=400,
                )

            block = check_safety_and_scope(prompt)
            if block is not None:
                _, refusal = build_refusal_reply(block.category)
                return web.json_response({"success": False, "error": refusal}, status=400)

            guild = self.bot.get_guild(int(guild_id))
            channel = guild.get_channel(int(channel_id)) if guild else None
            if not guild or not isinstance(channel, discord.TextChannel):
                return web.json_response({"success": False, "error": "Không tìm thấy máy chủ hoặc kênh văn bản đã chọn."})
            if not self._user_can_manage_schedules(str(session_data["user_id"]), guild):
                return web.json_response(
                    {"success": False, "error": "Chỉ Chủ Phòng Trà hoặc Quản Lý Phòng Trà mới được chỉnh sửa hoặc gửi thử lịch trình máy chủ."},
                    status=403,
                )
            if getattr(guild, "me", None) and not channel.permissions_for(guild.me).send_messages:
                return web.json_response({"success": False, "error": f"Bot thiếu quyền Send Messages tại #{channel.name}."})

            existing_scheds = await db_manager.get_schedules()
            guild_count = sum(1 for r in (existing_scheds or []) if str(r.get("guild_id")) == str(guild_id))
            if guild_count >= MAX_SCHEDULES_PER_GUILD:
                return web.json_response(
                    {"success": False, "error": f"Mỗi máy chủ chỉ được tạo tối đa {MAX_SCHEDULES_PER_GUILD} lịch trình tùy chỉnh."},
                    status=400,
                )

            success, err_msg = await db_manager.add_schedule(
                guild_id, channel_id, time_str, prompt, weather_location
            )
            if success:
                return web.json_response({"success": True})
            return web.json_response({"success": False, "error": err_msg})
        except Exception as e:
            logger.error(f"Lỗi POST /api/schedules: {e}")
            return web.json_response({"success": False, "error": "Không thể lưu lịch trình lúc này."}, status=500)

    async def api_delete_schedules(self, request):
        """Xóa lịch báo thức (chỉ Chủ Phòng Trà hoặc Quản Lý Phòng Trà)."""
        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response(
                {"success": False, "error": "Vui lòng đăng nhập Discord trước khi chỉnh sửa lịch trình!"},
                status=401,
            )

        try:
            schedule_id = request.query.get("id")
            if not schedule_id:
                return web.json_response({"success": False, "error": "Thiếu ID"})

            schedule = await db_manager.get_schedule_by_id(int(schedule_id))
            if not schedule:
                return web.json_response({"success": False, "error": "Không tìm thấy lịch trình."}, status=404)
            target_guild = self.bot.get_guild(int(schedule["guild_id"])) if str(schedule.get("guild_id") or "").isdigit() else None
            if not self._user_can_manage_schedules(str(session_data["user_id"]), target_guild):
                return web.json_response(
                    {"success": False, "error": "Chỉ Chủ Phòng Trà hoặc Quản Lý Phòng Trà mới được chỉnh sửa hoặc gửi thử lịch trình máy chủ."},
                    status=403,
                )

            success = await db_manager.delete_schedule(int(schedule_id))
            return web.json_response({"success": success})
        except Exception as e:
            logger.error(f"Lỗi DELETE /api/schedules: {e}")
            return web.json_response({"success": False, "error": "Không thể xóa lịch trình lúc này."}, status=500)

    async def api_leaderboard(self, request):
        """Trả về danh sách top 50 người dùng có EXP cao nhất (không lộ Discord Snowflake ID)."""
        top_users = await db_manager.get_top_users(limit=50)
        default_avatar = "https://cdn.discordapp.com/embed/avatars/0.png"

        result = []
        for u in top_users:
            uid_str = str(u["user_id"])
            user = None
            try:
                user = self.bot.get_user(int(uid_str))
            except (TypeError, ValueError):
                user = None

            rank = len(result) + 1
            if user:
                result.append({
                    "rank": rank,
                    "username": str(user.name),
                    "display_name": user.display_name,
                    "avatar": user.display_avatar.url if getattr(user, "display_avatar", None) else default_avatar,
                    "exp": u["exp"],
                    "level": u["level"],
                })
            else:
                result.append({
                    "rank": rank,
                    "username": f"user_{uid_str[-4:]}",
                    "display_name": f"Nhà Lữ Hành #{uid_str[-4:]}",
                    "avatar": default_avatar,
                    "exp": u["exp"],
                    "level": u["level"],
                })
        return web.json_response(result)

    async def api_gacha_collection(self, request):
        session_data = await self._get_session(request)
        if not session_data:
            msg = (
                "Phiên đăng nhập đã hết hạn!"
                if request.cookies.get("session_token")
                else "Vui lòng đăng nhập để đồng bộ kho nhân vật của bạn!"
            )
            return web.json_response({
                "success": True,
                "collection": [],
                "primogems": 0,
                "pity_4star": 0,
                "pity_5star": 0,
                "total_pulls": 0,
                "authenticated": False,
                "msg": msg,
            })

        user_id = str(session_data["user_id"])
        collection = []
        primos = 0
        pity_summary = await db_manager.get_gacha_summary(user_id)

        if db_manager.pool:
            async with db_manager.pool.acquire() as db:
                rows = await db.fetch(
                    "SELECT character_id, game, copies FROM gacha_inventory WHERE user_id = $1",
                    user_id,
                )
                merged = {}
                for r in rows:
                    cid = normalize_character_id(r["character_id"])
                    if cid in merged:
                        merged[cid]["copies"] = min(7, merged[cid]["copies"] + r["copies"])
                    else:
                        merged[cid] = {"character_id": cid, "game": r["game"], "copies": min(7, r["copies"])}
                collection = list(merged.values())

                user_row = await db.fetchrow("SELECT primogems FROM users WHERE user_id = $1", user_id)
                primos = user_row["primogems"] if user_row else 0

        return web.json_response({
            "success": True,
            "authenticated": True,
            "collection": collection,
            "primogems": primos,
            "pity_4star": pity_summary["pity_4star"],
            "pity_5star": pity_summary["pity_5star"],
            "total_pulls": pity_summary["total_pulls"],
        })

    async def api_gacha_roll(self, request):
        """Thực hiện quay gacha x1 hoặc x10 trực tiếp từ Web Dashboard."""
        if not request.cookies.get("session_token"):
            return web.json_response({"success": False, "msg": "Vui lòng đăng nhập Discord trước khi cầu nguyện!"})

        session_data = await self._get_session(request)
        if not session_data:
            return web.json_response({"success": False, "msg": "Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại!"})

        user_id = str(session_data["user_id"])

        try:
            body = await request.json()
            count = int(body.get("count", 1))
            if count not in [1, 10]:
                return web.json_response({"success": False, "msg": "Chỉ có thể cầu nguyện x1 hoặc x10!"})
        except Exception:
            count = 1

        gacha_cog = self.bot.get_cog("GachaCog")
        if not gacha_cog:
            return web.json_response({"success": False, "msg": "Hệ thống gacha đang bận, vui lòng thử lại sau!"})

        res = await gacha_cog.perform_pulls(user_id, count)
        return web.json_response(res)

    # Các hàm phục vụ file tĩnh (Frontend)
    async def serve_index(self, request):
        with open(os.path.join(DASHBOARD_DIR, "index.html"), "r", encoding="utf-8") as f:
            return web.Response(text=f.read(), content_type="text/html")

    async def serve_leaderboard(self, request):
        raise web.HTTPFound("/")

    async def serve_css(self, request):
        with open(os.path.join(DASHBOARD_DIR, "style.css"), "r", encoding="utf-8") as f:
            return web.Response(text=f.read(), content_type="text/css")

    async def serve_js(self, request):
        with open(os.path.join(DASHBOARD_DIR, "app.js"), "r", encoding="utf-8") as f:
            return web.Response(text=f.read(), content_type="application/javascript")

    async def serve_gacha_js(self, request):
        with open(os.path.join(DASHBOARD_DIR, "gacha.js"), "r", encoding="utf-8") as f:
            return web.Response(text=f.read(), content_type="application/javascript")

    async def serve_characters_json(self, request):
        path = os.path.join(ROOT_DIR, "data", "characters.json")
        with open(path, "r", encoding="utf-8") as f:
            return web.Response(text=f.read(), content_type="application/json")

    async def serve_favicon(self, request):
        return web.FileResponse(os.path.join(DASHBOARD_DIR, "assets", "emojis", "AyakaEmoji.jpg"))


async def start_web_server(bot, port=928):
    """Khởi động Web Server chạy ngầm trong bot."""
    port = int(os.getenv("PORT", port))
    dash_board = WebDashboard(bot)
    runner = web.AppRunner(dash_board.app)
    await runner.setup()

    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"🌐 Web Dashboard đang chạy tại: http://localhost:{port}")
