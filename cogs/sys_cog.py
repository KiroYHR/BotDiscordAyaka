import discord
from discord.ext import commands, tasks
import psutil
import platform
import datetime
import logging
import asyncio
from typing import Any, Optional
import aiohttp
from core import config
from data.database import db_manager

logger = logging.getLogger("SysCog")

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

    @tasks.loop(minutes=1)
    async def daily_greeting(self):
        try:
            # Lấy giờ hiện tại (Việt Nam UTC+7)
            now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7)))
            current_time_str = now.strftime("%H:%M")
            current_date_str = now.strftime("%d/%m/%Y")

            key = f"{current_date_str} {current_time_str}"
            if key == self._last_checked_key:
                return
            self._last_checked_key = key
            
            # Lấy tất cả lịch trình
            schedules = await db_manager.get_schedules()
            
            for schedule in schedules:
                if schedule['time_str'] == current_time_str:
                    # Kích hoạt chạy nhắc nhở tùy chỉnh
                    asyncio.create_task(self._process_single_schedule(schedule))
                    
            # --- Báo thức Cố định 6h sáng (Ngày tháng & Thời tiết mặc định) ---
            if current_time_str == "06:00":
                asyncio.create_task(self._run_6am_greeting(current_date_str))
        except Exception as e:
            logger.error(f"Lỗi trong vòng lặp daily_greeting: {e}")
                
    async def _run_6am_greeting(self, date_str: str):
        from core.ai_brain import client
        
        # Lấy thời tiết TP.HCM và các khu vực lân cận (dùng toạ độ cho chính xác, không phụ thuộc tên)
        results = await asyncio.gather(*[
            self.fetch_weather(name, lat=lat, lon=lon) for name, lat, lon in HCM_LOCATIONS
        ])
        weather_info = "\n".join(
            f"{name}: {res or NO_WEATHER_TEXT}" for (name, _, _), res in zip(HCM_LOCATIONS, results)
        )
        
        full_prompt = (
            f"Hôm nay là ngày {date_str}, bây giờ là 06:00 sáng.\n"
            f"Dưới góc độ nhân vật Kamisato Ayaka (Genshin Impact), hãy viết một lời chào buổi sáng thật dễ thương, "
            f"kèm theo thông tin ngày tháng hiện tại để gửi đến các 'Nhà Lữ Hành' trong hiệp hội Yashiro.\n"
            f"Thông tin thời tiết thực tế cho ĐÚNG NGÀY {date_str} tại khu vực TP.HCM như sau:\n{weather_info}\n"
            f"(Hãy khéo léo lồng ghép dự báo thời tiết của TP.HCM và một vài quận tiêu biểu vào lời chào. Bắt buộc phải thông báo đúng ngày {date_str}. Giữ tin nhắn ngắn gọn tầm 4-5 câu)."
        )
        
        message_text = None
        if client:
            try:
                loop = asyncio.get_running_loop()
                response = await loop.run_in_executor(
                    None, 
                    lambda: client.models.generate_content(model=config.GEMINI_MODEL_NAME, contents=full_prompt)
                )
                message_text = (response.text or "").strip() or None
            except Exception as e:
                logger.error(f"Lỗi AI 6am greeting: {e}")
        if not message_text:
            message_text = f"🌸 Chào buổi sáng mọi người! Hôm nay là ngày {date_str}, chúc các Nhà Lữ Hành một ngày mới an lành và tràn đầy năng lượng nhé!\n\n**Dự báo thời tiết nhanh:**\n{weather_info}"
            
        # Tìm kênh bản-tin-hiệp-hội-yashiro ở tất cả các server
        for guild in self.bot.guilds:
            target_channel = discord.utils.get(guild.text_channels, name="bản-tin-hiệp-hội-yashiro")
            if target_channel:
                try:
                    await target_channel.send(message_text)
                except Exception:
                    pass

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

    async def _process_single_schedule(self, schedule: dict):
        from core.ai_brain import client
        if not client:
            return
            
        guild_id = schedule['guild_id']
        channel_id = schedule['channel_id']
        user_prompt = schedule['prompt']
        location = schedule.get('weather_location', '')
        time_str = schedule['time_str']
        
        guild = self.bot.get_guild(int(guild_id))
        if not guild: return
        channel = guild.get_channel(int(channel_id))
        if not channel: return
        
        weather_info = ""
        if location:
            weather = await self.fetch_weather(location)
            weather_info = f"(Thời tiết hiện tại ở {location}: {weather or NO_WEATHER_TEXT})"
        
        # Xây dựng prompt dành riêng cho nhắc nhở
        full_prompt = (
            f"Dưới góc độ nhân vật Kamisato Ayaka (Genshin Impact), hãy nhắc nhở Nhà Lữ Hành một cách dễ thương và tự nhiên nhất về việc sau:\n"
            f"Lời nhắc: {user_prompt}\n"
            f"{weather_info}\n"
            f"(Nếu có thông tin thời tiết, hãy khéo léo lồng ghép vào. Giữ tin nhắn nhắc nhở ngắn gọn tầm 3-4 câu)."
        )
        
        try:
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(
                None, 
                lambda: client.models.generate_content(model=config.GEMINI_MODEL_NAME, contents=full_prompt)
            )
            message_text = response.text
            await channel.send(message_text)
        except Exception as e:
            logger.error(f"Lỗi AI schedule: {e}")
            fallback_msg = f"⏰ **Ayaka xin thông báo:** Đã đến giờ hẹn `{time_str}` của cậu rồi nhé!\n*(Lời nhắc: {user_prompt})*\n\n*(Xin lỗi cậu, kết nối tâm thức với máy chủ AI đang bị gián đoạn nên tớ chỉ có thể nhắc nhở đơn giản thế này thôi 🌸)*"
            try:
                await channel.send(fallback_msg)
            except Exception as inner_e:
                logger.error(f"Lỗi gửi tin nhắn fallback: {inner_e}")

    @daily_greeting.before_loop
    async def before_daily_greeting(self):
        await self.bot.wait_until_ready()

    @commands.command(name="testgreeting")
    async def testgreeting(self, ctx):
        """Lệnh ẩn để test thử tính năng báo thức"""
        await ctx.send("⏳ Tính năng test thủ công đã được vô hiệu hóa. Báo thức giờ chạy bằng hệ thống Lập lịch qua Web Dashboard!")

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
            discord.SelectOption(label="Trợ Giúp Cơ Bản", description="Cách giao tiếp với Ayaka", emoji="🌸", value="basic"),
            discord.SelectOption(label="Âm Nhạc", description="Lệnh liên quan đến trình phát nhạc", emoji="🎵", value="music"),
            discord.SelectOption(label="Gacha & Minigame", description="Cầu nguyện đa vũ trụ & trò chơi", emoji="🌠", value="gacha"),
            discord.SelectOption(label="Cấp Độ & Bảng Xếp Hạng", description="Kinh nghiệm (EXP) & Điểm danh", emoji="🏆", value="level"),
            discord.SelectOption(label="Game & Tiện Ích AI", description="Tra cứu HoyoLab, đọc PDF, chỉnh ảnh", emoji="🎮", value="tools"),
            discord.SelectOption(label="Hệ Thống", description="Các lệnh về máy chủ và bot", emoji="⚙️", value="sys")
        ]
        super().__init__(placeholder="Chọn danh mục cần hướng dẫn...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        embed = discord.Embed(color=0xFFB6C1)
        
        if self.values[0] == "basic":
            embed.title = "🌸 Trợ Giúp Cơ Bản"
            embed.description = (
                "• **Trò chuyện:** Gõ `@Kamisato Ayaka <nội dung>` hoặc *Reply* tin nhắn của tớ.\n"
                "• **Tin nhắn riêng (DM):** Nhắn trực tiếp, tớ sẽ trả lời mọi lúc.\n"
                "• `!reset` hoặc `!clear`: Xóa trí nhớ cuộc hội thoại hiện tại.\n"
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
                "• `!daily` (`!diemdanh`): Điểm danh hằng ngày nhận Hảo Cảm + 160 💎.\n"
                "• `!monthly` (`!thang`): Nhận quà hằng tháng + 1600 💎.\n"
                "• `!give @bạn <số_lượng>` (`!tang`): Tặng Nguyên Thạch (tối đa 500 💎/tháng/người).\n"
                "• `!shop` (`!cuahang`), `!buy <mã>`, `!bag`, `!equip <mã>`: Mua & đổi nền thẻ, thú cưng, buff.\n"
                f"• **Bảng Xếp Hạng:** [{config.WEB_BASE_URL.split('://')[-1]}/#leaderboard]({config.WEB_BASE_URL}/#leaderboard)"
            )
        elif self.values[0] == "tools":
            embed.title = "🎮 Game & Tiện Ích AI"
            embed.description = (
                "• `!gs <UID>` / `!hsr <UID>` / `!zzz <UID>`: Tra cứu hồ sơ HoyoLab.\n"
                "• `!askpdf [câu hỏi]` (`!doc`, `!hoitailieu`): Đọc và phân tích tài liệu đính kèm.\n"
                "• `!summary [số tin]` (`!tomtat`, `!hongbien`): Tóm tắt cuộc trò chuyện trong kênh.\n"
                "• `!filter <blur|contour|emboss|bw>` (`!boloc`): Áp dụng bộ lọc cho ảnh đính kèm."
            )
        elif self.values[0] == "sys":
            embed.title = "⚙️ Lệnh Hệ Thống"
            embed.description = (
                "• `!ping`: Xem độ trễ kết nối.\n"
                "• `!sysinfo`, `!hardware`, `!status`: Trạng thái máy chủ Host.\n"
                "• `!help` (`!trogiup`, `!h`): Hiển thị bảng hướng dẫn này.\n"
                "• `!testwelcome` *(Quản trị viên)*: Xem trước thiệp chào mừng."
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
