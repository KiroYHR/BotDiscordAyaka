import discord
from discord.ext import commands, tasks
import asyncio
import datetime
import logging
import platform
import unicodedata
from typing import Any, Optional

import aiohttp
import discord
from discord.ext import commands, tasks
import psutil

from core import config
from core.concierge import strip_accents
from data.database import db_manager, normalize_schedule_time

logger = logging.getLogger("SysCog")
VN_TZ = datetime.timezone(datetime.timedelta(hours=7))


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

class SysCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._last_checked_key = ""
        self.daily_greeting.start()
        
    def cog_unload(self):
        self.daily_greeting.cancel()

    @tasks.loop(seconds=20)
    async def daily_greeting(self):
        try:
            now = datetime.datetime.now(VN_TZ)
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
        results = await asyncio.gather(*[
            self.fetch_weather(name, lat=lat, lon=lon) for name, lat, lon in HCM_LOCATIONS
        ])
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

    async def _get_json(self, session: aiohttp.ClientSession, url: str, params: Optional[dict[str, Any]] = None, retries: int = 2):
        """GET JSON có timeout + thử lại, trả về None nếu thất bại."""
        for attempt in range(retries):
            try:
                async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    if resp.status == 200:
                        return await resp.json()
                    logger.warning(f"Weather API {url} trả về HTTP {resp.status} (lần {attempt + 1})")
            except Exception as e:
                logger.warning(f"Weather API {url} lỗi (lần {attempt + 1}): {e}")
            await asyncio.sleep(1)
        return None

    async def fetch_weather(self, location: str, lat: Optional[float] = None, lon: Optional[float] = None) -> str:
        """Lấy thời tiết hiện tại. Ưu tiên OpenWeatherMap, dự phòng Open-Meteo (không cần key). Trả "" nếu thất bại."""
        if not location and (lat is None or lon is None):
            return ""
        async with aiohttp.ClientSession() as session:
            # 1) OpenWeatherMap
            if config.WEATHER_API_KEY:
                params = {"appid": config.WEATHER_API_KEY, "units": "metric", "lang": "vi"}
                if lat is not None and lon is not None:
                    params.update(lat=lat, lon=lon)
                else:
                    params["q"] = location
                data = await self._get_json(session, "https://api.openweathermap.org/data/2.5/weather", params)
                if data:
                    try:
                        desc = data['weather'][0]['description']
                        temp = round(data['main']['temp'])
                        humidity = data['main']['humidity']
                        return f"{desc}, {temp}°C, độ ẩm {humidity}%"
                    except (KeyError, IndexError, TypeError) as e:
                        logger.warning(f"Dữ liệu OpenWeatherMap không hợp lệ: {e}")

            # 2) Open-Meteo (dự phòng) - cần toạ độ, nếu chỉ có tên thì geocode trước
            if lat is None or lon is None:
                city = location.split(",")[0].strip()
                geo = await self._get_json(session, "https://geocoding-api.open-meteo.com/v1/search",
                                           {"name": city, "count": 1, "language": "vi"})
                if not geo or not geo.get("results"):
                    return ""
                lat, lon = geo["results"][0]["latitude"], geo["results"][0]["longitude"]
            data = await self._get_json(session, "https://api.open-meteo.com/v1/forecast", {
                "latitude": lat, "longitude": lon,
                "current": "temperature_2m,relative_humidity_2m,weather_code",
                "timezone": "Asia/Ho_Chi_Minh",
            })
            if data and "current" in data:
                cur = data["current"]
                desc = WMO_CODES_VI.get(cur.get("weather_code"), "không rõ")
                return f"{desc}, {round(cur['temperature_2m'])}°C, độ ẩm {cur['relative_humidity_2m']}%"
        return ""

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
                "• `!tempvoice setup` (`off`, `status`): Tạo kênh Hub tự mở phòng thoại riêng.\n"
                "• `!vname`, `!vlimit`, `!vlock`, `!vunlock`: Chủ phòng thoại tự đổi tên, giới hạn & khóa phòng.\n"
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
                "• Tương tác (nhắn tin) trong server sẽ giúp cậu nhận được EXP.\n"
                "• `!rank [@user]` (`!level`, `!capdo`): Xem Thẻ Cấp Độ kèm nền & thú cưng.\n"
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
