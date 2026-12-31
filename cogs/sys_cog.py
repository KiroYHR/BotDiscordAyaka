import asyncio
import datetime
import logging
import platform
import time
import unicodedata
from typing import Any, Optional
from urllib.parse import quote

import aiohttp
import discord
from discord.ext import commands, tasks
import psutil

from core import config
from core.concierge import strip_accents
from data.database import db_manager, normalize_schedule_time

logger = logging.getLogger("SysCog")
VN_TZ = datetime.timezone(datetime.timedelta(hours=7))
WEATHER_CACHE_TTL_SEC = 10800.0  # 3 giờ
MET_NO_USER_AGENT = f"AyakaDiscordBot/1.0 ({config.WEB_BASE_URL})"

NEW_YEAR_2027_EVENT_KEY = "new_year_2027_16000"
NEW_YEAR_2027_AMOUNT = 16000
NEW_YEAR_2027_START = datetime.datetime(2027, 1, 1, 0, 0, 0, tzinfo=VN_TZ)
NEW_YEAR_2027_END = datetime.datetime(2027, 1, 3, 0, 0, 0, tzinfo=VN_TZ)


def find_news_channel(guild: Optional[discord.Guild]) -> Optional[discord.TextChannel]:
    """Tìm kênh bản tin ưu tiên #bản-tin-hiệp-hội-yashiro (kể cả có emoji/prefix) -> fallback system_channel."""
    if not guild or not getattr(guild, "me", None):
        return None

    sendable: list[tuple[str, str, discord.TextChannel]] = []
    for ch in guild.text_channels:
        perms = ch.permissions_for(guild.me)
        if not perms.send_messages:
            continue
        nfc_name = unicodedata.normalize("NFC", ch.name).lower()
        ascii_name = strip_accents(nfc_name)
        sendable.append((nfc_name, ascii_name, ch))

    for nfc_name, ascii_name, ch in sendable:
        if nfc_name == "bản-tin-hiệp-hội-yashiro" or ascii_name == "ban tin hiep hoi yashiro":
            return ch
    for nfc_name, ascii_name, ch in sendable:
        if "bản-tin-hiệp-hội-yashiro" in nfc_name or "hiệp-hội-yashiro" in nfc_name or "ban tin hiep hoi yashiro" in ascii_name:
            return ch
    for nfc_name, ascii_name, ch in sendable:
        if "bản-tin" in nfc_name or "ban tin" in ascii_name:
            return ch

    sys_ch = getattr(guild, "system_channel", None)
    if isinstance(sys_ch, discord.TextChannel) and sys_ch.permissions_for(guild.me).send_messages:
        return sys_ch
    return None

# Toạ độ cố định (OpenWeatherMap không nhận diện được tên "District 1, ..." nên dùng lat/lon)
HCM_LOCATIONS = [
    ("TP.HCM", 10.7769, 106.7009),
    ("Quận 1", 10.7756, 106.7004),
    ("Thủ Đức", 10.8494, 106.7537),
    ("Quận 7", 10.7340, 106.7218),
]
NO_WEATHER_TEXT = "tạm thời chưa lấy được dữ liệu ☁️"

# Mã thời tiết WMO của Open-Meteo
WMO_CODES_VI = {
    0: "trời quang", 1: "ít mây", 2: "mây rải rác", 3: "nhiều mây",
    45: "sương mù", 48: "sương mù đóng băng",
    51: "mưa phùn nhẹ", 53: "mưa phùn", 55: "mưa phùn dày",
    61: "mưa nhẹ", 63: "mưa vừa", 65: "mưa to",
    80: "mưa rào nhẹ", 81: "mưa rào", 82: "mưa rào rất to",
    95: "dông", 96: "dông kèm mưa đá", 99: "dông mạnh kèm mưa đá",
}

# Mã thời tiết MET Norway (api.met.no)
MET_NO_CODES_VI = (
    ("thunder", "dông"),
    ("heavyrainshowers", "mưa rào to"),
    ("lightrainshowers", "mưa rào nhẹ"),
    ("rainshowers", "mưa rào"),
    ("heavyrain", "mưa to"),
    ("lightrain", "mưa nhẹ"),
    ("rain", "mưa"),
    ("partlycloudy", "mây rải rác"),
    ("cloudy", "nhiều mây"),
    ("fair", "ít mây"),
    ("clearsky", "trời quang"),
    ("fog", "sương mù"),
)


def _map_met_no_symbol(symbol_code: str) -> str:
    code = (symbol_code or "").lower()
    for key, label in MET_NO_CODES_VI:
        if key in code:
            return label
    return "không rõ"


class SysCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._last_checked_key = ""
        self._weather_cache: dict[str, tuple[float, str]] = {}
        self._new_year_2027_done = False
        self._new_year_lock = asyncio.Lock()
        self.daily_greeting.start()
        
    def cog_unload(self):
        self.daily_greeting.cancel()

    def _collect_human_recipient_ids(self) -> tuple[list[str], set[str]]:
        """Thu thập danh sách ID thành viên thật (loại trừ toàn bộ bot) trong tất cả server."""
        human_ids: set[str] = set()
        bot_ids: set[str] = set()
        bot_user = getattr(self.bot, "user", None)
        if bot_user is not None and getattr(bot_user, "id", None) is not None:
            bot_ids.add(str(bot_user.id))
        for guild in getattr(self.bot, "guilds", None) or []:
            for member in getattr(guild, "members", None) or []:
                mid = str(getattr(member, "id", "") or "").strip()
                if not mid:
                    continue
                if getattr(member, "bot", False):
                    bot_ids.add(mid)
                else:
                    human_ids.add(mid)
        human_ids -= bot_ids
        return sorted(human_ids), bot_ids

    @staticmethod
    def _build_new_year_2027_embed(recipient_count: int) -> discord.Embed:
        embed = discord.Embed(
            title="🎆 Chúc Mừng Năm Mới 2027 — Happy New Year 2027!",
            description=(
                "Đồng hồ đã điểm **00:00 ngày 01/01/2027**! ✨\n"
                "Kamisato Ayaka xin gửi lời **Chúc Mừng Năm Mới 2027** ấm áp nhất tới toàn thể mọi người! 🌸❄️\n\n"
                "🥂 Chúc cậu và tất cả bạn bè một năm **2027** thật nhiều **sức khỏe, niềm vui, bình an, học tập & công việc thuận lợi**, "
                "có thật nhiều khoảnh khắc đáng nhớ bên nhau và luôn gặp nhiều may mắn — nhất là **nổ vàng liên tục** trong mọi hành trình nhé! ✨\n\n"
                f"🎁 **Quà Chúc Mừng Năm Mới 2027:**\n"
                f"Ayaka đã tự động gửi tặng **`+{NEW_YEAR_2027_AMOUNT:,} 💎 Nguyên Thạch`** "
                f"*(tương đương **100 lượt Cầu Nguyện `!gacha 10`** — đủ chạm bảo hiểm SSR!)* "
                f"tới toàn bộ **{recipient_count}** thành viên.\n\n"
                f"• Thử vận may đầu năm 2027 ngay bằng **`!gacha 10`**, ghé **`!shop`**, hoặc mở [Web Dashboard]({config.WEB_BASE_URL}) nha! 🎉"
            ),
            color=0xF2C666,
        )
        embed.set_footer(text="Chúc Mừng Năm Mới 01/01/2027 • Tự động gửi 1 lần duy nhất bởi Kamisato Ayaka 🌸")
        return embed

    async def _check_and_run_new_year_2027(
        self,
        now: Optional[datetime.datetime] = None,
        db: Any = None,
    ) -> Optional[dict[str, Any]]:
        """Tự động phát Quà Chúc Mừng Năm Mới 2027 (+16,000 💎 = 100 lượt gacha) đúng 1 lần duy nhất lúc 00:00 01/01/2027 (UTC+7)."""
        now_vn = now if now is not None else datetime.datetime.now(VN_TZ)
        if getattr(self, "_new_year_2027_done", False):
            return None
        if now_vn < NEW_YEAR_2027_START or now_vn >= NEW_YEAR_2027_END:
            return None

        lock = getattr(self, "_new_year_lock", None)
        if lock is None:
            lock = asyncio.Lock()
            self._new_year_lock = lock

        active_db = db if db is not None else db_manager
        async with lock:
            if getattr(self, "_new_year_2027_done", False):
                return None
            human_ids, bot_ids = self._collect_human_recipient_ids()
            res = await active_db.distribute_event_primogems_once(
                NEW_YEAR_2027_EVENT_KEY,
                human_ids,
                NEW_YEAR_2027_AMOUNT,
                include_existing_db_users=True,
                exclude_user_ids=bot_ids,
            )
            if res.get("already_done"):
                self._new_year_2027_done = True
                return res
            if res.get("distributed"):
                self._new_year_2027_done = True
                embed = self._build_new_year_2027_embed(int(res["recipient_count"]))
                await self._send_guild_news_embed(embed, "New Year 2027 Gift")
                return res
            return res

    @tasks.loop(seconds=20)
    async def daily_greeting(self):
        try:
            now = datetime.datetime.now(VN_TZ)

            # Kiểm tra phát Quà Chúc Mừng Năm Mới 2027 (chạy trước guard trùng phút để phát đúng giây đầu năm)
            if not getattr(self, "_new_year_2027_done", False) and NEW_YEAR_2027_START <= now < NEW_YEAR_2027_END:
                asyncio.create_task(self._check_and_run_new_year_2027(now))

            current_time_str = now.strftime("%H:%M")
            current_date_str = now.strftime("%d/%m/%Y")

            key = f"{current_date_str} {current_time_str}"
            if key == self._last_checked_key:
                return
            self._last_checked_key = key

            # Lấy tất cả lịch trình tùy chỉnh
            schedules = await db_manager.get_schedules()
            for schedule in schedules:
                sched_time = normalize_schedule_time(str(schedule.get("time_str") or ""))
                if sched_time == current_time_str:
                    asyncio.create_task(self._process_single_schedule(schedule))

            # --- Báo thức cố định 06:00 sáng & 22:00 tối (UTC+7) ---
            if current_time_str == "06:00":
                asyncio.create_task(self._run_6am_greeting(current_date_str))
            elif current_time_str == "22:00":
                asyncio.create_task(self._run_10pm_goodnight(current_date_str))
        except Exception as e:
            logger.error(f"Lỗi trong vòng lặp daily_greeting: {e}")

    async def _send_guild_news_embed(self, embed: discord.Embed, label: str) -> list[dict[str, Any]]:
        """Gửi bản tin định kỳ vào kênh #bản-tin-hiệp-hội-yashiro ở các server và trả về kết quả."""
        results: list[dict[str, Any]] = []
        for guild in self.bot.guilds:
            target_channel = find_news_channel(guild)
            if not target_channel:
                logger.warning(f"[{label}] Không tìm thấy kênh gửi tin hợp lệ ở server '{guild.name}' ({guild.id}).")
                results.append({"guild": guild.name, "channel": None, "ok": False, "error": "Không tìm thấy kênh bản tin / thiếu quyền Send Messages"})
                continue

            perms = target_channel.permissions_for(guild.me)
            if not perms.embed_links:
                logger.warning(f"[{label}] Bot thiếu quyền Embed Links tại #{target_channel.name} ({guild.name}).")

            try:
                await target_channel.send(embed=embed)
                logger.info(f"[{label}] Đã gửi bản tin tới #{target_channel.name} ({guild.name}).")
                results.append({"guild": guild.name, "channel": f"#{target_channel.name}", "ok": True, "error": ""})
            except Exception as exc:
                logger.error(f"[{label}] Lỗi gửi bản tin tại #{target_channel.name} ({guild.name}): {exc}")
                results.append({"guild": guild.name, "channel": f"#{target_channel.name}", "ok": False, "error": str(exc)})
        return results

    async def _run_6am_greeting(self, date_str: str) -> list[dict[str, Any]]:
        results = await self.fetch_weather_batch(HCM_LOCATIONS)
        weather_info = "\n".join(
            f"• **{name}:** {res or NO_WEATHER_TEXT}" for (name, _, _), res in zip(HCM_LOCATIONS, results)
        )

        embed = discord.Embed(
            title=f"🌸 Chào Buổi Sáng Hiệp Hội Yashiro — {date_str}",
            description=(
                "Chúc các Nhà Lữ Hành một ngày mới an lành, tràn đầy năng lượng nhé! "
                "Đừng quên `!daily` điểm danh nhận Nguyên Thạch hôm nay nha~ 🍵\n\n"
                f"**Dự báo thời tiết sáng nay:**\n{weather_info}"
            ),
            color=0xFFB7C5,
        )
        embed.set_footer(text="Bản tin tự động lúc 06:00 • Kamisato Ayaka")
        return await self._send_guild_news_embed(embed, "06:00 Greeting")

    async def _run_10pm_goodnight(self, date_str: str) -> list[dict[str, Any]]:
        embed = discord.Embed(
            title=f"🌙 Nhắc Nhở Đi Ngủ 22:00 — {date_str}",
            description=(
                "Đã **22:00 tối** rồi đó các Nhà Lữ Hành ơi~ ✨\n"
                "Hãy tranh thủ tiêu nốt **Nhựa / Sức Mạnh Khai Phá / Pin**, làm nốt Ủy Thác hoặc **`!daily`** (nếu chưa nhận), "
                "rồi tắt máy đi ngủ sớm để giữ gìn sức khỏe nhé! Chúc cả nhà ngủ thật ngon~ 🌸❄️"
            ),
            color=0x6366F1,
        )
        embed.set_footer(text="Nhắc nhở tự động lúc 22:00 • Kamisato Ayaka")
        return await self._send_guild_news_embed(embed, "22:00 Goodnight")

    def get_builtin_alarms_status(self) -> dict[str, Any]:
        """Trả về đồng hồ bot (UTC+7) và trạng thái kênh nhận cho 2 báo thức 06:00 & 22:00."""
        now = datetime.datetime.now(VN_TZ)
        targets = []
        for guild in self.bot.guilds:
            ch = find_news_channel(guild)
            targets.append({
                "guild": guild.name,
                "channel": f"#{ch.name}" if ch else "Chưa tìm thấy kênh bản tin",
                "ok": bool(ch),
            })

        return {
            "bot_time": now.strftime("%H:%M (%d/%m/%Y)"),
            "loop_running": self.daily_greeting.is_running(),
            "alarms": [
                {
                    "kind": "6am",
                    "time_str": "06:00",
                    "title": "Chào buổi sáng & Thời tiết TP.HCM",
                    "targets": targets,
                },
                {
                    "kind": "10pm",
                    "time_str": "22:00",
                    "title": "Nhắc nhở đi ngủ & kiểm tra Nhựa/Daily",
                    "targets": targets,
                },
            ],
        }

    def _get_cached_weather(self, cache_key: str) -> str:
        entry = self._weather_cache.get(cache_key)
        if entry and (time.time() - entry[0]) < WEATHER_CACHE_TTL_SEC:
            return entry[1]
        return ""

    def _set_cached_weather(self, cache_key: str, value: str) -> None:
        if value:
            self._weather_cache[cache_key] = (time.time(), value)

    async def _get_json(
        self,
        session: aiohttp.ClientSession,
        url: str,
        params: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
        retries: int = 2,
    ):
        """GET JSON có timeout + thử lại, trả về None nếu thất bại."""
        for attempt in range(retries):
            try:
                async with session.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status == 200:
                        return await resp.json()
                    logger.warning(f"Weather API {url} trả về HTTP {resp.status} (lần {attempt + 1})")
            except Exception as e:
                logger.warning(f"Weather API {url} lỗi (lần {attempt + 1}): {e}")
            if attempt + 1 < retries:
                await asyncio.sleep(1)
        return None

    async def _fetch_open_meteo_batch(
        self,
        session: aiohttp.ClientSession,
        locations: list[tuple[str, float, float]],
    ) -> list[str]:
        lats = ",".join(f"{lat:.4f}" for _, lat, _ in locations)
        lons = ",".join(f"{lon:.4f}" for _, _, lon in locations)
        data = await self._get_json(session, "https://api.open-meteo.com/v1/forecast", {
            "latitude": lats,
            "longitude": lons,
            "current": "temperature_2m,relative_humidity_2m,weather_code",
            "timezone": "Asia/Ho_Chi_Minh",
        })
        if not data:
            return [""] * len(locations)
        items = data if isinstance(data, list) else [data]
        results: list[str] = []
        for idx in range(len(locations)):
            if idx < len(items) and isinstance(items[idx], dict) and "current" in items[idx]:
                cur = items[idx]["current"]
                desc = WMO_CODES_VI.get(cur.get("weather_code"), "không rõ")
                results.append(f"{desc}, {round(cur['temperature_2m'])}°C, độ ẩm {cur['relative_humidity_2m']}%")
            else:
                results.append("")
        return results

    async def _fetch_openweather(
        self,
        session: aiohttp.ClientSession,
        location: str,
        lat: Optional[float],
        lon: Optional[float],
    ) -> str:
        if not config.WEATHER_API_KEY:
            return ""
        params: dict[str, Any] = {"appid": config.WEATHER_API_KEY, "units": "metric", "lang": "vi"}
        if lat is not None and lon is not None:
            params.update(lat=lat, lon=lon)
        else:
            params["q"] = location
        data = await self._get_json(session, "https://api.openweathermap.org/data/2.5/weather", params)
        if not data:
            return ""
        try:
            desc = data["weather"][0]["description"]
            temp = round(data["main"]["temp"])
            humidity = data["main"]["humidity"]
            return f"{desc}, {temp}°C, độ ẩm {humidity}%"
        except (KeyError, IndexError, TypeError) as e:
            logger.warning(f"Dữ liệu OpenWeatherMap không hợp lệ: {e}")
            return ""

    async def _fetch_met_no(self, session: aiohttp.ClientSession, lat: float, lon: float) -> str:
        data = await self._get_json(
            session,
            "https://api.met.no/weatherapi/locationforecast/2.0/compact",
            params={"lat": f"{lat:.4f}", "lon": f"{lon:.4f}"},
            headers={"User-Agent": MET_NO_USER_AGENT},
        )
        if not data:
            return ""
        try:
            first = data["properties"]["timeseries"][0]["data"]
            details = first["instant"]["details"]
            temp = round(details["air_temperature"])
            humidity = round(details["relative_humidity"])
            sym = first.get("next_1_hours", {}).get("summary", {}).get("symbol_code", "")
            if not sym:
                sym = first.get("next_6_hours", {}).get("summary", {}).get("symbol_code", "")
            return f"{_map_met_no_symbol(sym)}, {temp}°C, độ ẩm {humidity}%"
        except (KeyError, IndexError, TypeError, ValueError) as e:
            logger.warning(f"Dữ liệu MET Norway không hợp lệ: {e}")
            return ""

    async def _fetch_wttr_in(self, session: aiohttp.ClientSession, target: str) -> str:
        safe_target = quote(target.strip(), safe=",.")
        data = await self._get_json(
            session,
            f"https://wttr.in/{safe_target}",
            params={"format": "j1", "lang": "vi"},
            headers={"User-Agent": MET_NO_USER_AGENT},
        )
        if not data:
            return ""
        try:
            cur = data["current_condition"][0]
            temp = round(float(cur["temp_C"]))
            humidity = int(cur["humidity"])
            lang_vi = cur.get("lang_vi") or []
            desc = (lang_vi[0].get("value") if lang_vi else "") or (cur.get("weatherDesc") or [{}])[0].get("value", "không rõ")
            return f"{desc.strip().lower()}, {temp}°C, độ ẩm {humidity}%"
        except (KeyError, IndexError, TypeError, ValueError) as e:
            logger.warning(f"Dữ liệu wttr.in không hợp lệ: {e}")
            return ""

    async def _fetch_weather_single(
        self,
        session: aiohttp.ClientSession,
        location: str,
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        skip_open_meteo: bool = False,
    ) -> str:
        cache_key = f"{lat:.3f},{lon:.3f}" if (lat is not None and lon is not None) else strip_accents(location)

        # 1) OpenWeatherMap (nếu có key)
        res = await self._fetch_openweather(session, location, lat, lon)
        if res:
            self._set_cached_weather(cache_key, res)
            return res

        # 2) Open-Meteo (không cần key)
        if not skip_open_meteo:
            if lat is None or lon is None:
                city = location.split(",")[0].strip()
                geo = await self._get_json(
                    session,
                    "https://geocoding-api.open-meteo.com/v1/search",
                    {"name": city, "count": 1, "language": "vi"},
                )
                if geo and geo.get("results"):
                    lat, lon = geo["results"][0]["latitude"], geo["results"][0]["longitude"]
            if lat is not None and lon is not None:
                batch_res = await self._fetch_open_meteo_batch(session, [(location, lat, lon)])
                if batch_res and batch_res[0]:
                    self._set_cached_weather(cache_key, batch_res[0])
                    return batch_res[0]

        # 3) MET Norway (api.met.no — miễn phí, độ ổn định rất cao)
        if lat is not None and lon is not None:
            res = await self._fetch_met_no(session, lat, lon)
            if res:
                self._set_cached_weather(cache_key, res)
                return res

        # 4) wttr.in (dự phòng thứ 4 không cần key)
        wttr_target = f"{lat:.4f},{lon:.4f}" if (lat is not None and lon is not None) else location.split(",")[0].strip()
        if wttr_target:
            res = await self._fetch_wttr_in(session, wttr_target)
            if res:
                self._set_cached_weather(cache_key, res)
                return res

        # 5) Cache gần nhất (3 giờ) nếu toàn bộ API tạm thời lỗi
        cached = self._get_cached_weather(cache_key)
        if cached:
            return f"{cached} *(bản lưu gần nhất)*"
        return ""

    async def get_weather_text(self, location: str = "") -> str:
        """Lấy thông tin thời tiết dạng văn bản cho 1 địa điểm (dùng chung cho AIRI 3D / lệnh ngoài)."""
        raw_loc = (location or "").strip()
        norm_loc = strip_accents(raw_loc)
        lat: Optional[float] = None
        lon: Optional[float] = None
        if not raw_loc or any(k in norm_loc for k in ("sai gon", "tphcm", "tp hcm", "ho chi minh", "hcm")):
            raw_loc = "Ho Chi Minh City,VN"
            lat, lon = 10.7769, 106.7009
        elif "ha noi" in norm_loc or norm_loc == "hanoi":
            raw_loc = "Hanoi,VN"
            lat, lon = 21.0285, 105.8542
        elif "da nang" in norm_loc:
            raw_loc = "Da Nang,VN"
            lat, lon = 16.0544, 108.2022

        async with aiohttp.ClientSession() as session:
            return await self._fetch_weather_single(session, raw_loc, lat=lat, lon=lon)

    async def fetch_weather_batch(self, locations: list[tuple[str, float, float]]) -> list[str]:
        """Lấy thời tiết hàng loạt qua 1 request Open-Meteo chung, tự fallback sang các nguồn khác nếu thiếu."""
        if not locations:
            return []
        async with aiohttp.ClientSession() as session:
            results = await self._fetch_open_meteo_batch(session, locations)
            final_results: list[str] = []
            for (name, lat, lon), item in zip(locations, results):
                cache_key = f"{lat:.3f},{lon:.3f}"
                if item:
                    self._set_cached_weather(cache_key, item)
                    final_results.append(item)
                else:
                    fallback = await self._fetch_weather_single(session, name, lat=lat, lon=lon, skip_open_meteo=True)
                    final_results.append(fallback)
            return final_results

    async def fetch_weather(self, location: str, lat: Optional[float] = None, lon: Optional[float] = None) -> str:
        """Lấy thời tiết hiện tại với chuỗi dự phòng: OpenWeatherMap -> Open-Meteo -> MET Norway -> wttr.in -> cache."""
        if not location and (lat is None or lon is None):
            return ""
        async with aiohttp.ClientSession() as session:
            return await self._fetch_weather_single(session, location, lat=lat, lon=lon)

    async def _process_single_schedule(self, schedule: dict) -> dict[str, Any]:
        guild_id = schedule['guild_id']
        channel_id = schedule['channel_id']
        user_prompt = schedule['prompt']
        location = schedule.get('weather_location', '')
        time_str = normalize_schedule_time(str(schedule.get('time_str') or "")) or str(schedule.get('time_str') or "")

        guild = self.bot.get_guild(int(guild_id))
        if not guild:
            logger.warning(f"[Schedule #{schedule.get('id')}] Không tìm thấy server ID {guild_id}.")
            return {"ok": False, "guild": str(guild_id), "channel": str(channel_id), "error": "Không tìm thấy máy chủ."}

        channel = guild.get_channel(int(channel_id))
        if not isinstance(channel, discord.TextChannel):
            logger.warning(f"[Schedule #{schedule.get('id')}] Không tìm thấy kênh văn bản ID {channel_id} trong {guild.name}.")
            return {"ok": False, "guild": guild.name, "channel": str(channel_id), "error": "Kênh thông báo không còn tồn tại."}

        perms = channel.permissions_for(guild.me)
        if not perms.send_messages:
            logger.warning(f"[Schedule #{schedule.get('id')}] Thiếu quyền gửi tin tại #{channel.name} ({guild.name}).")
            return {"ok": False, "guild": guild.name, "channel": f"#{channel.name}", "error": "Bot thiếu quyền Send Messages."}

        weather_info = ""
        if location:
            weather = await self.fetch_weather(location)
            weather_info = f"\n\n🌤️ **Thời tiết tại {location}:** {weather or NO_WEATHER_TEXT}"

        embed = discord.Embed(
            title=f"⏰ Thông Báo Lịch Trình ({time_str})",
            description=f"{user_prompt}{weather_info}",
            color=0x8ACBEB,
        )
        embed.set_footer(text="Quản lý lịch trình tại Web Dashboard • Kamisato Ayaka")
        try:
            await channel.send(embed=embed)
            logger.info(f"[Schedule #{schedule.get('id')}] Đã gửi nhắc nhở lúc {time_str} tới #{channel.name} ({guild.name}).")
            return {"ok": True, "guild": guild.name, "channel": f"#{channel.name}", "error": ""}
        except Exception as inner_e:
            logger.error(f"Lỗi gửi tin nhắn schedule: {inner_e}")
            return {"ok": False, "guild": guild.name, "channel": f"#{channel.name}", "error": str(inner_e)}

    @commands.command(name="testalarm")
    @commands.is_owner()
    async def test_alarm(self, ctx: commands.Context, mode: str = "10pm"):
        """[Chỉ chủ bot] Gửi thử bản tin cố định 06:00 hoặc 22:00 vào kênh bản tin."""
        date_str = datetime.datetime.now(VN_TZ).strftime("%d/%m/%Y")
        mode_key = (mode or "10pm").strip().lower()
        summary: list[str] = []

        if mode_key in ("6am", "06:00", "morning", "all"):
            res_6am = await self._run_6am_greeting(date_str)
            for item in res_6am:
                status = f"✅ {item['channel']}" if item["ok"] else f"❌ {item['error']}"
                summary.append(f"• **06:00 ({item['guild']}):** {status}")

        if mode_key in ("10pm", "22:00", "night", "sleep", "all"):
            res_10pm = await self._run_10pm_goodnight(date_str)
            for item in res_10pm:
                status = f"✅ {item['channel']}" if item["ok"] else f"❌ {item['error']}"
                summary.append(f"• **22:00 ({item['guild']}):** {status}")

        if not summary:
            await ctx.reply("⏰ Cách dùng: `!testalarm 6am`, `!testalarm 10pm`, hoặc `!testalarm all`")
            return

        await ctx.reply("🔔 **Kết quả gửi thử báo thức vào kênh bản tin:**\n" + "\n".join(summary))

    @test_alarm.error
    async def test_alarm_error(self, ctx: commands.Context, error: commands.CommandError):
        if isinstance(error, commands.NotOwner):
            await ctx.reply("🌸 Lệnh `!testalarm` chỉ dành riêng cho chủ sở hữu bot thôi cậu nhé!")

    async def _is_sys_owner(self, ctx: commands.Context) -> bool:
        from core.airi_actions import is_unified_owner

        if is_unified_owner(str(ctx.author.id), self.bot, ctx.guild) or await self.bot.is_owner(ctx.author):
            return True
        await ctx.reply("🌸 Lệnh này chỉ dành riêng cho **👑 Chủ Phòng Trà** thôi cậu nhé!")
        return False

    @commands.command(name="newyear2027", aliases=["nammoi2027", "happynewyear"])
    async def new_year_2027_status(self, ctx: commands.Context, mode: str = ""):
        """[Chỉ Chủ Phòng Trà] Kiểm tra đếm ngược, trạng thái hoặc xem trước (`preview`) Quà Chúc Mừng Năm Mới 2027."""
        if not await self._is_sys_owner(ctx):
            return
        human_ids, _ = self._collect_human_recipient_ids()
        if (mode or "").strip().lower() in ("preview", "xemtruoc", "test"):
            await ctx.reply(
                content="👀 *(Bản xem trước — chưa phát Nguyên Thạch và chưa khóa sự kiện)*",
                embed=self._build_new_year_2027_embed(len(human_ids)),
            )
            return

        now = datetime.datetime.now(VN_TZ)
        status = await db_manager.get_event_reward_status(NEW_YEAR_2027_EVENT_KEY)
        if status:
            state_txt = f"✅ **Đã phát thành công** cho **{int(status.get('recipient_count') or 0)}** thành viên (`+{int(status.get('amount') or NEW_YEAR_2027_AMOUNT):,} 💎/người`)."
        elif now < NEW_YEAR_2027_START:
            remain = max(0, int((NEW_YEAR_2027_START - now).total_seconds()))
            hh, rem = divmod(remain, 3600)
            mm, ss = divmod(rem, 60)
            state_txt = f"⏳ **Đang chờ đến `00:00 01/01/2027`** (còn **{hh}g {mm}p {ss}s**)."
        else:
            state_txt = "⚡ **Đã đến giờ phát quà** — hệ thống sẽ tự xử lý trong vòng 20 giây."

        targets = [f"#{ch.name} ({g.name})" for g in self.bot.guilds if (ch := find_news_channel(g))]
        embed = discord.Embed(
            title="🎆 Trạng Thái Quà Chúc Mừng Năm Mới 2027",
            description=(
                f"**Giờ bot hiện tại (UTC+7):** `{now.strftime('%H:%M:%S %d/%m/%Y')}`\n"
                f"**Phần thưởng:** **`+{NEW_YEAR_2027_AMOUNT:,} 💎 Nguyên Thạch`** *(100 lượt gacha)*\n"
                f"**Trạng thái:** {state_txt}\n"
                f"**Thành viên trong server (không tính bot):** **{len(human_ids)}** *(+ toàn bộ user đã có trong DB)*\n"
                f"**Kênh thông báo:** {', '.join(targets) if targets else 'Chưa tìm thấy kênh bản tin'}\n"
                "• *Gõ `!newyear2027 preview` để xem trước thiệp chúc mừng năm mới!*"
            ),
            color=0xF2C666,
        )
        embed.set_footer(text="Khóa chống phát trùng: event_rewards (PostgreSQL RLS)")
        await ctx.reply(embed=embed)

    @commands.command(name="grantall", aliases=["phatqua", "tangtatca"])
    async def grant_all_members(self, ctx: commands.Context, amount: int = 0, *, reason: str = "Quà từ Chủ Phòng Trà"):
        """[Chỉ Chủ Phòng Trà] Phát Nguyên Thạch thủ công cho toàn bộ thành viên (không tính bot) trong server."""
        if not await self._is_sys_owner(ctx):
            return
        if not ctx.guild:
            await ctx.reply("🌸 Lệnh này chỉ dùng trong máy chủ Discord thôi cậu nhé!")
            return
        if amount < 1 or amount > 100000:
            await ctx.reply("💎 Cách dùng: `!grantall <1–100000> [lý do]` (vd: `!grantall 1600 Mừng năm mới`).")
            return
        recipients = sorted({str(m.id) for m in getattr(ctx.guild, "members", []) if not getattr(m, "bot", False)})
        if not recipients:
            await ctx.reply("⚠️ Không tìm thấy thành viên nào để phát quà.")
            return
        granted = await db_manager.grant_primogems_bulk(recipients, amount)
        embed = discord.Embed(
            title="🎁 Phát Nguyên Thạch Toàn Server Thành Công!",
            description=(
                f"Đã cộng **`+{amount:,} 💎 Nguyên Thạch`** cho **{granted}** thành viên *(không tính bot)*.\n"
                f"**Lý do:** {reason.strip()[:120]}"
            ),
            color=0x7ED6A8,
        )
        await ctx.reply(embed=embed)

    @daily_greeting.before_loop
    async def before_daily_greeting(self):
        await self.bot.wait_until_ready()

    @commands.command(name="sysinfo", aliases=["hardware", "status"])
    async def sysinfo(self, ctx):
        """Báo cáo trạng thái phần cứng của máy chủ Host"""
        async with ctx.typing():
            # Chạy psutil.cpu_percent(interval=1) ở thread pool để tránh chặn event loop
            loop = asyncio.get_running_loop()
            cpu_usage = await loop.run_in_executor(None, psutil.cpu_percent, 1)
            cpu_count = psutil.cpu_count(logical=True)
            
            # RAM
            ram = psutil.virtual_memory()
            ram_total = round(ram.total / (1024**3), 2)
            ram_used = round(ram.used / (1024**3), 2)
            ram_percent = ram.percent
            
            # Disk
            # Trên Windows, ổ C: thường là ổ chính. psutil.disk_usage('/') sẽ quét ổ đĩa root.
            disk = psutil.disk_usage('/')
            disk_total = round(disk.total / (1024**3), 2)
            disk_used = round(disk.used / (1024**3), 2)
            disk_percent = disk.percent
            
            # OS
            os_name = platform.system()
            os_release = platform.release()
            
            # Khắc phục lỗi Python nhận diện nhầm Windows 11 thành Windows 10
            if os_name == "Windows" and os_release == "10":
                import sys
                if hasattr(sys, 'getwindowsversion') and sys.getwindowsversion().build >= 22000:
                    os_release = "11"
                    
            os_info = f"{os_name} {os_release}"
            
            # Tạo Embed
            embed = discord.Embed(title="⚙️ Trạng Thái Máy Chủ (System Monitor)", color=discord.Color.blue())
            
            if self.bot.user.avatar:
                embed.set_thumbnail(url=self.bot.user.avatar.url)
            
            embed.add_field(name="💻 CPU", value=f"Sử dụng: **{cpu_usage}%**\nSố luồng: **{cpu_count} Threads**", inline=True)
            embed.add_field(name="🧠 RAM", value=f"Sử dụng: **{ram_used}GB / {ram_total}GB**\nTỉ lệ: **{ram_percent}%**", inline=True)
            embed.add_field(name="💽 Ổ Cứng", value=f"Sử dụng: **{disk_used}GB / {disk_total}GB**\nTỉ lệ: **{disk_percent}%**", inline=True)
            embed.add_field(name="🖥️ Hệ Điều Hành", value=f"**{os_info}**", inline=False)
            
            await ctx.send(embed=embed)


