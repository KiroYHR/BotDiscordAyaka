import os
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
from core.card_utils import ART_PATH, fit_text, load_font
from data.database import db_manager
from data.shop_items import RANK_THEMES, SHOP_BUFFS, SHOP_PETS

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
) -> bytes:
    W, H = CARD_W, CARD_H
    rnd = random.Random(username)
    theme = RANK_THEMES.get(theme_id or "ayaka", RANK_THEMES["ayaka"])

    # 1) Nền gradient theo theme
    grad = Image.new("RGB", (W, 1))
    stops = theme["stops"]
    for x in range(W):
        t = x / (W - 1)
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t0 <= t <= t1:
                k = (t - t0) / (t1 - t0)
                grad.putpixel(
                    (x, 0),
                    (
                        int(c0[0] + (c1[0] - c0[0]) * k),
                        int(c0[1] + (c1[1] - c0[1]) * k),
                        int(c0[2] + (c1[2] - c0[2]) * k),
                    ),
                )
                break
    card = grad.resize((W, H)).convert("RGBA")

    # 2) Ảnh Ayaka bên phải, mờ dần sang trái
    try:
        if os.path.exists(ART_PATH):
            art = Image.open(ART_PATH).convert("RGBA")
            scale = (H * 1.5) / art.height
            art = art.resize((int(art.width * scale), int(art.height * scale)), Image.Resampling.LANCZOS)
            art = art.crop((0, int(art.height * 0.08), art.width, int(art.height * 0.08) + H))
            fade = Image.new("L", art.size, 0)
            fd = ImageDraw.Draw(fade)
            for x in range(art.width):
                fd.line([(x, 0), (x, H)], fill=int(220 * min(1, (x / (art.width * 0.6)) ** 1.6)))
            art.putalpha(Image.composite(art.getchannel("A"), Image.new("L", art.size, 0), fade))
            card.alpha_composite(art, (W - art.width + 30, 0))
    except Exception as e:
        logger.warning(f"Lỗi load art cho rank: {e}")

    # 3) Hạt tuyết / cánh hoa / ánh sao lấp lánh theo theme
    snow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(snow)
    pr, pg, pb = theme["particle_color"]
    for _ in range(60):
        x, y, r = rnd.randint(0, W), rnd.randint(0, H), rnd.choice([1, 1, 2, 2])
        sd.ellipse((x - r, y - r, x + r, y + r), fill=(pr, pg, pb, rnd.randint(80, 190)))
    card.alpha_composite(snow.filter(ImageFilter.GaussianBlur(0.8)))

    # 4) Tấm kính mờ (glass panel)
    panel_box = (25, 25, 760, H - 25)
    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(panel)
    pd.rounded_rectangle(panel_box, radius=24, fill=(255, 255, 255, 24), outline=(255, 255, 255, 65), width=2)
    card.alpha_composite(panel)

    # 5) Avatar tròn + vòng phát sáng
    AV, cx, cy = 170, 55 + 85, H // 2 - 15
    ring = AV + 14
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((cx - ring//2 - 12, cy - ring//2 - 12, cx + ring//2 + 12, cy + ring//2 + 12), fill=theme["glow_rgba"])
    card.alpha_composite(glow.filter(ImageFilter.GaussianBlur(16)))

    ring_img = Image.new("RGBA", (ring, ring), (0, 0, 0, 0))
    rg = Image.linear_gradient("L").rotate(45).resize((ring, ring))
    rc1, rc2 = theme["ring_colors"]
    ring_color = Image.composite(Image.new("RGBA", (ring, ring), rc1),
                                 Image.new("RGBA", (ring, ring), rc2), rg)
    ring_mask = Image.new("L", (ring, ring), 0)
    ImageDraw.Draw(ring_mask).ellipse((0, 0, ring - 1, ring - 1), fill=255)
    ring_img.paste(ring_color, (0, 0), ring_mask)
    card.alpha_composite(ring_img, (cx - ring // 2, cy - ring // 2))

    try:
        avatar = Image.open(BytesIO(avatar_bytes)).convert("RGBA") if avatar_bytes else None
    except Exception:
        avatar = None
    if avatar is None:
        avatar = Image.new("RGBA", (AV, AV), (88, 101, 242, 255))
    avatar = avatar.resize((AV * 2, AV * 2), Image.Resampling.LANCZOS)
    m = Image.new("L", (AV * 2, AV * 2), 0)
    ImageDraw.Draw(m).ellipse((0, 0, AV * 2 - 1, AV * 2 - 1), fill=255)
    avatar.putalpha(m)
    avatar = avatar.resize((AV, AV), Image.Resampling.LANCZOS)
    card.alpha_composite(avatar, (cx - AV // 2, cy - AV // 2))

    # Badge Level dưới Avatar
    lvl_badge = f"Lv. {level}"
    bf = load_font("Bold", 18)
    bw = int(ImageDraw.Draw(card).textlength(lvl_badge, font=bf)) + 30
    bx = cx - bw // 2
    by = cy + AV // 2 - 10
    lvl_img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lvl_img)
    ld.rounded_rectangle((bx, by, bx + bw, by + 30), radius=15, fill=theme["badge_bg_rgba"], outline=theme["badge_outline_rgba"], width=2)
    ld.text((cx, by + 15), lvl_badge, font=bf, fill=(255, 240, 248), anchor="mm")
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

    d.text((tx, 125), f"@{username}", font=load_font("Medium", 16), fill=(190, 200, 235, 255))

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
    pct = min(1.0, max(0.0, exp_in_level / max(1, exp_needed)))

    # Nền thanh
    bar_rgb = theme["bar_rgba"]
    d.rounded_rectangle(
        (bar_x, bar_y, bar_x + bar_w, bar_y + bar_h),
        radius=12,
        fill=(20, 25, 60, 200),
        outline=(bar_rgb[0], bar_rgb[1], bar_rgb[2], 140),
        width=2,
    )
    
    # Phần đã đạt
    fill_w = int(bar_w * pct)
    if fill_w > 12:
        fill_img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        fd = ImageDraw.Draw(fill_img)
        fd.rounded_rectangle((bar_x, bar_y, bar_x + fill_w, bar_y + bar_h), radius=12, fill=theme["bar_rgba"])
        overlay.alpha_composite(fill_img)

    # Text % và EXP trong/dưới thanh
    pct_text = f"{int(pct * 100)}%"
    d.text((bar_x + bar_w - 5, bar_y + 12), pct_text, font=load_font("Bold", 14), fill=(255, 255, 255, 255), anchor="rm")
    
    sub_exp = f"{exp_in_level:,} / {exp_needed:,} EXP để đột phá cấp tiếp theo"
    d.text((bar_x, bar_y + 36), sub_exp, font=load_font("Medium", 15), fill=(200, 215, 245, 230))

    # Huy hiệu Thú cưng đồng hành (nếu đang trang bị)
    pet = SHOP_PETS.get(pet_id or "")
    if pet:
        pet_text = f"Đồng hành: {pet['name']} (+{pet['daily_bonus']}/ngày)"
        pf = load_font("Bold", 14)
        pw = int(d.textlength(pet_text, font=pf)) + 42
        px, py = bar_x, bar_y + 68
        bc = pet["badge_color"]
        bc_outline = (bc[0], bc[1], bc[2], 210)
        bc_fill = (bc[0], bc[1], bc[2], 255)
        d.rounded_rectangle((px, py, px + pw, py + 30), radius=15, fill=(16, 22, 48, 215), outline=bc_outline, width=2)
        d.ellipse((px + 11, py + 9, px + 23, py + 21), fill=bc_fill)
        d.text((px + 30, py + 15), pet_text, font=pf, fill=(245, 248, 255, 255), anchor="lm")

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
                embed = discord.Embed(
                    title="🎉 Lên Cấp!", 
                    description=f"Chúc mừng {message.author.mention}! Cậu vừa đột phá lên **Cấp {new_level}**! 🌸",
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
            level = int(profile.get("level") or 1)
            exp = int(profile.get("exp") or 0)
            primogems = int(profile.get("primogems") or 0)
            theme_id = str(profile.get("rank_theme") or "ayaka")
            pet_id = str(profile.get("equipped_pet") or "")
            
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
                rank, level, exp, exp_in_current_level, exp_needed, primogems, theme_id, pet_id
            )
            
            rank_file = discord.File(fp=BytesIO(png_bytes), filename="rank.png")
            
            # Nút Xem Leaderboard trên Web
            view = discord.ui.View()
            view.add_item(discord.ui.Button(label="Xem Bảng Xếp Hạng Đầy Đủ", url=f"{config.WEB_BASE_URL}/#leaderboard", emoji="🌐"))
            
            await ctx.reply(file=rank_file, view=view)
        except Exception as e:
            logger.error(f"Lỗi kiểm tra rank: {e}")
            await ctx.reply("❌ Không thể tra cứu thông tin cấp độ lúc này cậu ạ.")

    @commands.command(name="reset_exp_all")
    @commands.has_permissions(administrator=True)
    async def reset_exp_all(self, ctx):
        """(Admin) Xóa toàn bộ điểm EXP của tất cả mọi người."""
        if not db_manager.pool:
            await ctx.reply("❌ Không thể kết nối đến cơ sở dữ liệu.")
            return
            
        try:
            async with db_manager.pool.acquire() as db:
                await db.execute('DELETE FROM users')
            await ctx.reply("✅ Đã reset toàn bộ điểm EXP của tất cả Nhà Lữ Hành về 0!")
        except Exception as e:
            logger.error(f"Lỗi khi reset EXP: {e}")
            await ctx.reply("❌ Đã xảy ra lỗi khi reset EXP.")

    @commands.command(name="daily", aliases=["diemdanh"])
    async def check_daily(self, ctx):
        """Điểm danh mỗi ngày để nhận điểm Hảo Cảm với Ayaka."""
        try:
            result = await db_manager.claim_daily(str(ctx.author.id))
            if result.get("success"):
                streak = result["streak"]
                affection = result["affection"]
                gained = result["affection_gained"]
                primos = result.get("primos_gained", 160)
                pet_bonus = result.get("pet_bonus", 0)
                pet_name = result.get("pet_name", "")
                bonus_note = f"\n*(Đã cộng +{pet_bonus} 💎 từ thú cưng **{pet_name}**)*" if pet_bonus > 0 and pet_name else ""

                embed = discord.Embed(
                    title="💖 Điểm Danh Thành Công!",
                    description=f"Ayaka rất vui vì hôm nay lại được gặp {ctx.author.mention}! 🌸\nCậu vừa nhận được **{gained} Điểm Hảo Cảm** và **{primos} 💎 Nguyên Thạch**.{bonus_note}",
                    color=discord.Color.brand_red()
                )
                embed.add_field(name="🔥 Chuỗi Điểm Danh", value=f"**{streak} ngày**", inline=True)
                embed.add_field(name="💖 Tổng Hảo Cảm", value=f"**{affection} trái tim**", inline=True)
                embed.set_thumbnail(url=ctx.author.display_avatar.url)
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
        equip_note = " (và đã tự động trang bị luôn rồi!)" if item["type"] in ("theme", "pet") else ""
        await ctx.reply(
            f"✅ Chúc mừng {ctx.author.mention} đã mua **{item['name']}** với giá **{item['price']:,} 💎**{equip_note}\n"
            f"💰 Số dư còn lại: **{res['balance']:,} 💎**"
        )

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
