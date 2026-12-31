import io
import logging
import re
import sys
import discord
from discord.ext import commands
from core import config
from core.airi_actions import is_unified_owner
from core.concierge import generate_concierge_response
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
        'role_cog',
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

        clean_content = message.content
        if bot.user:
            clean_content = re.sub(rf"<@!?{bot.user.id}>", "", clean_content).strip()
            clean_content = clean_content.replace(f"@{bot.user.display_name}", "").strip()

        unified_key = (
            f"ayaka:unified:{message.author.id}"
            if is_unified_owner(str(message.author.id), bot, message.guild)
            else None
        )
        async with message.channel.typing():
            result = await generate_concierge_response(
                text=clean_content,
                user_id=str(message.author.id),
                user_name=message.author.display_name,
                channel_id=str(message.channel.id),
                guild=message.guild,
                bot=bot,
                db=getattr(bot, "db", None),
                session_key_override=unified_key,
            )

        view = result.view
        if view is None and result.show_dashboard_btn:
            view = discord.ui.View()
            view.add_item(discord.ui.Button(label="Mở Web Dashboard", url=config.WEB_BASE_URL, emoji="🌐"))

        reply_kwargs = {}
        if result.content:
            reply_kwargs["content"] = result.content
        if result.embed:
            reply_kwargs["embed"] = result.embed
        if view is not None:
            reply_kwargs["view"] = view
        await message.reply(**reply_kwargs)


@bot.command(name="ping")
async def ping(ctx: commands.Context):
    """Kiểm tra độ trễ của bot."""
    latency = round(bot.latency * 1000)
    await ctx.reply(f"🌸 Độ trễ kết nối của Ayaka hiện tại là: **{latency}ms**.")


if __name__ == "__main__":
    logger.info("Đang khởi động Kamisato Ayaka...")
    bot.run(config.DISCORD_BOT_TOKEN)
