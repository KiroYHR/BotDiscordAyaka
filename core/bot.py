import io
import logging
import sys
import discord
from discord.ext import commands
from core import config
from web.web_dashboard import start_web_server

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("AyakaBot")

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

@bot.event
async def setup_hook():
    # Khởi tạo database trước tiên
    from data.database import db_manager
    await db_manager.init_db()
    # Gắn database vào bot để các cog (gacha, minigame, welcome) dùng qua self.bot.db
    bot.db = db_manager
    
    initial_extensions = [
        'music_cog',
        'sys_cog',
        'server_cog',
        'game_cog',
        'image_cog',
        'level_cog',
        'gacha_cog',
        'welcome_cog',
        'minigame_cog'
    ]
    for extension in initial_extensions:
        try:
            await bot.load_extension(f"cogs.{extension}")
            logger.info(f"Đã tải module cogs.{extension} thành công!")
        except Exception as e:
            logger.error(f"Lỗi khi tải module cogs.{extension}: {e}")

@bot.event
async def on_ready():
    """Kích hoạt khi bot kết nối thành công đến Discord."""
    logger.info("=" * 50)
    logger.info(f"🌸 Kamisato Ayaka đã thức giấc! Đăng nhập với tên: {bot.user} (ID: {bot.user.id})")
    logger.info(f"🌸 Đang có mặt tại {len(bot.guilds)} máy chủ:")
    for guild in bot.guilds:
        logger.info(f"   - {guild.name} (ID: {guild.id})")
    logger.info("=" * 50)

    activity = discord.Activity(
        type=discord.ActivityType.listening,
        name="tiếng tuyết rơi & gió Inazuma 🌸❄️"
    )
    await bot.change_presence(status=discord.Status.online, activity=activity)

    # Khởi động Web Dashboard Server duy nhất một lần (tránh lỗi port khi reconnect)
    if not getattr(bot, "_web_server_started", False):
        bot._web_server_started = True
        bot.loop.create_task(start_web_server(bot, port=928))

CONCIERGE_TOPICS = (
    (
        ("nhạc", "music", "play", "ytm", "hát", "bài", "lyrics", "voice", "âm"),
        "🎵 Âm Nhạc & Kênh Thoại",
        (
            "• `!play <tên/link>` (`!p`): Phát nhạc từ YouTube / SoundCloud.\n"
            "• `!ytm <tên/link>`: Tìm bản audio chính thức trên **YouTube Music** (Opus chất lượng cao).\n"
            "• `!pause`, `!resume`, `!skip`, `!stop`, `!lyrics`: Điều khiển phát & lời bài hát.\n"
            "• `!tempvoice setup` / `!vname`, `!vlimit`, `!vlock`: Tạo phòng thoại tạm tự động."
        ),
    ),
    (
        ("gacha", "quay", "roll", "nhân vật", "pity", "thẻ"),
        "🌠 Gacha Đa Vũ Trụ HoYoverse",
        (
            "• `!gacha 1` hoặc `!gacha 10`: Cầu nguyện 275 nhân vật Genshin, HSR & ZZZ (`L → SSR → SR → R`).\n"
            "• Theo dõi Pity & kho nhân vật trên Web Dashboard.\n"
            "• `!daily` (+160 💎) & `!monthly` (+1.600 💎) để tích Nguyên Thạch."
        ),
    ),
    (
        ("shop", "mua", "buy", "bag", "equip", "give", "tặng", "rank", "cấp", "thú cưng", "pet"),
        "🏆 Cấp Độ, Kinh Tế & Cửa Hàng",
        (
            "• `!rank [@user]`: Xem thẻ cấp độ kèm nền & thú cưng đồng hành.\n"
            "• `!shop` / `!buy <mã>` / `!bag` / `!equip <mã>`: Đổi nền thẻ, thú cưng & buff minigame.\n"
            "• `!give @bạn <số>`: Tặng Nguyên Thạch (tối đa 500 💎/tháng/người nhận)."
        ),
    ),
    (
        ("game", "wheel", "vòng quay", "caro", "xo", "coinflip", "rps", "trivia", "đố vui", "minigame"),
        "🎲 Minigame Giải Trí",
        (
            "• `!wheel <cược>`: Vòng quay may mắn GIF động (tối đa x5).\n"
            "• `!caro [@bạn] [cược]`: Cờ Caro 5×5 đấu bạn bè hoặc AI Ayaka.\n"
            "• `!coinflip <cược>`, `!rps <cược>`, `!trivia` (50 💎/câu HoYoverse)."
        ),
    ),
    (
        ("poll", "bình chọn", "vote", "remind", "nhắc", "lịch", "báo thức", "thời tiết"),
        "🛠️ Dịch Vụ Server & Nhắc Hẹn",
        (
            "• `!poll Câu hỏi | A | B`: Tạo bình chọn tương tác bằng nút bấm.\n"
            "• `!remind 30m <nội dung>`, `!reminders`, `!delremind <id>`: Nhắc hẹn cá nhân.\n"
            "• Lên lịch báo thức + thời tiết hằng ngày trên Web Dashboard."
        ),
    ),
    (
        ("code", "giftcode", "redeem", "reset", "uid", "gs", "hsr", "zzz"),
        "🎮 Tiện Ích HoYoverse",
        (
            "• `!giftcode [gs|hsr|zzz]`: Xem giftcode còn hạn kèm link đổi nhanh.\n"
            "• `!hoyoreset`: Đồng hồ đếm ngược Reset Ngày / Tuần / Tháng (Asia).\n"
            "• `!gs <UID>`, `!hsr <UID>`, `!zzz <UID>`: Tra cứu hồ sơ HoYoLAB."
        ),
    ),
)


