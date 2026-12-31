import asyncio
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import aiohttp
import discord
from discord.ext import commands, tasks

from core.guardrails import strip_accents
from data.database import db_manager

logger = logging.getLogger("AyakaServer")

VN_TZ = timezone(timedelta(hours=7))
DURATION_TOKEN_RE = re.compile(r"(\d+)\s*([dhgmpps])")
DURATION_MULTIPLIERS = {
    "d": 86400,
    "h": 3600,
    "g": 3600,
    "m": 60,
    "p": 60,
    "s": 1,
}
NUMBER_EMOJIS = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣"]

HOYO_GAME_META: dict[str, dict[str, Any]] = {
    "genshin": {
        "api_game": "genshin",
        "title": "Genshin Impact",
        "emoji": "🌍",
        "color": 0x48C9B0,
        "redeem_url": "https://genshin.hoyoverse.com/en/gift?code={code}",
    },
    "hkrpg": {
        "api_game": "hkrpg",
        "title": "Honkai: Star Rail",
        "emoji": "🚂",
        "color": 0x9B59B6,
        "redeem_url": "https://hsr.hoyoverse.com/gift?code={code}",
    },
    "nap": {
        "api_game": "nap",
        "title": "Zenless Zone Zero",
        "emoji": "📼",
        "color": 0xE67E22,
        "redeem_url": "https://zenless.hoyoverse.com/redemption?code={code}",
    },
}

HOYO_GAME_ALIASES = {
    "gs": "genshin",
    "gi": "genshin",
    "genshin": "genshin",
    "hsr": "hkrpg",
    "starrail": "hkrpg",
    "hkrpg": "hkrpg",
    "zzz": "nap",
    "zenless": "nap",
    "nap": "nap",
}


def parse_duration_seconds(raw: str) -> Optional[int]:
    """Chuyển chuỗi thời lượng (vd: 30s, 15m, 1h30p, 2d) thành số giây (10s - 30 ngày)."""
    cleaned = re.sub(r"\s+", "", (raw or "").strip().lower())
    if not cleaned:
        return None
    matches = list(DURATION_TOKEN_RE.finditer(cleaned))
    if not matches or "".join(m.group(0) for m in matches) != cleaned:
        return None
    total = sum(int(m.group(1)) * DURATION_MULTIPLIERS[m.group(2)] for m in matches)
    if total < 10 or total > 30 * 86400:
        return None
    return total


def compute_hoyo_resets(now_utc: Optional[datetime] = None) -> dict[str, int]:
    """Tính timestamp Unix cho lần reset Ngày / Tuần / Tháng của server Asia (03:00 UTC+7)."""
    now_vn = (now_utc or datetime.now(timezone.utc)).astimezone(VN_TZ)
    today_reset = now_vn.replace(hour=3, minute=0, second=0, microsecond=0)

    daily_reset = today_reset if now_vn < today_reset else today_reset + timedelta(days=1)

    days_to_monday = (7 - now_vn.weekday()) % 7
    weekly_candidate = today_reset + timedelta(days=days_to_monday)
    if weekly_candidate <= now_vn:
        weekly_candidate += timedelta(days=7)

    monthly_candidate = today_reset.replace(day=1)
    if monthly_candidate <= now_vn:
        if now_vn.month == 12:
            monthly_candidate = monthly_candidate.replace(year=now_vn.year + 1, month=1, day=1)
        else:
            monthly_candidate = monthly_candidate.replace(month=now_vn.month + 1, day=1)

    return {
        "daily": int(daily_reset.timestamp()),
        "weekly": int(weekly_candidate.timestamp()),
        "monthly": int(monthly_candidate.timestamp()),
    }


async def fetch_giftcodes(session: aiohttp.ClientSession, game_key: str) -> list[dict[str, str]]:
    """Lấy danh sách giftcode còn hiệu lực từ API công khai theo game HoYoverse."""
    meta = HOYO_GAME_META[game_key]
    url = f"https://hoyo-codes.seria.moe/codes?game={meta['api_game']}"
    async with session.get(url, headers={"User-Agent": "AyakaBot/1.0"}, timeout=aiohttp.ClientTimeout(total=10)) as resp:
        if resp.status != 200:
            raise RuntimeError(f"HTTP {resp.status}")
        payload = await resp.json()
    raw_codes = payload.get("codes", []) if isinstance(payload, dict) else (payload or [])
    active: list[dict[str, str]] = []
    for item in raw_codes:
        if not isinstance(item, dict):
            continue
        code = str(item.get("code") or "").strip()
        if not code:
            continue
        status = str(item.get("status") or "OK").upper()
        if status not in ("OK", "VALID", "ACTIVE"):
            continue
        active.append({
            "code": code,
            "rewards": str(item.get("rewards") or "Quà trong game").strip(),
        })
    return active


