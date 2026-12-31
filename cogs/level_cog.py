import time
import random
import asyncio
import logging
from io import BytesIO
from typing import Optional, Union
import aiohttp
import discord
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFilter

from core import config
from core.card_utils import (
    composite_ayaka_art,
    draw_avatar_with_ring,
    draw_horizontal_gradient,
    fit_text,
    load_font,
)
from data.database import db_manager
from data.shop_items import AYAKA_GIFTS, MAX_LEVEL, RANK_THEMES, SHOP_BUFFS, SHOP_PETS, get_affection_tier, get_level_achievement

logger = logging.getLogger("AyakaLevel")

CARD_W, CARD_H = 1050, 360

def render_rank_card(
    avatar_bytes: Optional[bytes],
    display_name: str,
    username: str,
    rank_str: str,
    level: int,
    exp: int,
    exp_in_level: int,
    exp_needed: int,
    primogems: int,
    theme_id: str = "ayaka",
    pet_id: str = "",
    custom_title: str = "",
) -> bytes:
    W, H = CARD_W, CARD_H
    level = min(MAX_LEVEL, max(1, int(level or 1)))
    is_max_level = level >= MAX_LEVEL
    rnd = random.Random(username)
    theme = RANK_THEMES.get(theme_id or "ayaka", RANK_THEMES["ayaka"])

    card = draw_horizontal_gradient(W, H, theme["stops"])
    composite_ayaka_art(card, scale_factor=1.5, fade_ratio=0.6, max_alpha=220)

    snow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(snow)
    pr, pg, pb = theme["particle_color"]
    for _ in range(60):
        x, y, r = rnd.randint(0, W), rnd.randint(0, H), rnd.choice([1, 1, 2, 2])
        sd.ellipse((x - r, y - r, x + r, y + r), fill=(pr, pg, pb, rnd.randint(80, 190)))
    card.alpha_composite(snow.filter(ImageFilter.GaussianBlur(0.8)))

    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(panel)
    pd.rounded_rectangle((25, 25, 760, H - 25), radius=24, fill=(255, 255, 255, 24), outline=(255, 255, 255, 65), width=2)
    card.alpha_composite(panel)

    AV, cx, cy = 170, 55 + 85, H // 2 - 15
    draw_avatar_with_ring(
        card,
        avatar_bytes,
        cx=cx,
        cy=cy,
        size=AV,
        ring_pad=14,
        glow_rgba=theme["glow_rgba"],
        ring_colors=theme["ring_colors"],
        blur_radius=16.0,
    )

    # Vương miện vàng vector phía trên vòng avatar khi đạt Cấp Tối Đa (Lv. 10)
    if is_max_level:
        crown_img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cd = ImageDraw.Draw(crown_img)
        crown_top = cy - AV // 2 - 48
        pts = [
            (cx - 28, crown_top + 32),
            (cx - 32, crown_top + 8),
            (cx - 12, crown_top + 22),
            (cx, crown_top + 2),
            (cx + 12, crown_top + 22),
            (cx + 32, crown_top + 8),
            (cx + 28, crown_top + 32),
        ]
        cd.polygon(pts, fill=(255, 215, 64, 255), outline=(196, 134, 16, 255))
        cd.rounded_rectangle((cx - 29, crown_top + 30, cx + 29, crown_top + 37), radius=3, fill=(242, 182, 42, 255))
        for jx, jy, jr, jc in (
            (cx, crown_top + 19, 3, (120, 235, 255, 255)),
            (cx - 16, crown_top + 25, 2, (255, 130, 175, 255)),
            (cx + 16, crown_top + 25, 2, (255, 130, 175, 255)),
        ):
            cd.ellipse((jx - jr, jy - jr, jx + jr, jy + jr), fill=jc)
        card.alpha_composite(crown_img)

    # Badge Level dưới Avatar
    lvl_badge = f"Lv. {level} MAX" if is_max_level else f"Lv. {level}"
    bf = load_font("Bold", 18)
    bw = int(ImageDraw.Draw(card).textlength(lvl_badge, font=bf)) + 30
    bx = cx - bw // 2
    by = cy + AV // 2 - 10
    lvl_img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lvl_img)
    badge_bg = (92, 62, 12, 245) if is_max_level else theme["badge_bg_rgba"]
    badge_out = (255, 215, 64, 245) if is_max_level else theme["badge_outline_rgba"]
    ld.rounded_rectangle((bx, by, bx + bw, by + 30), radius=15, fill=badge_bg, outline=badge_out, width=2)
    ld.text((cx, by + 15), lvl_badge, font=bf, fill=(255, 245, 200) if is_max_level else (255, 240, 248), anchor="mm")
    card.alpha_composite(lvl_img)

    # 6) Chữ & Thông số
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    tx = 265

    # Header
    d.text((tx, 45), theme["header_label"], font=load_font("Bold", 18), fill=theme["accent_rgba"])
    
    # Tên & Username
    name, name_font = fit_text(d, display_name, "ExtraBold", 42, 26, 310)
    d.text((tx + 2, 92 + 2), name, font=name_font, fill=(10, 12, 40, 140), anchor="lm")
    d.text((tx, 92), name, font=name_font, fill=(255, 255, 255, 255), anchor="lm")
    
    # Thứ hạng badge bên cạnh tên
    rank_badge = f"Thứ Hạng {rank_str}"
    rf = load_font("Bold", 18)
    rw = int(d.textlength(rank_badge, font=rf)) + 24
    rx = 740 - rw
    d.rounded_rectangle((rx, 75, 740, 107), radius=16, fill=(255, 215, 0, 45), outline=(255, 215, 0, 180), width=2)
    d.text((rx + rw // 2, 91), rank_badge, font=rf, fill=(255, 235, 140, 255), anchor="mm")

    ach = get_level_achievement(level)
    subtitle_parts = [f"@{username}"]
    display_title = (custom_title or "").strip() or (ach["name"] if ach else "")
    if display_title:
        subtitle_parts.append(display_title)
    d.text((tx, 125), "  •  ".join(subtitle_parts), font=load_font("Medium", 16), fill=(255, 224, 130, 255) if is_max_level else (190, 200, 235, 255))

    # Hàng chỉ số (Kinh Nghiệm & Nguyên Thạch)
    stat_box_y = 155
    d.text((tx, stat_box_y), "Kinh Nghiệm:", font=load_font("Medium", 16), fill=(210, 220, 245, 255))
    d.text((tx + 120, stat_box_y), f"{exp:,} EXP", font=load_font("Bold", 18), fill=(255, 255, 255, 255))

    d.text((tx + 260, stat_box_y), "Nguyên Thạch:", font=load_font("Medium", 16), fill=(210, 220, 245, 255))
    primo_str = f"{primogems:,} 💎"
    d.text((tx + 395, stat_box_y), primo_str, font=load_font("Bold", 18), fill=(120, 245, 255, 255))

    # Thanh tiến trình EXP
    bar_x = tx
    bar_y = 205
    bar_w = 460
    bar_h = 24
    pct = 1.0 if is_max_level else min(1.0, max(0.0, exp_in_level / max(1, exp_needed)))

    # Nền thanh
    bar_rgb = (255, 215, 64, 255) if is_max_level else theme["bar_rgba"]
    d.rounded_rectangle(
        (bar_x, bar_y, bar_x + bar_w, bar_y + bar_h),
        radius=12,
        fill=(20, 25, 60, 200),
        outline=(bar_rgb[0], bar_rgb[1], bar_rgb[2], 160),
        width=2,
    )

    # Phần đã đạt
    fill_w = int(bar_w * pct)
    if fill_w > 12:
        fill_img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        fd = ImageDraw.Draw(fill_img)
        fd.rounded_rectangle((bar_x, bar_y, bar_x + fill_w, bar_y + bar_h), radius=12, fill=bar_rgb)
        overlay.alpha_composite(fill_img)

    # Text % và EXP trong/dưới thanh
    pct_text = "MAX" if is_max_level else f"{int(pct * 100)}%"
    d.text((bar_x + bar_w - 8, bar_y + 12), pct_text, font=load_font("Bold", 14), fill=(52, 34, 6, 255) if is_max_level else (255, 255, 255, 255), anchor="rm")

    sub_exp = (
        f"Đã đạt Cấp Tối Đa (Lv. {MAX_LEVEL}) • Mở khóa đổi !title miễn phí!"
        if is_max_level
        else f"{exp_in_level:,} / {exp_needed:,} EXP để đột phá cấp tiếp theo"
    )
    d.text((bar_x, bar_y + 36), sub_exp, font=load_font("Medium", 15), fill=(255, 232, 165, 240) if is_max_level else (200, 215, 245, 230))

    # Huy hiệu Thú cưng đồng hành (nếu đang trang bị)
    pet = SHOP_PETS.get(pet_id or "")
    if pet:
        bonus_parts = [f"+{pet['daily_bonus']}/ngay"]
        if pet.get("trivia_bonus", 0) > 0:
            bonus_parts.append(f"+{pet['trivia_bonus']} trivia")
        pet_text = f"Thú cưng: {pet['name']} ({' • '.join(bonus_parts)})"
        pf = load_font("Bold", 14)
        pw = int(d.textlength(pet_text, font=pf)) + 50
        px, py = bar_x, bar_y + 66
        bc = pet["badge_color"]
        bc_outline = (bc[0], bc[1], bc[2], 225)
        bc_fill = (bc[0], bc[1], bc[2], 255)
        d.rounded_rectangle((px, py, px + pw, py + 34), radius=17, fill=(14, 20, 46, 225), outline=bc_outline, width=2)
        # Vẽ biểu tượng dấu chân thú cưng vector để luôn sắc nét trên mọi OS
        d.ellipse((px + 13, py + 15, px + 23, py + 24), fill=bc_fill)
        d.ellipse((px + 10, py + 10, px + 14, py + 14), fill=bc_fill)
        d.ellipse((px + 16, py + 8, px + 20, py + 12), fill=bc_fill)
        d.ellipse((px + 22, py + 10, px + 26, py + 14), fill=bc_fill)
        d.text((px + 33, py + 17), pet_text, font=pf, fill=(248, 250, 255, 255), anchor="lm")

    card.alpha_composite(overlay)

    out = BytesIO()
    card.convert("RGB").save(out, format="PNG", optimize=True)
    return out.getvalue()


class LevelCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.cooldowns = {} # {user_id: last_message_timestamp}

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
            
        if message.content.startswith("!"):
            return

        user_id = str(message.author.id)
        now = time.time()
        
        # Cooldown 60s để chống spam
        if now - self.cooldowns.get(user_id, 0) < 60:
            return
            
        self.cooldowns[user_id] = now
        
        # Nhận cố định 5 EXP mỗi tin nhắn (Cooldown 1 phút)
        exp_to_add = 5
        
        try:
            result = await db_manager.add_exp(user_id, exp_to_add)
            if result.get("leveled_up"):
                new_level = result["new_level"]
                ach = get_level_achievement(new_level)
                ach_txt = (
                    f"\n🏅 Mở khóa thành tựu mới trên `!rank` & Web: **{ach['name']}**!"
                    if ach and int(ach["min_level"]) == new_level
                    else ""
                )
                role_cog = self.bot.get_cog("RoleCog")
                if role_cog and hasattr(role_cog, "sync_member_achievement_nick"):
                    try:
                        await role_cog.sync_member_achievement_nick(message.author, new_level)
                    except Exception as nick_err:
                        logger.warning(f"Không đồng bộ được huy hiệu nickname cho {message.author}: {nick_err}")
                max_txt = (
                    f"\n👑 **CẤP TỐI ĐA (Lv.{MAX_LEVEL})!** Cậu đã mở khóa quyền tự do tạo & đổi Danh Hiệu **`!title <tên> [#màu]` miễn phí** không giới hạn!"
                    if new_level >= MAX_LEVEL
                    else ""
                )
                embed = discord.Embed(
                    title="🎉 Lên Cấp!" if new_level < MAX_LEVEL else f"👑 Đạt Cấp Tối Đa Lv.{MAX_LEVEL}!",
                    description=f"Chúc mừng {message.author.mention}! Cậu vừa đột phá lên **Cấp {new_level}**! 🌸{ach_txt}{max_txt}",
                    color=discord.Color.gold()
                )
                await message.channel.send(embed=embed)
        except Exception as e:
            logger.error(f"Lỗi khi cộng EXP: {e}")

    @commands.command(name="rank", aliases=["level", "capdo"])
    async def check_rank(self, ctx, member: Optional[discord.Member] = None):
        """Kiểm tra thẻ cấp độ và thứ hạng của bản thân hoặc thành viên khác."""
        target = member or ctx.author
        
        try:
            profile = await db_manager.get_user_profile(str(target.id)) or {}
            level = min(MAX_LEVEL, max(1, int(profile.get("level") or 1)))
            exp = int(profile.get("exp") or 0)
            primogems = int(profile.get("primogems") or 0)
            theme_id = str(profile.get("rank_theme") or "ayaka")
            pet_id = str(profile.get("equipped_pet") or "")
            custom_title = str(profile.get("custom_title") or "")
            
            # Lấy top users để tìm thứ hạng (Rank)
            top_users = await db_manager.get_top_users(limit=1000)
            rank = "?"
            for i, u in enumerate(top_users):
                if u["user_id"] == str(target.id):
                    rank = f"#{i + 1}"
                    break
            
            if rank == "?":
                rank = f"#{len(top_users) + 1}"
            
            # Tính toán EXP cần thiết cho cấp tiếp theo
            current_level_base_exp = int(25 * (level - 1) * (level + 2))
            next_level_base_exp = int(25 * level * (level + 3))
            
            exp_in_current_level = max(0, exp - current_level_base_exp)
            exp_needed = max(1, next_level_base_exp - current_level_base_exp)
            
            # Tải avatar
            avatar_bytes = None
            try:
                avatar_url = target.display_avatar.with_format("png").with_size(512).url
                async with aiohttp.ClientSession() as session:
                    async with session.get(str(avatar_url), timeout=aiohttp.ClientTimeout(total=8)) as resp:
                        if resp.status == 200:
                            avatar_bytes = await resp.read()
            except Exception as e:
                logger.warning(f"Lỗi tải avatar cho rank card: {e}")
                
            png_bytes = await asyncio.get_running_loop().run_in_executor(
                None, render_rank_card, avatar_bytes, target.display_name, target.name,
                rank, level, exp, exp_in_current_level, exp_needed, primogems, theme_id, pet_id, custom_title
            )
            
            rank_file = discord.File(fp=BytesIO(png_bytes), filename="rank.png")
            
            # Nút Xem Leaderboard trên Web
            view = discord.ui.View()
            view.add_item(discord.ui.Button(label="Xem Bảng Xếp Hạng Đầy Đủ", url=f"{config.WEB_BASE_URL}/#leaderboard", emoji="🌐"))
            
            await ctx.reply(file=rank_file, view=view)
        except Exception as e:
            logger.error(f"Lỗi kiểm tra rank: {e}")
            await ctx.reply("❌ Không thể tra cứu thông tin cấp độ lúc này cậu ạ.")

    @commands.command(name="daily", aliases=["diemdanh"])
    async def check_daily(self, ctx):
        """Điểm danh mỗi ngày để nhận Nguyên Thạch và duy trì chuỗi."""
        try:
            result = await db_manager.claim_daily(str(ctx.author.id))
            if result.get("success"):
                streak = result["streak"]
                primos = result.get("primos_gained", 160)
                pet_bonus = result.get("pet_bonus", 0)
                pet_name = result.get("pet_name", "")
                bonus_note = f"\n*(Đã cộng **+{pet_bonus} 💎** từ thú cưng **{pet_name}**)*" if pet_bonus > 0 and pet_name else ""

                embed = discord.Embed(
                    title="🌸 Điểm Danh Thành Công!",
                    description=f"Ayaka rất vui vì hôm nay lại được gặp {ctx.author.mention}!\nCậu vừa nhận được **{primos:,} 💎 Nguyên Thạch**.{bonus_note}",
                    color=0xFFB7C5,
                )
                embed.add_field(name="🔥 Chuỗi Điểm Danh", value=f"**{streak} ngày**", inline=True)
                embed.add_field(name="💎 Nhận Hôm Nay", value=f"**+{primos:,} Nguyên Thạch**", inline=True)
                embed.set_thumbnail(url=ctx.author.display_avatar.url)
                embed.set_footer(text="Reset vào 03:00 sáng mỗi ngày • Mua thú cưng ở !shop để tăng thưởng")
                await ctx.reply(embed=embed)
            else:
                await ctx.reply(f"❌ {result.get('msg')}")
        except Exception as e:
            logger.error(f"Lỗi khi điểm danh: {e}")
            await ctx.reply("❌ Không thể điểm danh lúc này, có chút lỗi xảy ra cậu ạ.")

    @commands.command(name="monthly", aliases=["thang"])
    async def check_monthly(self, ctx):
        """Nhận quà ưu đãi hàng tháng (1600 Nguyên Thạch)."""
        try:
            result = await db_manager.claim_monthly(str(ctx.author.id))
            if result.get("success"):
                primos = result.get("primos_gained", 1600)
                await ctx.reply(f"🎁 {ctx.author.mention} đã nhận được **{primos} Nguyên Thạch** từ phần quà ưu đãi hằng tháng! 💎 (Tương đương 10 lượt quay)")
            else:
                await ctx.reply(f"❌ {result.get('msg')}")
        except Exception as e:
            logger.error(f"Lỗi khi nhận monthly: {e}")
            await ctx.reply("❌ Không thể nhận quà lúc này, có chút lỗi xảy ra cậu ạ.")

    @commands.command(name="give", aliases=["tang", "chuyentien"])
    async def give_primos(self, ctx, member: Optional[discord.Member] = None, amount: int = 0):
        """Tặng Nguyên Thạch cho bạn bè (tối đa 500/tháng cho mỗi người nhận)."""
        if not ctx.guild:
            await ctx.reply("🌸 Lệnh này chỉ sử dụng được ở trong Máy Chủ (Server) thôi cậu nhé!")
            return
        if not member or amount <= 0:
            await ctx.reply("💎 Cách dùng: `!give @tên_bạn <số_lượng>` (tối đa **500 💎/tháng** cho mỗi người nhận khác nhau).")
            return
        if member.bot:
            await ctx.reply("🤖 Tớ và các bot khác không dùng tới Nguyên Thạch đâu cậu~")
            return

        res = await db_manager.transfer_primogems(str(ctx.author.id), str(member.id), amount, monthly_limit_per_pair=500)
        if not res.get("success"):
            await ctx.reply(f"❌ {res.get('msg')}")
            return

        embed = discord.Embed(
            title="🎁 Chuyển Nguyên Thạch Thành Công!",
            description=f"{ctx.author.mention} đã gửi tặng {member.mention} **{amount:,} 💎 Nguyên Thạch**! 🌸",
            color=0x8ACBEB,
        )
        embed.add_field(name="💰 Số dư của cậu", value=f"**{res['sender_balance']:,} 💎**", inline=True)
        embed.add_field(
            name=f"📅 Hạn mức tháng ({res['month_key']})",
            value=f"Đã tặng người này: **{res['sent_this_month']}/500 💎** (còn {res['remaining']} 💎)",
            inline=True,
        )
        await ctx.reply(embed=embed)

    def _build_shop_embed(self, category: str, primogems: int, owned_map: dict[str, int], active_theme: str, active_pet: str) -> discord.Embed:
        titles = {
            "themes": ("🎨 Cửa Hàng Nền Thẻ !rank", "Dùng `!buy <mã>` để mua hoặc `!equip <mã>` để đổi nền thẻ cấp độ!"),
            "pets": ("🐾 Cửa Hàng Thú Cưng Đồng Hành", "Thú cưng sẽ xuất hiện trên thẻ `!rank` và cộng thưởng khi `!daily` / `!trivia`!"),
            "buffs": ("✨ Cửa Hàng Vật Phẩm Buff Minigame", "Buff tự động kích hoạt khi cậu chơi `!coinflip`, `!rps` hoặc `!wheel`!"),
        }
        title, subtitle = titles.get(category, titles["themes"])
        embed = discord.Embed(
            title=title,
            description=f"{subtitle}\n\n💎 **Số dư hiện tại:** `{primogems:,} Nguyên Thạch`",
            color=0xFFB7C5,
        )

        if category == "themes":
            for tid, item in RANK_THEMES.items():
                if tid == active_theme:
                    status = "✅ Đang trang bị"
                elif tid == "ayaka" or owned_map.get(tid, 0) > 0:
                    status = f"🎒 Đã có (`!equip {tid}`)"
                else:
                    status = f"💎 `{item['price']:,}` (`!buy {tid}`)"
                embed.add_field(
                    name=f"🎨 {item['name']} (`{tid}`) — {status}",
                    value=item["desc"],
                    inline=False,
                )
        elif category == "pets":
            for pid, item in SHOP_PETS.items():
                if pid == active_pet:
                    status = "✅ Đang đồng hành"
                elif owned_map.get(pid, 0) > 0:
                    status = f"🎒 Đã có (`!equip {pid}`)"
                else:
                    status = f"💎 `{item['price']:,}` (`!buy {pid}`)"
                embed.add_field(
                    name=f"{item['icon']} {item['name']} (`{pid}`) — {status}",
                    value=item["desc"],
                    inline=False,
                )
        else:
            for bid, item in SHOP_BUFFS.items():
                qty = owned_map.get(bid, 0)
                embed.add_field(
                    name=f"{item['icon']} {item['name']} (`{bid}`) — Đang có: `x{qty}`",
                    value=f"{item['desc']}\nGiá: **{item['price']:,} 💎** • Mua nhanh: `!buy {bid}`",
                    inline=False,
                )

        embed.set_footer(text="Xem túi đồ: !bag • Trang bị: !equip <mã> • Hoặc mua trực tiếp trên Web Dashboard")
        return embed

    @commands.command(name="shop", aliases=["cuahang", "store"])
    async def open_shop(self, ctx):
        """Mở cửa hàng đổi nền thẻ !rank, thú cưng và vật phẩm buff."""
        uid = str(ctx.author.id)
        profile = await db_manager.get_user_profile(uid) or {}
        inv = await db_manager.get_user_inventory(uid)
        owned_map: dict[str, int] = {str(r["item_id"]): int(r.get("quantity") or 0) for r in inv}
        primos = int(profile.get("primogems") or 0)
        active_theme = str(profile.get("rank_theme") or "ayaka")
        active_pet = str(profile.get("equipped_pet") or "")

        view = ShopView(self, ctx.author, primos=primos, owned_map=owned_map, active_theme=active_theme, active_pet=active_pet)
        embed = self._build_shop_embed("themes", primos, owned_map, active_theme, active_pet)
        await ctx.reply(embed=embed, view=view)

    @commands.command(name="buy", aliases=["mua"])
    async def buy_item(self, ctx, item_id: Optional[str] = None):
        """Mua vật phẩm trong cửa hàng theo mã (`!shop` để xem mã)."""
        if not item_id:
            await ctx.reply("🛒 Cậu muốn mua món nào? Gõ `!shop` để xem mã vật phẩm rồi dùng `!buy <mã>` nhé!")
            return
        res = await db_manager.buy_shop_item(str(ctx.author.id), item_id)
        if not res.get("success"):
            await ctx.reply(f"❌ {res.get('msg')}")
            return

        item = res["item"]
        itype = item["type"]
        embed = discord.Embed(
            title=f"✅ Giao Dịch Thành Công — {item.get('icon', '🛒')} {item['name']}",
            color=0x7ED6A8,
        )
        if itype == "pet":
            daily_b = int(item.get("daily_bonus", 0) or 0)
            trivia_b = int(item.get("trivia_bonus", 0) or 0)
            embed.description = (
                f"Chúc mừng {ctx.author.mention} đã nhận nuôi **{item['name']}** (**{item['price']:,} 💎**) và **tự động cho đi đồng hành**!\n\n"
                f"• 🪪 **Hiển thị:** Trên thẻ **`!rank`** Discord & Sidebar **Web Dashboard**.\n"
                f"• 💎 **Quyền lợi:** **+{daily_b} 💎** mỗi lần `!daily`"
                + (f" và **+{trivia_b} 💎** khi thắng `!trivia`" if trivia_b > 0 else "")
                + ".\n\n💡 *Hãy gõ **`!rank`** ngay để ngắm thú cưng mới trên thẻ của cậu nhé!*"
            )
        elif itype == "theme":
            embed.description = (
                f"Chúc mừng {ctx.author.mention} đã mở khóa nền thẻ **{item['name']}** (**{item['price']:,} 💎**) và **tự động trang bị**!\n\n"
                "💡 *Gõ **`!rank`** ngay để xem giao diện thẻ cấp độ mới nhé!*"
            )
        else:
            embed.description = (
                f"Chúc mừng {ctx.author.mention} đã mua **{item['icon']} {item['name']}** (**{item['price']:,} 💎**)!\n"
                "✨ *Vật phẩm đã vào túi đồ (`!bag`) và sẽ tự kích hoạt khi cậu chơi `!coinflip`, `!rps` hoặc `!wheel`.*"
            )

        embed.set_footer(text=f"Số dư còn lại: {res['balance']:,} Nguyên Thạch • Xem túi đồ: !bag")
        await ctx.reply(embed=embed)

    @commands.command(name="bag", aliases=["inventory", "tuido", "kho"])
    async def view_bag(self, ctx):
        """Xem túi đồ gồm nền thẻ !rank, thú cưng và buff đang sở hữu."""
        uid = str(ctx.author.id)
        profile = await db_manager.get_user_profile(uid) or {}
        inv = await db_manager.get_user_inventory(uid)
        owned_map: dict[str, int] = {str(r["item_id"]): int(r.get("quantity") or 0) for r in inv}
        active_theme = str(profile.get("rank_theme") or "ayaka")
        active_pet = str(profile.get("equipped_pet") or "")

        themes_owned = ["ayaka"] + [k for k in RANK_THEMES if k != "ayaka" and owned_map.get(k, 0) > 0]
        pets_owned = [k for k in SHOP_PETS if owned_map.get(k, 0) > 0]

        theme_lines = [
            f"• **{RANK_THEMES[k]['name']}** (`{k}`){' ✅' if k == active_theme else ''}"
            for k in themes_owned
        ]
        pet_lines = [
            f"• {SHOP_PETS[k]['icon']} **{SHOP_PETS[k]['name']}** (`{k}`){' ✅' if k == active_pet else ''}"
            for k in pets_owned
        ] or ["*Chưa có thú cưng nào (`!shop` để nhận nuôi)*"]
        buff_lines = [
            f"• {item['icon']} **{item['name']}** (`{k}`): **x{owned_map.get(k, 0)}**"
            for k, item in SHOP_BUFFS.items()
        ]

        embed = discord.Embed(
            title=f"🎒 Túi Đồ Của {ctx.author.display_name}",
            description=f"💎 Nguyên Thạch hiện có: **{int(profile.get('primogems') or 0):,} 💎**",
            color=0x8ACBEB,
        )
        embed.add_field(name="🎨 Nền Thẻ !rank", value="\n".join(theme_lines), inline=False)
        embed.add_field(name="🐾 Thú Cưng Đồng Hành", value="\n".join(pet_lines), inline=False)
        embed.add_field(name="✨ Vật Phẩm Buff", value="\n".join(buff_lines), inline=False)
        embed.set_footer(text="Dùng !equip <mã> để đổi theme/thú cưng • !equip none để cất thú cưng")
        await ctx.reply(embed=embed)

    @commands.command(name="equip", aliases=["trangbi", "dung"])
    async def equip_shop_item(self, ctx, item_id: Optional[str] = None):
        """Trang bị nền thẻ !rank hoặc thú cưng đã sở hữu."""
        if not item_id:
            await ctx.reply("✨ Cách dùng: `!equip <mã>` (xem mã bằng `!bag`), hoặc `!equip none` để cất thú cưng.")
            return
        res = await db_manager.equip_item(str(ctx.author.id), item_id)
        prefix = "✅" if res.get("success") else "❌"
        await ctx.reply(f"{prefix} {res.get('msg')}")

    @commands.command(name="affection", aliases=["thiencam", "haocam", "bond"])
    async def view_affection(self, ctx):
        """Xem Độ Thiện Cảm với Kamisato Ayaka và danh sách quà tặng."""
        profile = await db_manager.get_user_profile(str(ctx.author.id)) or {}
        pts = int(profile.get("affection") or 0)
        primos = int(profile.get("primogems") or 0)
        tier = get_affection_tier(pts)
        filled = max(0, min(10, tier["progress_pct"] // 10))
        bar = "❤️" * filled + "🤍" * (10 - filled)
        next_txt = (
            f"Cần thêm **{tier['next_threshold'] - pts}** điểm để lên cấp kế tiếp"
            if tier.get("next_threshold") is not None
            else "Đã đạt mốc thân thiết cao nhất! 💠"
        )
        gift_lines = [
            f"• {g['icon']} **`{gid}`** — **{g['name']}** (`{g['price']} 💎` → `+{g['affection']} ❤️`)\n  *{g['desc']}*"
            for gid, g in AYAKA_GIFTS.items()
        ]
        embed = discord.Embed(
            title=f"{tier['icon']} Độ Thiện Cảm Của {ctx.author.display_name} Với Ayaka",
            description=(
                f"**Danh hiệu:** {tier['title']} *(Cấp {tier['level']})*\n"
                f"**Điểm hiện tại:** **{pts}** ❤️ — {next_txt}\n"
                f"{bar} `{tier['progress_pct']}%`\n"
                f"**Nguyên Thạch:** **{primos:,} 💎**"
            ),
            color=0xFF8FB1,
        )
        embed.add_field(name="🎁 Quà Tặng Ayaka (`!gift <mã>`)", value="\n".join(gift_lines), inline=False)
        embed.set_footer(text="Điểm danh !daily mỗi ngày cũng tự cộng +5 ❤️ Thiện Cảm!")
        await ctx.reply(embed=embed)

    @commands.command(name="gift", aliases=["tangqua", "quatang"])
    async def gift_ayaka(self, ctx, gift_id: Optional[str] = None):
        """Tặng quà cho Ayaka để tăng Độ Thiện Cảm: `!gift <gift_tea|gift_mochi|gift_fan|gift_hairpin>`."""
        if not gift_id:
            await ctx.reply("🎁 Gõ `!affection` để xem danh sách quà, rồi dùng `!gift <mã_quà>` (VD: `!gift gift_mochi`).")
            return
        res = await db_manager.give_ayaka_gift(str(ctx.author.id), gift_id)
        if not res.get("success"):
            await ctx.reply(f"❌ {res.get('msg')}")
            return
        gift = res["gift"]
        tier = res["tier"]
        lvl_banner = (
            f"\n\n🎉 **Đột Phá Thiện Cảm!** Mối quan hệ vừa lên **Cấp {tier['level']} — {tier['icon']} {tier['title']}**!"
            if res.get("leveled_up")
            else ""
        )
        embed = discord.Embed(
            title=f"💝 Cảm Ơn Món Quà {gift['icon']} {gift['name']}!",
            description=(
                f"{ctx.author.mention} ơi, cảm ơn cậu rất nhiều! Ayaka rất trân trọng **{gift['name']}**.\n"
                f"• **Thiện Cảm:** **{res['affection']}** ❤️ (`+{gift['affection']}`)\n"
                f"• **Danh hiệu:** {tier['icon']} {tier['title']} *(Cấp {tier['level']})*"
                f"{lvl_banner}"
            ),
            color=0xFF8FB1,
        )
        embed.set_footer(text=f"Số dư còn lại: {res['balance']:,} Nguyên Thạch")
        await ctx.reply(embed=embed)


class ShopView(discord.ui.View):
    def __init__(
        self,
        cog: LevelCog,
        owner: Union[discord.Member, discord.User],
        primos: int,
        owned_map: dict[str, int],
        active_theme: str,
        active_pet: str,
    ):
        super().__init__(timeout=120)
        self.cog = cog
        self.owner = owner
        self.primos = primos
        self.owned_map = owned_map
        self.active_theme = active_theme
        self.active_pet = active_pet

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner.id:
            await interaction.response.send_message("🌸 Cậu gõ `!shop` để mở cửa hàng riêng của mình nhé!", ephemeral=True)
            return False
        return True

    @discord.ui.select(
        placeholder="Chọn gian hàng muốn xem...",
        options=[
            discord.SelectOption(label="Nền Thẻ !rank", value="themes", emoji="🎨", description="Đổi giao diện & màu sắc thẻ !rank"),
            discord.SelectOption(label="Thú Cưng Đồng Hành", value="pets", emoji="🐾", description="Gắn huy hiệu lên thẻ !rank & tăng thưởng !daily/!trivia"),
            discord.SelectOption(label="Vật Phẩm Buff Minigame", value="buffs", emoji="✨", description="Bùa hoàn cược & Cỏ 4 lá tăng thưởng"),
        ],
    )
    async def select_category(self, interaction: discord.Interaction, select: discord.ui.Select):
        uid = str(self.owner.id)
        profile = await db_manager.get_user_profile(uid) or {}
        inv = await db_manager.get_user_inventory(uid)
        self.primos = int(profile.get("primogems") or 0)
        self.active_theme = str(profile.get("rank_theme") or "ayaka")
        self.active_pet = str(profile.get("equipped_pet") or "")
        self.owned_map = {str(r["item_id"]): int(r.get("quantity") or 0) for r in inv}

        embed = self.cog._build_shop_embed(select.values[0], self.primos, self.owned_map, self.active_theme, self.active_pet)
        await interaction.response.edit_message(embed=embed, view=self)

async def setup(bot):
    await bot.add_cog(LevelCog(bot))