def build_concierge_embed(text: str) -> discord.Embed:
    """Phản hồi nhanh đúng vai Kamisato Ayaka theo từ khóa, không cần gọi AI bên ngoài."""
    lowered = (text or "").strip().lower()
    for keywords, title, desc in CONCIERGE_TOPICS:
        if any(kw in lowered for kw in keywords):
            embed = discord.Embed(title=title, description=desc, color=0x8ACBEB)
            embed.set_footer(text="Gõ !help để mở sổ tay đầy đủ • Không còn giới hạn API AI")
            return embed

    embed = discord.Embed(
        title="🌸 Kamisato Ayaka — Trợ Lý Dịch Vụ Server",
        description=(
            "Xin chào Nhà Lữ Hành! Tớ đã chuyển sang chế độ **Dịch Vụ Server** siêu tốc (không dùng API AI chat tự do nên phản hồi tức thì).\n\n"
            "• 🎵 **Âm Nhạc:** `!play`, `!ytm`, `!lyrics`\n"
            "• 🛠️ **Tiện Ích:** `!poll`, `!remind`, `!tempvoice`, `!giftcode`, `!hoyoreset`\n"
            "• 🌠 **Gacha & Cửa Hàng:** `!gacha`, `!shop`, `!rank`, `!daily`, `!give`\n"
            "• 🎲 **Minigame:** `!wheel`, `!caro`, `!coinflip`, `!rps`, `!trivia`\n\n"
            "Gõ **`!help`** để mở menu hướng dẫn chi tiết từng mục nhé! 🍵"
        ),
        color=0xFFB7C5,
    )
    embed.set_footer(text="Hoặc bấm nút bên dưới để mở Web Dashboard")
    return embed


@bot.event
async def on_message(message: discord.Message):
    """Xử lý tin nhắn lệnh và hướng dẫn nhanh khi được tag/DM."""
    if message.author.bot:
        return

    await bot.process_commands(message)

    is_mentioned = bot.user in message.mentions
    is_dm = isinstance(message.channel, discord.DMChannel)
    is_reply_to_ayaka = False

    if message.reference and message.reference.resolved:
        resolved_msg = message.reference.resolved
        if isinstance(resolved_msg, discord.Message) and resolved_msg.author.id == bot.user.id:
            is_reply_to_ayaka = True

    if is_mentioned or is_dm or is_reply_to_ayaka:
        if message.content.strip().startswith("!"):
            return

        clean_content = message.clean_content
        if bot.user:
            clean_content = clean_content.replace(f"@{bot.user.display_name}", "").strip()

        embed = build_concierge_embed(clean_content)
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Mở Web Dashboard", url=config.WEB_BASE_URL, emoji="🌐"))
        await message.reply(embed=embed, view=view)


@bot.command(name="ping")
async def ping(ctx: commands.Context):
    """Kiểm tra độ trễ của bot."""
    latency = round(bot.latency * 1000)
    await ctx.reply(f"🌸 Độ trễ kết nối của Ayaka hiện tại là: **{latency}ms**.")


if __name__ == "__main__":
    logger.info("Đang khởi động Kamisato Ayaka...")
    bot.run(config.DISCORD_BOT_TOKEN)