def find_giftcode_channel(guild: Optional[discord.Guild]) -> Optional[discord.TextChannel]:
    """Tìm kênh nhận thông báo Giftcode tự động: ưu tiên #code-game, fallback #bản-tin-..."""
    if not guild or not getattr(guild, "me", None):
        return None

    sendable: list[tuple[str, discord.TextChannel]] = []
    for ch in getattr(guild, "text_channels", None) or []:
        perms = ch.permissions_for(guild.me)
        if not getattr(perms, "send_messages", False):
            continue
        norm_name = strip_accents(str(getattr(ch, "name", "") or ""))
        sendable.append((norm_name, ch))

    for norm_name, ch in sendable:
        if any(k in norm_name for k in ("code game", "giftcode")):
            return ch
    for norm_name, ch in sendable:
        if "code" in norm_name:
            return ch

    from cogs.sys_cog import find_news_channel

    return find_news_channel(guild)


def build_giftcode_embed(
    game_key: str,
    codes: list[dict[str, str]],
    is_new_alert: bool = False,
) -> discord.Embed:
    """Dựng Embed danh sách Giftcode dùng chung cho lệnh !giftcode, nút bấm chuyển game & thông báo tự động."""
    meta = HOYO_GAME_META[game_key]
    lines = []
    for item in codes[:12]:
        code = item["code"]
        url = meta["redeem_url"].format(code=code)
        lines.append(f"• **`{code}`** — {item['rewards']} ([Đổi ngay]({url}))")

    if is_new_alert:
        title = f"🎁 Giftcode Mới — {meta['title']}!"
        footer = "Thông báo tự động mỗi 60 phút • Gõ !giftcode để xem toàn bộ"
    else:
        title = f"{meta['emoji']} Giftcode Đang Hoạt Động — {meta['title']}"
        footer = "Bấm nút bên dưới để đổi game • Bấm 'Đổi ngay' để nhập code trên trang HoYoverse"

    embed = discord.Embed(
        title=title,
        description="\n".join(lines) if lines else f"{meta['emoji']} Hiện chưa ghi nhận Giftcode mới nào cho **{meta['title']}**.",
        color=meta["color"],
    )
    embed.set_footer(text=footer)
    return embed


class GiftcodeSwitchView(discord.ui.View):
    """3 nút chuyển nhanh giữa Genshin / HSR / ZZZ ngay dưới lệnh !giftcode."""

    BUTTONS = (
        ("genshin", "Genshin", "🌍"),
        ("hkrpg", "HSR", "🚂"),
        ("nap", "ZZZ", "📼"),
    )

    def __init__(self, cog: "ServerCog", active_game: str):
        super().__init__(timeout=180)
        self.cog = cog
        self.active_game = active_game
        self._rebuild_buttons()

    def _rebuild_buttons(self):
        self.clear_items()
        for game_key, label, emoji in self.BUTTONS:
            btn = discord.ui.Button(
                label=label,
                emoji=emoji,
                style=discord.ButtonStyle.primary if game_key == self.active_game else discord.ButtonStyle.secondary,
                disabled=(game_key == self.active_game),
            )
            btn.callback = self._make_switch_callback(game_key)
            self.add_item(btn)

    def _make_switch_callback(self, game_key: str):
        async def callback(interaction: discord.Interaction):
            await interaction.response.defer()
            try:
                session = await self.cog._get_http_session()
                codes = await fetch_giftcodes(session, game_key)
            except Exception as err:
                logger.error(f"Lỗi chuyển game giftcode {game_key}: {err}")
                await interaction.followup.send("❌ Tạm thời chưa lấy được danh sách Giftcode, cậu thử lại sau nhé!", ephemeral=True)
                return
            self.active_game = game_key
            self._rebuild_buttons()
            embed = build_giftcode_embed(game_key, codes, is_new_alert=False)
            await interaction.edit_original_response(embed=embed, view=self)

        return callback