class HelpSelect(discord.ui.Select):
    def __init__(self, bot):
        self.bot = bot
        options = [
            discord.SelectOption(label="Dịch Vụ Server", description="Bình chọn, nhắc hẹn, phòng thoại tự động", emoji="🛠️", value="server"),
            discord.SelectOption(label="Âm Nhạc", description="Lệnh liên quan đến trình phát nhạc", emoji="🎵", value="music"),
            discord.SelectOption(label="Gacha & Minigame", description="Cầu nguyện đa vũ trụ & trò chơi", emoji="🌠", value="gacha"),
            discord.SelectOption(label="Cấp Độ & Bảng Xếp Hạng", description="Kinh nghiệm (EXP) & Điểm danh", emoji="🏆", value="level"),
            discord.SelectOption(label="Game & Xử Lý Ảnh", description="HoyoLab, giftcode, reset game & bộ lọc ảnh", emoji="🎮", value="tools"),
            discord.SelectOption(label="Hệ Thống", description="Các lệnh về máy chủ và bot", emoji="⚙️", value="sys")
        ]
        super().__init__(placeholder="Chọn danh mục cần hướng dẫn...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        embed = discord.Embed(color=0xFFB6C1)
        
        if self.values[0] == "server":
            embed.title = "🛠️ Dịch Vụ & Tiện Ích Server"
            embed.description = (
                "• `!poll Câu hỏi | A | B` (`!binhchon`): Bình chọn bằng nút bấm (tối đa 5 lựa chọn).\n"
                "• `!remind <thời_gian> <nội_dung>` (`!nhac`): Đặt nhắc hẹn cá nhân (`15m`, `2h`, `1d`).\n"
                "• `!reminders` / `!delremind <id>`: Xem hoặc hủy lời nhắc của bạn.\n"
                "• `!rolesetup [all|staff|game|clone]`: Thiết lập bộ **8 Role cốt lõi** (4 Role Game nhận Giftcode).\n"
                "• `!roleperms` / `!syncnicks`: Áp bộ phân quyền chuẩn (`@everyone`, Quản Lý, Game, Clone) & gắn icon thành tựu kế bên tên.\n"
                "• `!rolepanel` / `!rolestatus` / `!rolecleanup`: Bảng nút Role Game, xem trạng thái & xóa 4 Role level cũ.\n"
                "• `!setmanager @user` / `!setclone @user`: Gắn Quản Lý Phòng Trà (chỉ Chủ) hoặc nhãn Clone.\n"
                "• `!channelsetup` / `!voicesetup [clean]`: Khóa kênh thông báo & chia 3 phòng game HoYoverse + Minecraft.\n"
                "• `!tempvoice setup` (`off`, `status`): Tạo kênh Hub tự mở phòng thoại riêng (`!vname`, `!vlimit`, `!vlock`, `!vunlock`).\n"
                "• `@Kamisato Ayaka <câu hỏi>`: Hỏi hướng dẫn Server & kiến thức game HoYoverse (nhân vật, reset, nhựa, pity)."
            )
        elif self.values[0] == "music":
            embed.title = "🎵 Trợ Giúp Âm Nhạc"
            embed.description = (
                "• `!join` (`!j`): Mời Ayaka vào kênh thoại.\n"
                "• `!play <tên bài/link>` (`!p`): Tìm và phát nhạc (YouTube / link YouTube Music / SoundCloud).\n"
                "• `!ytm <tên bài/link>` (`!ytmusic`, `!ym`): Tìm bản nhạc chính thức trên YouTube Music.\n"
                "• `!pause` / `!resume`: Tạm dừng hoặc phát tiếp.\n"
                "• `!skip` (`!s`): Bỏ qua bài hiện tại.\n"
                "• `!stop` (`!leave`, `!disconnect`): Dừng phát và rời kênh thoại.\n"
                "• `!lyrics` (`!loibaihat`): Tìm lời bài hát đang phát.\n"
                "*(Cậu cũng có thể dùng trực tiếp các nút bấm trên giao diện Trình Phát Nhạc nhé!)*"
            )
        elif self.values[0] == "gacha":
            embed.title = "🌠 Gacha & Minigame"
            embed.description = (
                "• `!gacha [1|10]` (`!quay`, `!roll`): Cầu nguyện nhân vật đa vũ trụ (Genshin, HSR, ZZZ).\n"
                "• `!wheel <cược>` (`!vongquay`, `!spin`): Vòng quay may mắn kèm GIF động (tối đa x5).\n"
                "• `!caro [@bạn] [cược]` (`!xo`): Cờ Caro 5×5 đấu với bạn bè hoặc AI Ayaka.\n"
                "• `!coinflip <cược> [sấp/ngửa]` (`!cf`): Tung đồng xu cược Nguyên Thạch.\n"
                "• `!rps <cược>` (`!oantuti`): Oẳn tù tì cùng Ayaka.\n"
                "• `!trivia` (`!dovui`): Đố vui kiến thức HoYoverse nhận 50 💎.\n"
                f"• **Bộ sưu tập trên Web:** [{config.WEB_BASE_URL.split('://')[-1]}]({config.WEB_BASE_URL})"
            )
        elif self.values[0] == "level":
            embed.title = "🏆 Cấp Độ, Kinh Tế & Cửa Hàng"
            embed.description = (
                "• Tương tác (nhắn tin) trong server sẽ giúp cậu nhận được EXP (tối đa **Lv.10 👑**).\n"
                "• `!rank [@user]` (`!level`, `!capdo`): Xem Thẻ Cấp Độ kèm nền, thú cưng & thành tựu.\n"
                "• `!myrole` (`!thanhtuu`): Xem thành tựu Level & danh hiệu cá nhân hiện tại.\n"
                "• `!nickbadge [icon|full|off]`: Bật/tắt icon thành tựu (`🌱/⚔️/🌸/👑`) gắn ngay kế bên tên Discord.\n"
                "• `!title <tên> [#màu]` (`!danhhieu`): Tự do đổi Danh Hiệu riêng (miễn phí ở Lv.10 👑, hoặc 1 vé `title_ticket` / 1.600 💎).\n"
                "• `!daily` (`!diemdanh`): Điểm danh hằng ngày nhận **160 💎** (+thưởng thú cưng) & duy trì chuỗi.\n"
                "• `!monthly` (`!thang`): Nhận quà hằng tháng + 1600 💎.\n"
                "• `!give @bạn <số_lượng>` (`!tang`): Tặng Nguyên Thạch (tối đa 500 💎/tháng/người).\n"
                "• `!shop` (`!cuahang`), `!buy <mã>`, `!bag`, `!equip <mã>`: Mua & đổi nền thẻ, thú cưng, buff.\n"
                f"• **Bảng Xếp Hạng:** [{config.WEB_BASE_URL.split('://')[-1]}/#leaderboard]({config.WEB_BASE_URL}/#leaderboard)"
            )
        elif self.values[0] == "tools":
            embed.title = "🎮 Game HoYoverse & Xử Lý Ảnh"
            embed.description = (
                "• `!gs <UID>` / `!hsr <UID>` / `!zzz <UID>`: Tra cứu hồ sơ HoYoLAB.\n"
                "• `!giftcode [gs|hsr|zzz]` (`!code`): Xem Giftcode còn hạn kèm link đổi nhanh.\n"
                "• `!hoyoreset` (`!resetgame`): Đồng hồ đếm ngược Reset Ngày / Tuần / Tháng (Asia).\n"
                "• `!filter <blur|contour|emboss|bw>` (`!boloc`): Áp dụng bộ lọc cho ảnh đính kèm."
            )
        elif self.values[0] == "sys":
            embed.title = "⚙️ Lệnh Hệ Thống"
            embed.description = (
                "• `!ping`: Xem độ trễ kết nối.\n"
                "• `!sysinfo`, `!hardware`, `!status`: Trạng thái máy chủ Host.\n"
                "• `!newyear2027 [preview]` / `!grantall <số> [lý do]` *(Chủ)*: Xem đếm ngược/thiệp Chúc Mừng Năm Mới 2027 & phát quà toàn server.\n"
                "• `!help` (`!trogiup`, `!h`): Hiển thị bảng hướng dẫn này."
            )
            
        await interaction.response.edit_message(embed=embed, view=self.view)

class HelpView(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=120)
        self.add_item(HelpSelect(bot))

class HelpCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="help", aliases=["trogiup", "h"])
    async def help_command(self, ctx: commands.Context):
        """Bảng hướng dẫn tương tác toàn diện."""
        embed = discord.Embed(
            title="🌸 Sách Hướng Dẫn Hiệp Hội Yashiro",
            description="Xin chào, tớ là Kamisato Ayaka! Cậu cần tớ hướng dẫn về tính năng nào? Hãy chọn trong menu bên dưới nhé. 🍵",
            color=0xFFB6C1
        )
        if self.bot.user.avatar:
            embed.set_thumbnail(url=self.bot.user.avatar.url)
            
        await ctx.reply(embed=embed, view=HelpView(self.bot))

async def setup(bot):
    await bot.add_cog(SysCog(bot))
    await bot.add_cog(HelpCog(bot))
