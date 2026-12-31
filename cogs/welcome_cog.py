import discord
from discord.ext import commands
import asyncio
import logging
import random
from io import BytesIO
from typing import Optional

try:
    from PIL import Image, ImageDraw, ImageFilter
    import aiohttp
    from core.card_utils import (
        composite_ayaka_art,
        draw_avatar_with_ring,
        draw_horizontal_gradient,
        fit_text,
        load_font,
    )
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

logger = logging.getLogger("AyakaWelcome")

CARD_W, CARD_H = 1100, 400


def render_welcome_card(
    avatar_bytes: Optional[bytes],
    display_name: str,
    username: str,
    guild_name: str,
    member_count: int,
) -> bytes:
    W, H = CARD_W, CARD_H
    rnd = random.Random(username)

    stops = [(0.0, (18, 22, 58)), (0.55, (52, 60, 128)), (1.0, (140, 196, 232))]
    card = draw_horizontal_gradient(W, H, stops)
    composite_ayaka_art(card, scale_factor=1.55, fade_ratio=0.55, max_alpha=235)

    snow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(snow)
    for _ in range(70):
        x, y, r = rnd.randint(0, W), rnd.randint(0, H), rnd.choice([1, 1, 2, 2, 3])
        sd.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, rnd.randint(90, 200)))
    card.alpha_composite(snow.filter(ImageFilter.GaussianBlur(0.8)))

    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(panel)
    pd.rounded_rectangle((30, 30, 770, H - 30), radius=28, fill=(255, 255, 255, 26), outline=(255, 255, 255, 70), width=2)
    card.alpha_composite(panel)

    draw_avatar_with_ring(
        card,
        avatar_bytes,
        cx=175,
        cy=H // 2,
        size=210,
        ring_pad=16,
        glow_rgba=(150, 210, 255, 150),
        ring_colors=((255, 182, 213, 255), (140, 210, 255, 255)),
        blur_radius=18.0,
    )

    # 6) Chữ (vẽ trên lớp trong suốt rồi ghép để độ mờ hòa trộn đúng)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    tx, text_w = 320, 430
    d.text((tx, 92), "C H À O   M Ừ N G", font=load_font("Bold", 22), fill=(170, 220, 255, 255))
    name, name_font = fit_text(d, display_name, "ExtraBold", 58, 30, text_w)
    d.text((tx + 2, 165 + 3), name, font=name_font, fill=(10, 12, 40, 140), anchor="lm")
    d.text((tx, 165), name, font=name_font, fill=(255, 255, 255, 255), anchor="lm")
    sub, sub_font = fit_text(d, f"đã đến với {guild_name}", "Medium", 26, 18, text_w)
    d.text((tx, 208), sub, font=sub_font, fill=(225, 232, 255, 255))

    badge_font = load_font("Bold", 20)
    badge = f"Thành viên thứ #{member_count}"
    bw = int(d.textlength(badge, font=badge_font)) + 40
    d.rounded_rectangle((tx, 262, tx + bw, 302), radius=20, fill=(255, 182, 213, 55), outline=(255, 182, 213, 200), width=2)
    d.text((tx + bw // 2, 282), badge, font=badge_font, fill=(255, 225, 238, 255), anchor="mm")

    d.text((tx, H - 62), f"@{username}", font=load_font("Medium", 18), fill=(190, 200, 235, 255))
    card.alpha_composite(overlay)

    out = BytesIO()
    card.convert("RGB").save(out, format="PNG", optimize=True)
    return out.getvalue()


class WelcomeCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    async def create_welcome_card(self, member: discord.Member) -> discord.File:
        """Tải avatar rồi vẽ thiệp trong thread riêng để không chặn bot."""
        avatar_bytes = None
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(str(member.display_avatar.replace(size=512, format="png").url),
                                       timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    if resp.status == 200:
                        avatar_bytes = await resp.read()
        except Exception as e:
            logger.error(f"Lỗi tải avatar welcome: {e}")

        png = await asyncio.get_running_loop().run_in_executor(
            None, render_welcome_card, avatar_bytes, member.display_name, member.name,
            member.guild.name, member.guild.member_count or len(member.guild.members))
        return discord.File(fp=BytesIO(png), filename="welcome.png")

    def _find_welcome_channel(self, guild: discord.Guild):
        """Ưu tiên System Channel; nếu server chưa đặt thì tìm kênh có tên chào mừng/chung."""
        def can_send(ch):
            return ch is not None and ch.permissions_for(guild.me).send_messages

        if can_send(guild.system_channel):
            return guild.system_channel
        keywords = ("chào-mừng", "chao-mung", "welcome", "sảnh", "chung", "general")
        for kw in keywords:
            for ch in guild.text_channels:
                if kw in ch.name.lower() and can_send(ch):
                    return ch
        for ch in guild.text_channels:
            if can_send(ch):
                return ch
        return None

    async def send_welcome(self, member: discord.Member, channel: Optional[discord.abc.Messageable] = None):
        channel = channel or self._find_welcome_channel(member.guild)
        if not channel:
            logger.warning(f"Không tìm thấy kênh nào để gửi lời chào ở {member.guild.name}")
            return
        if not HAS_PIL:
            await channel.send(f"🌸 Chào mừng **{member.mention}** đã đến với **{member.guild.name}**! Chúc cậu có những giây phút vui vẻ nhé!")
            return
        try:
            card = await self.create_welcome_card(member)
            await channel.send(f"🌸 Chào mừng **{member.mention}** đã đến với **{member.guild.name}**! Hãy đọc luật và trò chuyện cùng mọi người nhé!", file=card)
        except Exception as e:
            logger.error(f"Lỗi gửi thiệp welcome: {e}")
            await channel.send(f"🌸 Chào mừng **{member.mention}** đã đến với **{member.guild.name}**!")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        logger.info(f"Thành viên mới: {member.name} tham gia {member.guild.name}")
        try:
            from cogs.role_cog import assign_auto_member_role

            await assign_auto_member_role(member)
        except Exception as role_err:
            logger.warning(f"Không gắn được Auto-Role cho {member.name}: {role_err}")
        await self.send_welcome(member)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        channel = self._find_welcome_channel(member.guild)
        if channel:
            await channel.send(f"🍃 **{member.name}** đã rời khỏi máy chủ. Hẹn gặp lại nhé!")

    @commands.command(name="testwelcome")
    @commands.is_owner()
    async def testwelcome(self, ctx):
        """(Owner) Xem trước thiệp chào mừng ngay tại kênh hiện tại."""
        await self.send_welcome(ctx.author, channel=ctx.channel)

async def setup(bot):
    await bot.add_cog(WelcomeCog(bot))