class PollView(discord.ui.View):
    """Bảng bình chọn tương tác bằng nút bấm, tự cập nhật thanh tiến trình."""

    def __init__(self, question: str, options: list[str], author: discord.abc.User):
        super().__init__(timeout=3600)
        self.question = question
        self.options = options
        self.author_id = author.id
        self.author_name = author.display_name
        self.votes: dict[int, int] = {}
        self.closed = False
        self.message: Optional[discord.Message] = None

        for idx, _ in enumerate(options):
            btn = discord.ui.Button(
                emoji=NUMBER_EMOJIS[idx],
                label=str(idx + 1),
                style=discord.ButtonStyle.primary,
                row=0,
            )
            btn.callback = self._make_vote_callback(idx)
            self.add_item(btn)

        close_btn = discord.ui.Button(label="Kết thúc", emoji="🔒", style=discord.ButtonStyle.secondary, row=1)
        close_btn.callback = self._close_callback
        self.add_item(close_btn)

    def build_embed(self) -> discord.Embed:
        total = len(self.votes)
        counts = [0] * len(self.options)
        for chosen in self.votes.values():
            if 0 <= chosen < len(counts):
                counts[chosen] += 1

        lines = []
        for idx, opt in enumerate(self.options):
            cnt = counts[idx]
            pct = int(round((cnt / total) * 100)) if total > 0 else 0
            filled = round(pct / 10)
            bar = "█" * filled + "░" * (10 - filled)
            lines.append(f"{NUMBER_EMOJIS[idx]} **{opt}**\n`{bar}` **{pct}%** ({cnt} phiếu)")

        status = "🔒 Đã đóng bình chọn" if self.closed else "📊 Bấm nút bên dưới để bình chọn (bấm lại để bỏ phiếu)"
        embed = discord.Embed(
            title=f"📊 {self.question}",
            description="\n\n".join(lines),
            color=0x94A3B8 if self.closed else 0x8ACBEB,
        )
        embed.set_footer(text=f"Tổng cộng: {total} phiếu • Tạo bởi {self.author_name} • {status}")
        return embed

    def _disable_all(self):
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True

    def _make_vote_callback(self, idx: int):
        async def callback(interaction: discord.Interaction):
            if self.closed:
                return await interaction.response.send_message("🔒 Cuộc bình chọn này đã kết thúc rồi!", ephemeral=True)
            uid = interaction.user.id
            if self.votes.get(uid) == idx:
                del self.votes[uid]
            else:
                self.votes[uid] = idx
            await interaction.response.edit_message(embed=self.build_embed(), view=self)
        return callback

    async def _close_callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message("🌸 Chỉ người tạo bình chọn mới có thể kết thúc sớm!", ephemeral=True)
        self.closed = True
        self._disable_all()
        self.stop()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_timeout(self):
        if self.closed or not self.message:
            return
        self.closed = True
        self._disable_all()
        try:
            await self.message.edit(embed=self.build_embed(), view=self)
        except Exception:
            pass


class ServerCog(commands.Cog):
    """Các dịch vụ tiện ích cho Server Discord (không yêu cầu cấu hình Role)."""

    def __init__(self, bot):
        self.bot = bot
        self._http_session: Optional[aiohttp.ClientSession] = None
        self.hub_channels: dict[str, str] = {}
        self.hubs_loaded = False
        self.temp_channels: dict[int, int] = {}
        self.check_reminders.start()
        self.check_new_giftcodes.start()

    def cog_unload(self):
        self.check_reminders.cancel()
        self.check_new_giftcodes.cancel()
        if self._http_session and not self._http_session.closed:
            self.bot.loop.create_task(self._http_session.close())

    async def _get_http_session(self) -> aiohttp.ClientSession:
        if self._http_session is None or self._http_session.closed:
            self._http_session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10))
        return self._http_session

    async def _ensure_hubs_loaded(self):
        if not self.hubs_loaded and db_manager.pool:
            self.hub_channels = await db_manager.get_all_temp_voice_hubs()
            self.hubs_loaded = True

    @tasks.loop(seconds=15)
    async def check_reminders(self):
        if not db_manager.pool:
            return
        now_ts = time.time()
        due_items = await db_manager.get_due_reminders(now_ts)
        for item in due_items:
            await self._dispatch_reminder(item)

    @check_reminders.before_loop
    async def before_check_reminders(self):
        await self.bot.wait_until_ready()
        await self._ensure_hubs_loaded()

    @tasks.loop(minutes=60)
    async def check_new_giftcodes(self):
        """Quét nhẹ 3 API JSON mỗi 60 phút và chỉ báo khi thực sự có Giftcode mới."""
        await self.poll_new_giftcodes()

    @check_new_giftcodes.before_loop
    async def before_check_new_giftcodes(self):
        await self.bot.wait_until_ready()
        await asyncio.sleep(15)

    async def poll_new_giftcodes(self, db: Optional[Any] = None) -> dict[str, list[dict[str, str]]]:
        """Kiểm tra cả 3 game HoYoverse; lần đầu tự ghi nhận code cũ để không spam."""
        target_db = db or db_manager
        discovered: dict[str, list[dict[str, str]]] = {}
        session = await self._get_http_session()

        for game_key in ("genshin", "hkrpg", "nap"):
            try:
                codes = await fetch_giftcodes(session, game_key)
            except Exception as err:
                logger.warning(f"[GiftcodePoller] Không lấy được code {game_key}: {err}")
                await asyncio.sleep(0.5)
                continue

            if not codes:
                await asyncio.sleep(0.5)
                continue

            seen = await target_db.get_seen_giftcodes(game_key)
            if not seen:
                # Seed im lặng ở lần chạy đầu tiên để tránh spam toàn bộ code cũ
                await target_db.mark_giftcodes_seen(game_key, [c["code"] for c in codes])
                logger.info(f"[GiftcodePoller] Đã ghi nhận {len(codes)} code hiện có cho {game_key} (seed lần đầu).")
                await asyncio.sleep(0.5)
                continue

            new_codes = [c for c in codes if c["code"].upper() not in seen]
            if new_codes:
                await target_db.mark_giftcodes_seen(game_key, [c["code"] for c in new_codes])
                discovered[game_key] = new_codes
                embed = build_giftcode_embed(game_key, new_codes, is_new_alert=True)
                from cogs.role_cog import resolve_giftcode_ping_role

                for guild in getattr(self.bot, "guilds", None) or []:
                    target_ch = find_giftcode_channel(guild)
                    if not target_ch:
                        logger.warning(f"[GiftcodePoller] Không tìm thấy kênh #code-game hoặc #bản-tin tại {guild.name}.")
                        continue
                    try:
                        ping_role = await resolve_giftcode_ping_role(guild, game_key, db=target_db)
                        if ping_role is not None:
                            await target_ch.send(
                                content=f"{ping_role.mention} có Giftcode **{HOYO_GAME_META[game_key]['title']}** mới nè! 🎁",
                                embed=embed,
                            )
                        else:
                            await target_ch.send(embed=embed)
                        logger.info(f"[GiftcodePoller] Đã gửi {len(new_codes)} code mới ({game_key}) tới #{target_ch.name} ({guild.name}).")
                    except Exception as exc:
                        logger.error(f"[GiftcodePoller] Lỗi gửi code tới #{target_ch.name} ({guild.name}): {exc}")

            await asyncio.sleep(0.5)

        return discovered

    async def _dispatch_reminder(self, item: dict[str, Any]):
        rem_id = int(item["id"])
        user_id = int(item["user_id"])
        channel_id = int(item["channel_id"])
        content = str(item["message"])

        embed = discord.Embed(
            title="⏰ Đến Giờ Nhắc Hẹn Rồi!",
            description=f"<@{user_id}> ơi, cậu có lời nhắc:\n\n> **{content}**",
            color=0xFFB7C5,
        )
        embed.set_footer(text=f"Mã nhắc hẹn #{rem_id} • Kamisato Ayaka")

        sent = False
        channel = self.bot.get_channel(channel_id)
        if channel and hasattr(channel, "send"):
            try:
                await channel.send(content=f"<@{user_id}>", embed=embed)
                sent = True
            except Exception as err:
                logger.warning(f"Không gửi được nhắc hẹn #{rem_id} vào kênh {channel_id}: {err}")

        if not sent:
            try:
                user = self.bot.get_user(user_id) or await self.bot.fetch_user(user_id)
                await user.send(embed=embed)
            except Exception as err:
                logger.warning(f"Không gửi DM được cho nhắc hẹn #{rem_id}: {err}")

        await db_manager.delete_reminder(rem_id)

    # ------------------------------------------------------------------ POLL
    @commands.command(name="poll", aliases=["binhchon", "vote"])
    async def create_poll(self, ctx, *, raw: Optional[str] = None):
        """Tạo bảng bình chọn bằng nút bấm: `!poll Câu hỏi | Lựa chọn 1 | Lựa chọn 2`"""
        if not raw or not raw.strip():
            await ctx.reply(
                "📊 **Cách dùng `!poll`:**\n"
                "• Nhiều lựa chọn (tối đa 5): `!poll Tối nay chơi gì? | Genshin | HSR | ZZZ`\n"
                "• Hỏi nhanh Đồng ý/Không: `!poll Cuối tuần off trà sữa nhé?`"
            )
            return

        parts = [p.strip() for p in raw.split("|") if p.strip()]
        question = parts[0][:240]
        if len(parts) == 1:
            options = ["Đồng ý 👍", "Không đồng ý 👎"]
        else:
            options = [opt[:80] for opt in parts[1:6]]
            if len(options) < 2:
                await ctx.reply("❌ Bình chọn cần ít nhất **2 lựa chọn** (hoặc chỉ nhập câu hỏi để mặc định Đồng ý / Không đồng ý).")
                return

        view = PollView(question, options, ctx.author)
        view.message = await ctx.send(embed=view.build_embed(), view=view)

    # ------------------------------------------------------------------ REMIND
    @commands.command(name="remind", aliases=["nhac", "hengio"])
    async def add_reminder(self, ctx, duration: Optional[str] = None, *, message: Optional[str] = None):
        """Đặt nhắc hẹn cá nhân: `!remind 30m Nhớ nhận nhựa gốc`"""
        if not duration or not message:
            await ctx.reply("⏰ Cách dùng: `!remind <thời_gian> <nội_dung>` (VD: `!remind 30m Đi ăn cơm`, `!remind 2h15m Check banner`, hỗ trợ `s`, `m`/`p`, `h`/`g`, `d`).")
            return

        seconds = parse_duration_seconds(duration)
        if seconds is None:
            await ctx.reply("❌ Thời gian không hợp lệ! Hãy nhập từ **10 giây** đến **30 ngày** (VD: `45s`, `15m`, `2h`, `1h30m`, `3d`).")
            return

        remind_at = time.time() + seconds
        clean_msg = message.strip()[:500]
        rem_id = await db_manager.add_reminder(
            user_id=str(ctx.author.id),
            guild_id=str(ctx.guild.id) if ctx.guild else None,
            channel_id=str(ctx.channel.id),
            message=clean_msg,
            remind_at=remind_at,
        )
        if rem_id is None:
            await ctx.reply("❌ Cơ sở dữ liệu chưa sẵn sàng để lưu nhắc hẹn lúc này.")
            return

        ts = int(remind_at)
        embed = discord.Embed(
            title="⏰ Đã Đặt Nhắc Hẹn!",
            description=f"Ayaka sẽ nhắc {ctx.author.mention} vào <t:{ts}:F> (<t:{ts}:R>)\n\n> **{clean_msg}**",
            color=0x8ACBEB,
        )
        embed.set_footer(text=f"Mã nhắc hẹn: #{rem_id} • Xem danh sách: !reminders • Hủy: !delremind {rem_id}")
        await ctx.reply(embed=embed)

    @commands.command(name="reminders", aliases=["dsnhac", "nhacnho"])
    async def list_reminders(self, ctx):
        """Xem danh sách các nhắc hẹn cá nhân đang chờ."""
        items = await db_manager.get_user_reminders(str(ctx.author.id))
        if not items:
            await ctx.reply("🌸 Cậu chưa có lời nhắc nào đang chờ. Dùng `!remind <thời_gian> <nội_dung>` để tạo nhé!")
            return

        lines = []
        for it in items[:15]:
            ts = int(it["remind_at"])
            lines.append(f"• **`#{it['id']}`** — <t:{ts}:R> (<t:{ts}:t>): {it['message'][:80]}")

        embed = discord.Embed(
            title=f"⏰ Nhắc Hẹn Của {ctx.author.display_name}",
            description="\n".join(lines),
            color=0x8ACBEB,
        )
        embed.set_footer(text="Dùng !delremind <id> để hủy lời nhắc")
        await ctx.reply(embed=embed)

    @commands.command(name="delremind", aliases=["xoanhac"])
    async def delete_reminder(self, ctx, reminder_id: Optional[int] = None):
        """Hủy nhắc hẹn cá nhân theo ID."""
        if not reminder_id:
            await ctx.reply("⏰ Cách dùng: `!delremind <mã_số>` (xem mã bằng `!reminders`).")
            return
        deleted = await db_manager.delete_reminder(reminder_id, user_id=str(ctx.author.id))
        if deleted:
            await ctx.reply(f"✅ Đã hủy nhắc hẹn `#{reminder_id}`.")
        else:
            await ctx.reply(f"❌ Không tìm thấy nhắc hẹn `#{reminder_id}` thuộc về cậu.")

    # ------------------------------------------------------------------ TEMP VOICE
    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        if member.bot:
            return
        await self._ensure_hubs_loaded()

        # 1) Tham gia Voice Hub => tự tạo phòng riêng
        hub_id = self.hub_channels.get(str(member.guild.id))
        if after.channel and hub_id and str(after.channel.id) == hub_id:
            try:
                category = after.channel.category
                overwrites = dict(after.channel.overwrites)
                overwrites[member] = discord.PermissionOverwrite(
                    view_channel=True,
                    connect=True,
                    manage_channels=True,
                    move_members=True,
                )
                room_name = f"🌸 Phòng của {member.display_name[:22]}"
                temp_ch = await member.guild.create_voice_channel(
                    name=room_name,
                    category=category,
                    overwrites=overwrites,
                    reason=f"Temp Voice cho {member.name}",
                )
                self.temp_channels[temp_ch.id] = member.id
                await member.move_to(temp_ch)
            except Exception as err:
                logger.error(f"Lỗi tạo Temp Voice cho {member.name}: {err}")

        # 2) Rời phòng tạm mà phòng trống => tự xóa phòng
        if before.channel and before.channel != after.channel:
            ch = before.channel
            is_tracked = ch.id in self.temp_channels or (ch.name.startswith("🌸 Phòng của ") and str(ch.id) != hub_id)
            if is_tracked and len(ch.members) == 0:
                self.temp_channels.pop(ch.id, None)
                try:
                    await ch.delete(reason="Temp Voice trống người")
                except Exception as err:
                    logger.warning(f"Không thể xóa Temp Voice {ch.id}: {err}")

    def _is_temp_room_owner(self, member: discord.Member, channel: discord.VoiceChannel) -> bool:
        if self.temp_channels.get(channel.id) == member.id:
            return True
        if channel.name.startswith("🌸 Phòng của ") and channel.overwrites_for(member).manage_channels:
            return True
        return False

    @commands.command(name="tempvoice", aliases=["voicehub", "kenhthoai"])
    async def temp_voice(self, ctx, action: str = "status"):
        """Quản lý kênh Hub tự tạo phòng thoại (`!tempvoice setup`, `off`, `status`)."""
        if not ctx.guild:
            await ctx.reply("🌸 Lệnh này chỉ dùng trong Máy Chủ (Server) thôi cậu ạ.")
            return
        await self._ensure_hubs_loaded()

        act = action.strip().lower()
        gid = str(ctx.guild.id)

        if act == "setup":
            if not (ctx.author.guild_permissions.manage_channels or await self.bot.is_owner(ctx.author)):
                await ctx.reply("❌ Cậu cần quyền **Manage Channels** (hoặc là chủ bot) để thiết lập kênh Hub phòng thoại.")
                return
            category = ctx.channel.category if hasattr(ctx.channel, "category") else None
            hub_ch = await ctx.guild.create_voice_channel(
                name="➕ Tạo Phòng Thoại",
                category=category,
                reason=f"Thiết lập Temp Voice Hub bởi {ctx.author.name}",
            )
            await db_manager.set_temp_voice_hub(gid, str(hub_ch.id))
            self.hub_channels[gid] = str(hub_ch.id)
            await ctx.reply(
                f"✅ Đã tạo kênh Hub {hub_ch.mention}!\n"
                "Từ giờ ai bấm vào kênh đó, Ayaka sẽ tự mở **Phòng Thoại Riêng** và tự xóa khi mọi người rời hết.\n"
                "*(Chủ phòng có thể dùng `!vname`, `!vlimit`, `!vlock`, `!vunlock`)*"
            )
        elif act in ("off", "disable", "xoa"):
            if not (ctx.author.guild_permissions.manage_channels or await self.bot.is_owner(ctx.author)):
                await ctx.reply("❌ Cậu cần quyền **Manage Channels** để tắt Temp Voice Hub.")
                return
            await db_manager.set_temp_voice_hub(gid, "")
            self.hub_channels.pop(gid, None)
            await ctx.reply("✅ Đã tắt tính năng tự tạo phòng thoại cho máy chủ này.")
        else:
            hub_id = self.hub_channels.get(gid)
            hub_ch = ctx.guild.get_channel(int(hub_id)) if hub_id else None
            if hub_ch:
                await ctx.reply(f"🔊 Kênh Hub tự tạo phòng thoại hiện tại: {hub_ch.mention}.\nDùng `!vname`, `!vlimit`, `!vlock`, `!vunlock` khi đang ở trong phòng riêng của cậu.")
            else:
                await ctx.reply("🔇 Máy chủ chưa bật Temp Voice Hub. Quản trị viên có thể gõ `!tempvoice setup` để tạo tự động.")

    async def _require_temp_room(self, ctx) -> Optional[discord.VoiceChannel]:
        if not ctx.guild or not ctx.author.voice or not isinstance(ctx.author.voice.channel, discord.VoiceChannel):
            await ctx.reply("🔊 Cậu phải đang ở trong phòng thoại tạm của mình mới dùng được lệnh này!")
            return None
        vc = ctx.author.voice.channel
        if not self._is_temp_room_owner(ctx.author, vc):
            await ctx.reply("❌ Chỉ người tạo phòng thoại tạm này mới có quyền thao tác.")
            return None
        return vc

    @commands.command(name="vname", aliases=["doitenphong"])
    async def voice_rename(self, ctx, *, new_name: Optional[str] = None):
        """Đổi tên phòng thoại tạm thời hiện tại."""
        vc = await self._require_temp_room(ctx)
        if not vc:
            return
        if not new_name or not new_name.strip():
            return await ctx.reply("✏️ Cách dùng: `!vname <tên phòng mới>`")
        clean_name = new_name.strip()[:80]
        await vc.edit(name=clean_name)
        await ctx.reply(f"✅ Đã đổi tên phòng thoại thành **{clean_name}**!")

    @commands.command(name="vlimit", aliases=["gioihanphong"])
    async def voice_limit(self, ctx, limit: int = 0):
        """Giới hạn số người tối đa trong phòng thoại tạm (0 = không giới hạn)."""
        vc = await self._require_temp_room(ctx)
        if not vc:
            return
        clamped = max(0, min(99, limit))
        await vc.edit(user_limit=clamped)
        txt = "không giới hạn" if clamped == 0 else f"tối đa **{clamped} người**"
        await ctx.reply(f"✅ Đã đặt giới hạn phòng thành **{txt}**.")

    @commands.command(name="vlock", aliases=["khoaphong"])
    async def voice_lock(self, ctx):
        """Khóa phòng thoại tạm không cho người mới tự vào."""
        vc = await self._require_temp_room(ctx)
        if not vc:
            return
        await vc.set_permissions(ctx.guild.default_role, connect=False)
        await ctx.reply("🔒 Đã **khóa** phòng thoại! Dùng `!vunlock` để mở lại.")

    @commands.command(name="vunlock", aliases=["mophong"])
    async def voice_unlock(self, ctx):
        """Mở khóa phòng thoại tạm cho mọi người vào lại."""
        vc = await self._require_temp_room(ctx)
        if not vc:
            return
        await vc.set_permissions(ctx.guild.default_role, connect=True)
        await ctx.reply("🔓 Đã **mở khóa** phòng thoại!")

    # ------------------------------------------------------------------ HOYOVERSE GIFTCODE & RESET
    @commands.command(name="hoyoreset", aliases=["resetgame", "lichgame"])
    async def hoyo_reset(self, ctx):
        """Xem đồng hồ đếm ngược Reset Ngày / Tuần / Tháng của Genshin, HSR, ZZZ (Asia)."""
        resets = compute_hoyo_resets()
        d_ts, w_ts, m_ts = resets["daily"], resets["weekly"], resets["monthly"]
        embed = discord.Embed(
            title="⏳ Đồng Hồ Reset HoYoverse (Server Asia • 03:00 UTC+7)",
            description="Thời gian hiển thị tự động quy đổi theo đồng hồ thiết bị của cậu:",
            color=0x8ACBEB,
        )
        embed.add_field(
            name="☀️ Reset Ngày (Nhiệm vụ / Nhựa / Điểm danh)",
            value=f"<t:{d_ts}:R> — <t:{d_ts}:F>",
            inline=False,
        )
        embed.add_field(
            name="⚔️ Reset Tuần (Boss Tuần / La Hoàn / Vũ Trụ Mô Phỏng)",
            value=f"<t:{w_ts}:R> — <t:{w_ts}:F>",
            inline=False,
        )
        embed.add_field(
            name="🌙 Reset Tháng (Cửa Hàng Tinh Huy / Quà Tháng)",
            value=f"<t:{m_ts}:R> — <t:{m_ts}:F>",
            inline=False,
        )
        embed.set_footer(text="Áp dụng cho Genshin Impact, Honkai: Star Rail & Zenless Zone Zero (Asia)")
        await ctx.reply(embed=embed)

    @commands.command(name="checkcode")
    @commands.is_owner()
    async def manual_check_giftcodes(self, ctx):
        """[Chỉ chủ bot] Quét kiểm tra Giftcode mới của cả 3 game ngay lập tức."""
        async with ctx.typing():
            found = await self.poll_new_giftcodes()
        if not found:
            await ctx.reply("✅ Đã quét xong 3 game (**Genshin, HSR, ZZZ**) — chưa có Giftcode mới nào kể từ lần ghi nhận gần nhất.")
            return
        summary = ", ".join(f"{HOYO_GAME_META[k]['title']}: **{len(v)} code mới**" for k, v in found.items())
        await ctx.reply(f"🎁 Đã phát hiện và gửi thông báo: {summary}!")

    @manual_check_giftcodes.error
    async def manual_check_giftcodes_error(self, ctx, error):
        if isinstance(error, commands.NotOwner):
            await ctx.reply("🌸 Lệnh `!checkcode` chỉ dành riêng cho chủ sở hữu bot thôi cậu nhé!")

    @commands.command(name="giftcode", aliases=["code", "redeem"])
    async def hoyo_giftcode(self, ctx, game: str = "gs"):
        """Xem danh sách Giftcode còn hạn: `!giftcode [gs|hsr|zzz]`"""
        key = HOYO_GAME_ALIASES.get(game.strip().lower())
        if not key:
            await ctx.reply("🎁 Chọn game hợp lệ: `!giftcode gs` (Genshin), `!giftcode hsr` (Star Rail), hoặc `!giftcode zzz` (Zenless Zone Zero).")
            return

        async with ctx.typing():
            try:
                session = await self._get_http_session()
                codes = await fetch_giftcodes(session, key)
            except Exception as err:
                logger.error(f"Lỗi lấy giftcode {key}: {err}")
                await ctx.reply("❌ Tạm thời chưa kết nối được tới máy chủ danh sách Giftcode, cậu thử lại sau nhé!")
                return

        embed = build_giftcode_embed(key, codes, is_new_alert=False)
        view = GiftcodeSwitchView(self, key)
        await ctx.reply(embed=embed, view=view)

    # ------------------------------------------------------------------ TRÍ NHỚ DÀI HẠN
    @commands.command(name="remember", aliases=["nho"])
    async def remember(self, ctx, *, fact: Optional[str] = None):
        """Lưu 1 mẩu trí nhớ dài hạn về cậu: `!remember tớ thích nhạc Đạt Ka`."""
        from core.guardrails import build_refusal_reply, check_safety_and_scope

        content = (fact or "").strip()
        if not content:
            await ctx.reply("🧠 Dùng: `!remember <điều muốn Ayaka nhớ>` (VD: `!remember tớ main Ayaka ở Genshin`).")
            return
        block = check_safety_and_scope(content)
        if block is not None:
            _, msg = build_refusal_reply(block.category)
            await ctx.reply(msg)
            return
        res = await db_manager.add_user_memory(str(ctx.author.id), content)
        if res.get("success"):
            if res.get("duplicate"):
                await ctx.reply(f"🌸 Tớ vẫn đang nhớ điều đó rồi nè: **{res['fact']}**")
            else:
                await ctx.reply(f"🌸 Tớ đã ghi nhớ vào sổ tay rồi nha: **{res['fact']}** (`#{res['id']}`)")
        else:
            await ctx.reply(f"❌ {res.get('msg') or 'Không thể lưu trí nhớ lúc này.'}")

    @commands.command(name="memories", aliases=["trinho"])
    async def memories(self, ctx):
        """Xem các mẩu trí nhớ dài hạn Ayaka đang lưu về cậu."""
        items = await db_manager.get_user_memories(str(ctx.author.id), limit=25)
        if not items:
            await ctx.reply("🧠 Tớ chưa có ghi chú trí nhớ nào về cậu cả. Dùng `!remember <nội dung>` nhé!")
            return
        lines = [f"**`#{it['id']}`** — {it['fact']}" for it in items]
        embed = discord.Embed(
            title=f"🧠 Trí Nhớ Dài Hạn Về {ctx.author.display_name}",
            description="\n".join(lines),
            color=0x8ACBEB,
        )
        embed.set_footer(text="Dùng !forget <ID hoặc từ khóa> để xóa ghi nhớ")
        await ctx.reply(embed=embed)

    @commands.command(name="forget", aliases=["quen"])
    async def forget(self, ctx, *, target: Optional[str] = None):
        """Xóa ghi nhớ dài hạn theo ID hoặc từ khóa: `!forget <ID|từ khóa>`."""
        raw = (target or "").strip()
        if not raw:
            await ctx.reply("🍃 Dùng: `!forget <ID hoặc từ khóa>` (xem danh sách bằng `!memories`).")
            return
        res = await db_manager.delete_user_memory(str(ctx.author.id), raw)
        deleted = int(res.get("deleted") or 0)
        if deleted > 0:
            await ctx.reply(f"🍃 Tớ đã xóa **{deleted}** ghi nhớ khớp với `{raw}` rồi nhé!")
        else:
            await ctx.reply(f"Tớ không tìm thấy ghi nhớ nào khớp với `{raw}`.")


async def setup(bot):
    await bot.add_cog(ServerCog(bot))
