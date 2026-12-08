import discord
from discord.ext import commands
import math
import random
import asyncio
import logging
from io import BytesIO
from typing import Any, Optional, TypedDict, Union
from PIL import Image, ImageDraw

from core.card_utils import load_font
from data.shop_items import SHOP_PETS

logger = logging.getLogger("AyakaMinigame")

PRIMO = "💎"
COLOR_WIN = 0x7ED6A8
COLOR_LOSE = 0xE57A8C
COLOR_DRAW = 0xF2D27A
COLOR_INFO = 0x8ACBEB

WIN_LINES = [
    "Ồ, vận may hôm nay đứng về phía cậu rồi đó! ✨",
    "Quả là có duyên với thần may mắn của Inazuma nhỉ~ 🌸",
    "Tớ phải học hỏi cậu bí quyết này mới được! ❄️",
    "Hihi, Ayaka xin chúc mừng cậu nhé! 🎐",
]
LOSE_LINES = [
    "Đừng buồn nhé, ván sau chắc chắn sẽ may mắn hơn mà! ❄️",
    "Ưm... hôm nay vận may hơi bướng bỉnh một chút thôi~",
    "Tớ tin là cậu sẽ gỡ lại được ngay thôi! 🌸",
    "Thắng thua là chuyện thường tình của kiếm sĩ, cậu đừng nản nhé! 🍵",
]
DRAW_LINES = [
    "Ồ, tâm ý tương thông rồi! Chúng ta hòa nhau nhé~ 🌸",
    "Cùng một suy nghĩ luôn này, thú vị thật đó! ❄️",
]


class MinigameCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        self._user_locks = {}

    def _get_user_lock(self, user_id: str) -> asyncio.Lock:
        uid = str(user_id)
        lock = self._user_locks.get(uid)
        if lock is None:
            lock = asyncio.Lock()
            self._user_locks[uid] = lock
        return lock

    async def get_primos(self, user_id: str) -> int:
        if not self.db.pool: return 0
        async with self.db.pool.acquire() as db:
            row = await db.fetchrow("SELECT primogems FROM users WHERE user_id = $1", str(user_id))
            return row['primogems'] if row else 0

    async def update_primos(self, user_id: str, amount: int) -> int:
        """Cộng/trừ Nguyên Thạch, tạo user nếu chưa có. Trả về số dư mới."""
        if not self.db.pool: return 0
        async with self.db.pool.acquire() as db:
            row = await db.fetchrow('''
                INSERT INTO users (user_id, primogems) VALUES ($2, GREATEST($1, 0))
                ON CONFLICT (user_id) DO UPDATE SET primogems = GREATEST(users.primogems + $1, 0)
                RETURNING primogems
            ''', amount, str(user_id))
            return row['primogems'] if row else 0

    async def apply_bet_outcome(self, user_id: str, bet: int, raw_delta: int) -> dict[str, Any]:
        """Áp dụng buff Bùa Hộ Mệnh (hoàn 50% khi thua) / Cỏ 4 Lá (+25% khi thắng) và cập nhật số dư."""
        uid = str(user_id)
        final_delta = raw_delta
        buff_note = ""

        if raw_delta < 0 and hasattr(self.db, "consume_buff"):
            if await self.db.consume_buff(uid, "buff_shield"):
                refund = abs(raw_delta) // 2
                final_delta = raw_delta + refund
                buff_note = f"🛡️ **Bùa Hộ Mệnh** đã kích hoạt, hoàn lại **{refund:,}** {PRIMO}!"
        elif raw_delta > 0 and hasattr(self.db, "consume_buff"):
            if await self.db.consume_buff(uid, "buff_clover"):
                bonus = max(1, int(round(raw_delta * 0.25)))
                final_delta = raw_delta + bonus
                buff_note = f"🍀 **Cỏ 4 Lá** đã kích hoạt, thưởng thêm **+{bonus:,}** {PRIMO}!"

        balance = await self.update_primos(uid, final_delta) if final_delta != 0 else await self.get_primos(uid)
        return {"balance": balance, "final_delta": final_delta, "buff_note": buff_note}

    async def validate_bet(self, ctx, bet: int, usage: str) -> bool:
        if bet <= 0:
            await ctx.reply(embed=discord.Embed(
                description=f"🌸 Cậu muốn cược bao nhiêu Nguyên Thạch nè?\nCách dùng: `{usage}`",
                color=COLOR_INFO))
            return False
        primos = await self.get_primos(str(ctx.author.id))
        if primos < bet:
            await ctx.reply(embed=discord.Embed(
                description=f"💧 Túi của cậu chỉ còn **{primos:,}** {PRIMO}, chưa đủ để cược **{bet:,}** {PRIMO} đâu.\n"
                            f"Dùng `!daily` để nhận thêm Nguyên Thạch nhé!",
                color=COLOR_LOSE))
            return False
        return True

    # ------------------------------------------------------------------ COINFLIP
    @commands.command(name="coinflip", aliases=["cf", "tungdongxu"])
    async def coinflip(self, ctx, bet: int = 0, side: Optional[str] = None):
        """!coinflip <cược> [sấp/ngửa]"""
        if not await self.validate_bet(ctx, bet, "!coinflip 10 [sấp/ngửa]"):
            return
        view = CoinflipView(self, ctx.author, bet)
        chosen = CoinflipView.parse_side(side)
        if chosen:
            msg = await ctx.reply(embed=CoinflipView.spinning_embed(ctx.author, bet, chosen, 0))
            view.message = msg
            await view.flip(chosen, msg=msg)
        else:
            embed = discord.Embed(
                title="🪙 Tung Đồng Xu",
                description=f"Ayaka đã cầm sẵn đồng xu rồi nè~\nCậu đoán mặt nào sẽ ngửa lên? (Cược **{bet:,}** {PRIMO})",
                color=COLOR_INFO)
            embed.set_footer(text="Cậu có 30 giây để chọn")
            view.message = await ctx.reply(embed=embed, view=view)

    # ------------------------------------------------------------------ RPS
    @commands.command(name="rps", aliases=["oantuti"])
    async def rps(self, ctx, bet: int = 0):
        """!rps <cược>"""
        if not await self.validate_bet(ctx, bet, "!rps 10"):
            return
        view = RPSView(self, ctx.author, bet)
        view.message = await ctx.reply(embed=RPSView.intro_embed(bet), view=view)

    # ------------------------------------------------------------------ WHEEL
    @commands.command(name="wheel", aliases=["vongquay", "quayso", "spin"])
    async def wheel(self, ctx, bet: int = 0):
        """!wheel <cược> - Vòng quay may mắn đa hệ số kèm ảnh GIF động."""
        if not await self.validate_bet(ctx, bet, "!wheel 50"):
            return
        await self.run_wheel_spin(ctx.author, bet, reply_target=ctx)

    async def run_wheel_spin(
        self,
        user: Union[discord.Member, discord.User],
        bet: int,
        reply_target: Optional[commands.Context] = None,
        followup_target: Optional[discord.Webhook] = None,
    ):
        async with self._get_user_lock(str(user.id)):
            primos = await self.get_primos(str(user.id))
            if primos < bet:
                msg = f"💧 Túi của cậu chỉ còn **{primos:,}** {PRIMO}, không đủ cược **{bet:,}** {PRIMO} đâu."
                if followup_target is not None:
                    await followup_target.send(msg, ephemeral=True)
                elif reply_target is not None:
                    await reply_target.reply(msg)
                return

            weights = [s["weight"] for s in WHEEL_SEGMENTS]
            target_idx = random.choices(range(len(WHEEL_SEGMENTS)), weights=weights, k=1)[0]
            seg = WHEEL_SEGMENTS[target_idx]

            gif_bytes = await asyncio.get_running_loop().run_in_executor(None, render_wheel_gif, target_idx)
            payout = int(round(bet * seg["mult"]))
            raw_delta = payout - bet
            outcome = await self.apply_bet_outcome(str(user.id), bet, raw_delta)
            final_delta = outcome["final_delta"]

            if final_delta > 0:
                title, color = f"🎡 Vòng Quay May Mắn — Trúng {seg['label']}!", COLOR_WIN
                change_str = f"+{final_delta:,} {PRIMO}"
            elif final_delta == 0:
                title, color = f"🎡 Vòng Quay May Mắn — Vào ô {seg['label']}", COLOR_DRAW
                change_str = f"0 {PRIMO} (Hòa vốn)"
            else:
                title, color = f"🎡 Vòng Quay May Mắn — Rơi vào {seg['label']}", COLOR_LOSE
                change_str = f"-{abs(final_delta):,} {PRIMO}"

            desc = f"Kết quả: **{seg['label']}** ({seg['desc']})"
            if outcome["buff_note"]:
                desc += f"\n{outcome['buff_note']}"

            embed = discord.Embed(title=title, description=desc, color=color)
            embed.add_field(name="Tiền cược", value=f"**{bet:,}** {PRIMO}", inline=True)
            embed.add_field(name="Biến động", value=f"**{change_str}**", inline=True)
            embed.set_image(url="attachment://wheel.gif")
            embed.set_footer(text=f"Số dư hiện tại: {outcome['balance']:,} Nguyên Thạch")

            wheel_file = discord.File(BytesIO(gif_bytes), filename="wheel.gif")
            again_view = PlayAgainView(self, user, bet, "wheel")
            if followup_target is not None:
                await followup_target.send(embed=embed, file=wheel_file, view=again_view)
            elif reply_target is not None:
                await reply_target.reply(embed=embed, file=wheel_file, view=again_view)

    # ------------------------------------------------------------------ CARO 5x5
    @commands.command(name="caro", aliases=["tictactoe", "xo", "co"])
    async def caro(self, ctx, target: Optional[str] = None, bet: int = 0):
        """!caro [@đối_thủ] [cược] - Cờ Caro 5x5 thắng 4 ô bằng nút bấm."""
        opponent = None
        parsed_bet = bet

        if target is not None:
            if target.isdigit():
                parsed_bet = int(target)
            else:
                try:
                    opponent = await commands.MemberConverter().convert(ctx, target)
                except commands.BadArgument:
                    await ctx.reply("🎮 Cách dùng: `!caro [cược]` (chơi với Ayaka) hoặc `!caro @bạn [cược]` (thách đấu bạn bè).")
                    return

        if parsed_bet < 0:
            await ctx.reply("❌ Tiền cược không được âm cậu nhé!")
            return

        if opponent is not None:
            if opponent.bot:
                await ctx.reply("🌸 Muốn đấu với tớ thì cậu chỉ cần gõ `!caro` hoặc `!caro <cược>` thôi là được nha~")
                return
            if opponent.id == ctx.author.id:
                await ctx.reply("💧 Cậu không thể tự thách đấu chính mình được đâu! Gõ `!caro` để đấu với Ayaka nhé.")
                return

        if parsed_bet > 0:
            p1_primos = await self.get_primos(str(ctx.author.id))
            if p1_primos < parsed_bet:
                await ctx.reply(f"💧 Túi của cậu chỉ còn **{p1_primos:,}** {PRIMO}, chưa đủ để cược **{parsed_bet:,}** {PRIMO}.")
                return
            if opponent is not None:
                p2_primos = await self.get_primos(str(opponent.id))
                if p2_primos < parsed_bet:
                    await ctx.reply(f"💧 {opponent.mention} chỉ còn **{p2_primos:,}** {PRIMO}, chưa đủ để nhận kèo **{parsed_bet:,}** {PRIMO}.")
                    return

        if opponent is None:
            view = CaroBoardView(self, ctx.author, None, parsed_bet)
            view.message = await ctx.reply(embed=view.build_embed(), view=view)
        else:
            challenge = CaroChallengeView(self, ctx.author, opponent, parsed_bet)
            bet_txt = f" với mức cược **{parsed_bet:,}** {PRIMO}" if parsed_bet > 0 else " (giao hữu không cược)"
            embed = discord.Embed(
                title="⚔️ Lời Thách Đấu Cờ Caro 5×5",
                description=f"{ctx.author.mention} thách đấu {opponent.mention}{bet_txt}!\nAi xếp được **4 quân thẳng hàng** (ngang, dọc, chéo) trước sẽ thắng.",
                color=COLOR_INFO,
            )
            embed.set_footer(text=f"{opponent.display_name} có 60 giây để chấp nhận")
            challenge.message = await ctx.reply(embed=embed, view=challenge)

    # ------------------------------------------------------------------ TRIVIA
    @commands.command(name="trivia", aliases=["dovui"])
    async def trivia(self, ctx):
        q = random.choice(TRIVIA_QUESTIONS)
        opts = list(q["opts"])
        correct_text = opts[0]  # đáp án đúng luôn đặt ở vị trí đầu trong ngân hàng câu hỏi
        random.shuffle(opts)
        correct_index = opts.index(correct_text)

        view = TriviaView(self, opts, correct_index, reward=TRIVIA_REWARD)
        view.question = q
        view.message = await ctx.reply(embed=view.build_embed(q), view=view)


# ====================================================================== VIEWS
class BaseGameView(discord.ui.View):
    def __init__(self, cog, user, bet, timeout=30):
        super().__init__(timeout=timeout)
        self.cog = cog
        self.user = user
        self.bet = bet
        self.message = None
        self.finished = False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user.id:
            await interaction.response.send_message("🌸 Ván này là của người khác rồi, cậu tự mở ván mới nhé!", ephemeral=True)
            return False
        return True

    def disable_all(self):
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True

    async def on_timeout(self):
        if self.finished or not self.message:
            return
        self.disable_all()
        try:
            embed = self.message.embeds[0] if self.message.embeds else discord.Embed()
            embed.set_footer(text="⌛ Hết giờ rồi, ván này bị hủy và không mất Nguyên Thạch nào cả.")
            await self.message.edit(embed=embed, view=self)
        except Exception:
            pass


class PlayAgainView(discord.ui.View):
    def __init__(self, cog, user, bet, game: str):
        super().__init__(timeout=60)
        self.cog, self.user, self.bet, self.game = cog, user, bet, game

    @discord.ui.button(label="Chơi lại", emoji="🔁", style=discord.ButtonStyle.secondary)
    async def again(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user.id:
            return await interaction.response.send_message("🌸 Cậu gõ lệnh để mở ván riêng nhé!", ephemeral=True)
        primos = await self.cog.get_primos(str(self.user.id))
        if primos < self.bet:
            return await interaction.response.send_message(
                f"💧 Cậu chỉ còn **{primos:,}** {PRIMO}, không đủ cược **{self.bet:,}** {PRIMO} nữa rồi.", ephemeral=True)
        button.disabled = True
        await interaction.response.edit_message(view=self)
        if self.game == "rps":
            view = RPSView(self.cog, self.user, self.bet)
            view.message = await interaction.followup.send(embed=RPSView.intro_embed(self.bet), view=view, wait=True)
        elif self.game == "wheel":
            await self.cog.run_wheel_spin(self.user, self.bet, followup_target=interaction.followup)
        else:
            view = CoinflipView(self.cog, self.user, self.bet)
            embed = discord.Embed(title="🪙 Tung Đồng Xu",
                                  description=f"Ván mới nè! Cậu đoán mặt nào? (Cược **{self.bet:,}** {PRIMO})",
                                  color=COLOR_INFO)
            view.message = await interaction.followup.send(embed=embed, view=view, wait=True)


class CoinflipView(BaseGameView):
    SIDES = {"Sấp": "🌑", "Ngửa": "🌕"}

    @staticmethod
    def parse_side(side):
        if not side: return None
        s = side.lower()
        if s in ("sấp", "sap", "s", "tails", "t"): return "Sấp"
        if s in ("ngửa", "ngua", "n", "heads", "h"): return "Ngửa"
        return None

    @staticmethod
    def spinning_embed(user, bet, chosen, frame):
        frames = ["🪙 ⤴️  Đồng xu bay vút lên không trung...", "🪙 🔄  Đang xoay tít...", "🪙 ⤵️  Sắp rơi xuống rồi..."]
        embed = discord.Embed(title="🪙 Tung Đồng Xu", description=frames[frame % len(frames)], color=COLOR_INFO)
        embed.add_field(name="Cậu chọn", value=f"{CoinflipView.SIDES[chosen]} **{chosen}**")
        embed.add_field(name="Tiền cược", value=f"**{bet:,}** {PRIMO}")
        return embed

    async def flip(self, chosen: str, interaction: Optional[discord.Interaction] = None, msg: Optional[discord.Message] = None):
        self.finished = True
        self.disable_all()
        self.stop()

        async def edit(**kw):
            if interaction is not None:
                await interaction.edit_original_response(**kw)
            elif msg is not None:
                await msg.edit(**kw)

        for frame in range(3):
            await edit(embed=self.spinning_embed(self.user, self.bet, chosen, frame), view=None)
            await asyncio.sleep(0.8)

        # Kiểm tra lại số dư lúc chốt kết quả (tránh cược vượt số dư khi mở nhiều ván)
        if await self.cog.get_primos(str(self.user.id)) < self.bet:
            return await edit(embed=discord.Embed(description="💧 Số dư không còn đủ để cược nữa, ván này bị hủy nhé.", color=COLOR_LOSE))

        result = random.choice(list(self.SIDES))
        win = result == chosen
        outcome = await self.cog.apply_bet_outcome(str(self.user.id), self.bet, self.bet if win else -self.bet)
        final_delta = outcome["final_delta"]

        desc = random.choice(WIN_LINES if win else LOSE_LINES)
        if outcome["buff_note"]:
            desc += f"\n{outcome['buff_note']}"

        embed = discord.Embed(
            title="🎉 Đoán trúng rồi!" if win else "💧 Tiếc quá, trật mất rồi...",
            description=desc,
            color=COLOR_WIN if win else COLOR_LOSE)
        embed.add_field(name="Cậu chọn", value=f"{self.SIDES[chosen]} **{chosen}**")
        embed.add_field(name="Kết quả", value=f"{self.SIDES[result]} **{result}**")
        embed.add_field(name="Nguyên Thạch", value=f"**{'+' if final_delta >= 0 else ''}{final_delta:,}** {PRIMO}")
        embed.set_footer(text=f"Số dư hiện tại: {outcome['balance']:,} Nguyên Thạch")
        await edit(embed=embed, view=PlayAgainView(self.cog, self.user, self.bet, "coinflip"))

    @discord.ui.button(label="Sấp", emoji="🌑", style=discord.ButtonStyle.primary)
    async def btn_tails(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        await self.flip("Sấp", interaction=interaction)

    @discord.ui.button(label="Ngửa", emoji="🌕", style=discord.ButtonStyle.primary)
    async def btn_heads(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        await self.flip("Ngửa", interaction=interaction)


class RPSView(BaseGameView):
    EMOJI = {"Kéo": "✌️", "Búa": "✊", "Bao": "🖐️"}
    BEATS = {"Kéo": "Bao", "Búa": "Kéo", "Bao": "Búa"}

    @staticmethod
    def intro_embed(bet):
        embed = discord.Embed(
            title="✌️ Oẳn Tù Tì cùng Ayaka",
            description=f"Ayaka đã sẵn sàng rồi đó~ Cậu ra gì nào?\nCược: **{bet:,}** {PRIMO}",
            color=COLOR_INFO)
        embed.set_footer(text="Cậu có 30 giây để chọn")
        return embed

    async def play_round(self, interaction: discord.Interaction, user_choice: str):
        self.finished = True
        self.disable_all()
        self.stop()
        await interaction.response.defer()

        if await self.cog.get_primos(str(self.user.id)) < self.bet:
            return await interaction.edit_original_response(
                embed=discord.Embed(description="💧 Số dư không còn đủ để cược nữa, ván này bị hủy nhé.", color=COLOR_LOSE), view=None)

        ayaka_choice = random.choice(list(self.EMOJI))
        if user_choice == ayaka_choice:
            title, line, color, delta = "🤝 Hòa nhau!", random.choice(DRAW_LINES), COLOR_DRAW, 0
        elif self.BEATS[user_choice] == ayaka_choice:
            title, line, color, delta = "🎉 Cậu thắng rồi!", random.choice(WIN_LINES), COLOR_WIN, self.bet
        else:
            title, line, color, delta = "💧 Ayaka thắng mất rồi~", random.choice(LOSE_LINES), COLOR_LOSE, -self.bet

        outcome = await self.cog.apply_bet_outcome(str(self.user.id), self.bet, delta)
        final_delta = outcome["final_delta"]
        if outcome["buff_note"]:
            line += f"\n{outcome['buff_note']}"

        embed = discord.Embed(title=title, description=line, color=color)
        embed.add_field(name="Cậu", value=f"{self.EMOJI[user_choice]} **{user_choice}**")
        embed.add_field(name="⚔️", value="\u200b")
        embed.add_field(name="Ayaka", value=f"{self.EMOJI[ayaka_choice]} **{ayaka_choice}**")
        change = "không đổi" if final_delta == 0 else f"{'+' if final_delta > 0 else ''}{final_delta:,} {PRIMO}"
        embed.add_field(name="Nguyên Thạch", value=f"**{change}**", inline=False)
        embed.set_footer(text=f"Số dư hiện tại: {outcome['balance']:,} Nguyên Thạch")
        await interaction.edit_original_response(embed=embed, view=PlayAgainView(self.cog, self.user, self.bet, "rps"))

    @discord.ui.button(label="Kéo", style=discord.ButtonStyle.primary, emoji="✌️")
    async def btn_scissors(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.play_round(interaction, "Kéo")

    @discord.ui.button(label="Búa", style=discord.ButtonStyle.primary, emoji="✊")
    async def btn_rock(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.play_round(interaction, "Búa")

    @discord.ui.button(label="Bao", style=discord.ButtonStyle.primary, emoji="🖐️")
    async def btn_paper(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.play_round(interaction, "Bao")


class TriviaView(discord.ui.View):
    """Ai trong kênh cũng trả lời được, mỗi người 1 lần, người đúng đầu tiên nhận thưởng."""
    LABELS = ["A", "B", "C", "D"]

    def __init__(self, cog, options, correct_index, reward):
        super().__init__(timeout=TRIVIA_TIMEOUT)
        self.cog = cog
        self.options = options
        self.correct_index = correct_index
        self.reward = reward
        self.answered_users = set()
        self.wrong_users = []
        self.winner = None
        self.message = None
        self.question = None
        for i, _ in enumerate(options):
            btn = discord.ui.Button(label=self.LABELS[i], style=discord.ButtonStyle.secondary)
            btn.callback = self.make_callback(i)
            self.add_item(btn)

    def build_embed(self, q, footer=None, color=COLOR_INFO):
        game_icon = {"Genshin Impact": "🌍", "Honkai: Star Rail": "🚂", "Zenless Zone Zero": "📼", "Honkai Impact 3rd": "⚔️"}
        embed = discord.Embed(
            title="🧠 Đố Vui HoYoverse",
            description=f"{game_icon.get(q['game'], '🎮')} *{q['game']}*\n\n**{q['q']}**\n\n" +
                        "\n".join(f"**{self.LABELS[i]}.** {opt}" for i, opt in enumerate(self.options)),
            color=color)
        embed.set_footer(text=footer or f"Ai trả lời đúng đầu tiên nhận {self.reward} Nguyên Thạch • Mỗi người 1 lượt • {TRIVIA_TIMEOUT} giây")
        return embed

    def reveal(self):
        for i, item in enumerate(self.children):
            if isinstance(item, discord.ui.Button):
                item.disabled = True
                if i == self.correct_index:
                    item.style = discord.ButtonStyle.success

    def make_callback(self, index):
        async def callback(interaction: discord.Interaction):
            if self.winner:
                return await interaction.response.send_message("⌛ Câu này đã có người trả lời đúng rồi!", ephemeral=True)
            if interaction.user.id in self.answered_users:
                return await interaction.response.send_message("🌸 Mỗi người chỉ được trả lời một lần thôi nha~", ephemeral=True)
            self.answered_users.add(interaction.user.id)

            if index != self.correct_index:
                self.wrong_users.append(interaction.user.display_name)
                return await interaction.response.send_message(
                    f"💧 Đáp án **{self.LABELS[index]}** chưa đúng rồi, tiếc quá!", ephemeral=True)

            self.winner = interaction.user
            self.reveal()
            self.stop()
            answer = f"{self.LABELS[self.correct_index]}. {self.options[self.correct_index]}"
            embed = self.build_embed(
                self.question,
                footer=f"Đáp án: {answer}",
                color=COLOR_WIN)
            embed.add_field(name="🎉 Người chiến thắng",
                            value=f"{interaction.user.mention} trả lời chính xác và nhận **{self.reward}** {PRIMO}!")
            await interaction.response.edit_message(embed=embed, view=self)
            try:
                pet_bonus = 0
                pet_name = ""
                if hasattr(self.cog.db, "get_user_profile"):
                    prof = await self.cog.db.get_user_profile(str(interaction.user.id)) or {}
                    pet_info = SHOP_PETS.get(prof.get("equipped_pet") or "", {})
                    pet_bonus = int(pet_info.get("trivia_bonus", 0) or 0)
                    pet_name = pet_info.get("name", "")
                await self.cog.update_primos(str(interaction.user.id), self.reward + pet_bonus)
                if pet_bonus > 0 and pet_name:
                    await interaction.followup.send(
                        f"🐾 Thú cưng **{pet_name}** vừa thưởng thêm **+{pet_bonus} {PRIMO}** cho {interaction.user.mention}!",
                        ephemeral=True,
                    )
            except Exception as e:
                logger.error(f"Lỗi cộng thưởng trivia: {e}")
        return callback

    async def on_timeout(self):
        if self.winner or not self.message:
            return
        self.reveal()
        answer = f"{self.LABELS[self.correct_index]}. {self.options[self.correct_index]}"
        embed = self.build_embed(self.question, footer=f"⌛ Hết giờ! Đáp án đúng là: {answer}", color=COLOR_LOSE)
        if self.wrong_users:
            embed.add_field(name="Đã thử sức", value=", ".join(self.wrong_users[:10]))
        try:
            await self.message.edit(embed=embed, view=self)
        except Exception:
            pass


class WheelSegment(TypedDict):
    label: str
    mult: float
    weight: int
    color: tuple[int, int, int]
    desc: str


WHEEL_SEGMENTS: list[WheelSegment] = [
    {"label": "x0", "mult": 0.0, "weight": 26, "color": (72, 82, 112), "desc": "Mất cược"},
    {"label": "x1.5", "mult": 1.5, "weight": 20, "color": (92, 178, 224), "desc": "Lời 1.5x"},
    {"label": "x0.5", "mult": 0.5, "weight": 18, "color": (235, 168, 92), "desc": "Hoàn nửa x0.5"},
    {"label": "x2", "mult": 2.0, "weight": 13, "color": (106, 204, 152), "desc": "Nhân đôi x2"},
    {"label": "x0", "mult": 0.0, "weight": 12, "color": (90, 98, 130), "desc": "Trượt nhẹ"},
    {"label": "x1", "mult": 1.0, "weight": 10, "color": (162, 148, 232), "desc": "Hoàn vốn x1"},
    {"label": "x3", "mult": 3.0, "weight": 5, "color": (240, 115, 158), "desc": "Trúng lớn x3"},
    {"label": "x5", "mult": 5.0, "weight": 2, "color": (245, 198, 62), "desc": "JACKPOT x5"},
]


def render_wheel_gif(target_index: int) -> bytes:
    """Vẽ vòng quay may mắn 8 ô bằng Pillow và xuất ảnh GIF động quay chậm dần tới ô target_index."""
    size = 340
    top_pad = 26
    canvas_h = size + top_pad
    disc_hi = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(disc_hi)

    n = len(WHEEL_SEGMENTS)
    seg_deg = 360.0 / n
    pad = 14
    cx = cy = size
    r_label = size * 0.64
    font = load_font("Bold", 36)

    for i, seg in enumerate(WHEEL_SEGMENTS):
        start = i * seg_deg
        end = (i + 1) * seg_deg
        c = seg["color"]
        draw.pieslice((pad, pad, size * 2 - pad, size * 2 - pad), start=start, end=end, fill=(c[0], c[1], c[2], 255), outline=(255, 255, 255, 240), width=5)

        mid_rad = math.radians(start + seg_deg / 2.0)
        tx = cx + r_label * math.cos(mid_rad)
        ty = cy + r_label * math.sin(mid_rad)
        draw.text((tx + 2, ty + 2), seg["label"], font=font, fill=(20, 24, 48, 180), anchor="mm")
        draw.text((tx, ty), seg["label"], font=font, fill=(255, 255, 255, 255), anchor="mm")

    draw.ellipse((pad, pad, size * 2 - pad, size * 2 - pad), outline=(255, 226, 130, 255), width=10)
    draw.ellipse((cx - 44, cy - 44, cx + 44, cy + 44), fill=(42, 50, 96, 255), outline=(255, 255, 255, 255), width=6)
    draw.ellipse((cx - 14, cy - 14, cx + 14, cy + 14), fill=(255, 183, 197, 255))
    disc = disc_hi.resize((size, size), Image.Resampling.LANCZOS)

    mid_deg = (target_index + 0.5) * seg_deg
    final_angle = (mid_deg - 270.0) % 360.0
    total_spin = 720.0 + final_angle + random.uniform(-10.0, 10.0)

    frames = []
    durations = []
    num_frames = 22
    bg_color = (22, 27, 54, 255)
    ptr_x = size // 2

    for f in range(num_frames):
        p = f / (num_frames - 1)
        eased = 1.0 - (1.0 - p) ** 3
        angle = total_spin * eased

        rotated = disc.rotate(angle, resample=Image.Resampling.BICUBIC)
        frame = Image.new("RGBA", (size, canvas_h), bg_color)
        frame.alpha_composite(rotated, (0, top_pad))

        fd = ImageDraw.Draw(frame)
        fd.polygon(
            [(ptr_x - 14, 4), (ptr_x + 14, 4), (ptr_x, 32)],
            fill=(255, 88, 120, 255),
            outline=(255, 255, 255, 255),
        )
        frames.append(frame.convert("P", palette=Image.Palette.ADAPTIVE, colors=128))
        durations.append(2200 if f == num_frames - 1 else int(45 + 170 * (p ** 2)))

    out = BytesIO()
    frames[0].save(
        out,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=1,
        optimize=True,
    )
    return out.getvalue()


def check_caro_winner(board: list, size: int = 5, win_len: int = 4):
    """Kiểm tra thắng 4 ô liên tiếp trên bàn cờ Caro 5x5."""
    directions = ((0, 1), (1, 0), (1, 1), (1, -1))
    for r in range(size):
        for c in range(size):
            val = board[r * size + c]
            if val == 0:
                continue
            for dr, dc in directions:
                cells = [(r + dr * k, c + dc * k) for k in range(win_len)]
                if all(0 <= nr < size and 0 <= nc < size and board[nr * size + nc] == val for nr, nc in cells):
                    return val, {nr * size + nc for nr, nc in cells}
    return None, set()


def pick_caro_ai_move(board: list, ai_val: int = 2, human_val: int = 1, size: int = 5) -> int:
    """Chọn nước đi thông minh cho Ayaka trên bàn cờ 5x5 (ưu tiên thắng ngay -> chặn 3 -> tấn công trung tâm)."""
    empty_cells = [idx for idx, v in enumerate(board) if v == 0]
    if not empty_cells:
        return -1

    for idx in empty_cells:
        board[idx] = ai_val
        win, _ = check_caro_winner(board, size=size, win_len=4)
        board[idx] = 0
        if win == ai_val:
            return idx

    for idx in empty_cells:
        board[idx] = human_val
        win, _ = check_caro_winner(board, size=size, win_len=4)
        board[idx] = 0
        if win == human_val:
            return idx

    best_score = -10**9
    best_idx = empty_cells[0]
    for idx in empty_cells:
        r, c = divmod(idx, size)
        score = 10 - (abs(r - 2) + abs(c - 2)) * 2
        for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
            for sign in (1, -1):
                nr, nc = r + dr * sign, c + dc * sign
                if 0 <= nr < size and 0 <= nc < size:
                    v = board[nr * size + nc]
                    if v == ai_val:
                        score += 6
                    elif v == human_val:
                        score += 5
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx


class CaroChallengeView(discord.ui.View):
    def __init__(self, cog: MinigameCog, p1: Union[discord.Member, discord.User], p2: discord.Member, bet: int):
        super().__init__(timeout=60)
        self.cog = cog
        self.p1 = p1
        self.p2 = p2
        self.bet = bet
        self.message = None
        self.handled = False

    @discord.ui.button(label="Chấp nhận thách đấu", emoji="✅", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.p2.id:
            return await interaction.response.send_message("🌸 Chỉ người được thách đấu mới có thể bấm đồng ý!", ephemeral=True)
        self.handled = True
        self.stop()

        if self.bet > 0:
            b1 = await self.cog.get_primos(str(self.p1.id))
            b2 = await self.cog.get_primos(str(self.p2.id))
            if b1 < self.bet or b2 < self.bet:
                return await interaction.response.edit_message(
                    embed=discord.Embed(description="💧 Một trong hai người không còn đủ Nguyên Thạch để vào kèo!", color=COLOR_LOSE),
                    view=None,
                )

        board_view = CaroBoardView(self.cog, self.p1, self.p2, self.bet)
        await interaction.response.edit_message(embed=board_view.build_embed(), view=board_view)
        board_view.message = interaction.message

    @discord.ui.button(label="Từ chối", emoji="❌", style=discord.ButtonStyle.danger)
    async def decline(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in (self.p1.id, self.p2.id):
            return await interaction.response.send_message("🌸 Đây là lời thách đấu của người khác nha!", ephemeral=True)
        self.handled = True
        self.stop()
        await interaction.response.edit_message(
            embed=discord.Embed(description=f"💨 {interaction.user.mention} đã từ chối/hủy ván Cờ Caro.", color=COLOR_DRAW),
            view=None,
        )

    async def on_timeout(self):
        if not self.handled and self.message:
            try:
                await self.message.edit(
                    embed=discord.Embed(description="⌛ Lời mời Cờ Caro đã hết hạn (60 giây).", color=COLOR_DRAW),
                    view=None,
                )
            except Exception:
                pass


class CaroBoardView(discord.ui.View):
    SIZE = 5

    def __init__(self, cog: MinigameCog, p1: Union[discord.Member, discord.User], p2: Optional[discord.Member] = None, bet: int = 0):
        super().__init__(timeout=120)
        self.cog = cog
        self.p1 = p1
        self.p2 = p2  # None => đấu với AI Ayaka
        self.bet = bet
        self.board = [0] * (self.SIZE * self.SIZE)
        self.turn = 1  # 1 = X (p1), 2 = O (p2 hoặc Ayaka)
        self.finished = False
        self.message = None
        self.status_note = ""

        for idx in range(self.SIZE * self.SIZE):
            r, c = divmod(idx, self.SIZE)
            btn = discord.ui.Button(label="·", style=discord.ButtonStyle.secondary, row=r)
            btn.callback = self._make_cell_callback(idx)
            self.add_item(btn)

    def build_embed(self, color=COLOR_INFO, winner_val: Optional[int] = None, draw: bool = False) -> discord.Embed:
        p2_label = self.p2.mention if self.p2 else "**Kamisato Ayaka (AI)**"
        bet_info = f" • Cược: **{self.bet:,}** {PRIMO}" if self.bet > 0 else " • Giao hữu"
        desc = f"❌ {self.p1.mention}  vs  ⭕ {p2_label}{bet_info}\n\n"
        if winner_val == 1:
            desc += f"🏆 **{self.p1.display_name} (❌) đã giành chiến thắng!**"
        elif winner_val == 2:
            name = self.p2.display_name if self.p2 else "Kamisato Ayaka"
            desc += f"🏆 **{name} (⭕) đã giành chiến thắng!**"
        elif draw:
            desc += "🤝 **Bàn cờ đã kín — Hai bên hòa nhau!**"
        else:
            cur = self.p1.mention if self.turn == 1 else p2_label
            mark = "❌" if self.turn == 1 else "⭕"
            desc += f"Lượt hiện tại: {mark} {cur}"

        if self.status_note:
            desc += f"\n{self.status_note}"

        embed = discord.Embed(title="⚔️ Cờ Caro 5×5 (Thắng 4 ô liên tiếp)", description=desc, color=color)
        embed.set_footer(text="Bấm trực tiếp vào ô trên bàn cờ • Hết giờ sau 120s không thao tác")
        return embed

    def _sync_buttons(self, winning_cells: Optional[set[int]] = None):
        win_set = winning_cells or set()
        for idx, item in enumerate(self.children):
            if not isinstance(item, discord.ui.Button):
                continue
            val = self.board[idx]
            if val == 1:
                item.label = "X"
                item.style = discord.ButtonStyle.success if idx in win_set else discord.ButtonStyle.primary
                item.disabled = True
            elif val == 2:
                item.label = "O"
                item.style = discord.ButtonStyle.success if idx in win_set else discord.ButtonStyle.danger
                item.disabled = True
            else:
                item.label = "·"
                item.style = discord.ButtonStyle.secondary
                item.disabled = self.finished

    def _make_cell_callback(self, idx: int):
        async def callback(interaction: discord.Interaction):
            if self.finished:
                return await interaction.response.send_message("Ván cờ đã kết thúc rồi cậu nhé!", ephemeral=True)

            expected_user_id = self.p1.id if self.turn == 1 else (self.p2.id if self.p2 else None)
            if interaction.user.id != expected_user_id:
                return await interaction.response.send_message("🌸 Chưa tới lượt của cậu hoặc đây là bàn cờ của người khác!", ephemeral=True)

            if self.board[idx] != 0:
                return await interaction.response.send_message("Ô này đã được đánh rồi!", ephemeral=True)

            self.board[idx] = self.turn
            winner, win_cells = check_caro_winner(self.board, size=self.SIZE, win_len=4)

            if winner:
                await self._finish_game(interaction, winner_val=winner, win_cells=win_cells)
                return
            if all(v != 0 for v in self.board):
                await self._finish_game(interaction, draw=True)
                return

            if self.p2 is None:
                # Lượt AI Ayaka đánh ngay lập tức
                ai_idx = pick_caro_ai_move(self.board, ai_val=2, human_val=1, size=self.SIZE)
                if ai_idx >= 0:
                    self.board[ai_idx] = 2
                    winner, win_cells = check_caro_winner(self.board, size=self.SIZE, win_len=4)
                    if winner:
                        await self._finish_game(interaction, winner_val=winner, win_cells=win_cells)
                        return
                    if all(v != 0 for v in self.board):
                        await self._finish_game(interaction, draw=True)
                        return
                self.turn = 1
            else:
                self.turn = 2 if self.turn == 1 else 1

            self._sync_buttons()
            await interaction.response.edit_message(embed=self.build_embed(), view=self)
        return callback

    async def _finish_game(
        self,
        interaction: discord.Interaction,
        winner_val: Optional[int] = None,
        draw: bool = False,
        win_cells: Optional[set[int]] = None,
    ):
        self.finished = True
        self.stop()
        self._sync_buttons(win_cells)

        if self.bet > 0 and not draw and winner_val in (1, 2):
            if self.p2 is None:
                raw_delta = self.bet if winner_val == 1 else -self.bet
                outcome = await self.cog.apply_bet_outcome(str(self.p1.id), self.bet, raw_delta)
                sign = "+" if outcome["final_delta"] >= 0 else ""
                self.status_note = f"💎 {self.p1.display_name}: **{sign}{outcome['final_delta']:,}** {PRIMO} (Số dư: {outcome['balance']:,})"
                if outcome["buff_note"]:
                    self.status_note += f"\n{outcome['buff_note']}"
            else:
                winner_member = self.p1 if winner_val == 1 else self.p2
                loser_member = self.p2 if winner_val == 1 else self.p1
                b_loser = await self.cog.get_primos(str(loser_member.id))
                if b_loser < self.bet:
                    self.status_note = f"⚠️ {loser_member.display_name} không còn đủ Nguyên Thạch, ván cược tự hủy chuyển tiền."
                else:
                    w_bal = await self.cog.update_primos(str(winner_member.id), self.bet)
                    await self.cog.update_primos(str(loser_member.id), -self.bet)
                    self.status_note = f"💎 {winner_member.mention} nhận **+{self.bet:,}** {PRIMO} từ {loser_member.mention} (Số dư: {w_bal:,})"

        color = COLOR_DRAW if draw else (COLOR_WIN if (winner_val == 1 or self.p2 is not None) else COLOR_LOSE)
        await interaction.response.edit_message(embed=self.build_embed(color=color, winner_val=winner_val, draw=draw), view=self)

    async def on_timeout(self):
        if self.finished or not self.message:
            return
        self.finished = True
        self._sync_buttons()
        self.status_note = "⌛ Ván cờ đã kết thúc do hết thời gian chờ (không trừ Nguyên Thạch)."
        try:
            await self.message.edit(embed=self.build_embed(color=COLOR_DRAW), view=self)
        except Exception:
            pass


# ====================================================================== DATA
TRIVIA_REWARD = 50
TRIVIA_TIMEOUT = 30

# Đáp án đúng luôn đặt ĐẦU TIÊN trong "opts" (sẽ được xáo trộn khi hiển thị)
TRIVIA_QUESTIONS = [
    {"game": "Genshin Impact", "q": "Vị thần cai quản quốc gia Inazuma là ai?", "opts": ["Raiden Shogun", "Venti", "Zhongli", "Nahida"]},
    {"game": "Genshin Impact", "q": "Anh trai của Kamisato Ayaka tên là gì?", "opts": ["Kamisato Ayato", "Thoma", "Kaedehara Kazuha", "Arataki Itto"]},
    {"game": "Genshin Impact", "q": "Danh xưng thần linh (Ma Thần) của Nham Thần Zhongli là gì?", "opts": ["Morax", "Barbatos", "Buer", "Focalors"]},
    {"game": "Genshin Impact", "q": "Venti là phong thần cai quản vùng đất nào?", "opts": ["Mondstadt", "Liyue", "Sumeru", "Fontaine"]},
    {"game": "Genshin Impact", "q": "Hu Tao sử dụng loại vũ khí nào trong chiến đấu?", "opts": ["Vũ khí cán dài", "Kiếm đơn", "Pháp khí", "Trọng kiếm"]},
    {"game": "Genshin Impact", "q": "Nguyên tố Vision của Kamisato Ayaka là gì?", "opts": ["Băng", "Thủy", "Phong", "Lôi"]},
    {"game": "Genshin Impact", "q": "Người bạn đồng hành bay lơ lửng luôn đi cùng Nhà Lữ Hành tên là gì?", "opts": ["Paimon", "Dainsleif", "Katheryne", "Timmie"]},
    {"game": "Genshin Impact", "q": "Đơn vị tiền tệ lưu hành phổ biến nhất khắp đại lục Teyvat là gì?", "opts": ["Mora", "Credit", "Dennies", "Coin"]},
    {"game": "Genshin Impact", "q": "Các Quan Chấp Hành (Harbingers) phục vụ dưới trướng tổ chức nào?", "opts": ["Fatui", "Đội Kỵ Sĩ Tây Phong", "Giáo Viện Sumeru", "Thất Tinh Liyue"]},
    {"game": "Genshin Impact", "q": "Diluc là chủ nhân của trang trại rượu nổi tiếng nào?", "opts": ["Tửu trang Dawn", "Quán Quà Của Thiên Sứ", "Quán Đuôi Mèo", "Trang trại Springvale"]},
    {"game": "Genshin Impact", "q": "Hu Tao là đường chủ đời thứ mấy của Vãng Sinh Đường?", "opts": ["Đời thứ 77", "Đời thứ 70", "Đời thứ 68", "Đời thứ 72"]},
    {"game": "Genshin Impact", "q": "Furina từng đóng vai trò là Thủy Thần của quốc gia nào?", "opts": ["Fontaine", "Inazuma", "Snezhnaya", "Natlan"]},
    {"game": "Genshin Impact", "q": "Mẹ ruột của cô bé Klee là ai?", "opts": ["Alice", "Rhinedottir", "Gold", "Nicole"]},
    {"game": "Genshin Impact", "q": "Thảo Thần hiện tại của vùng đất Sumeru có tôn hiệu là gì?", "opts": ["Kusanali", "Rukkhadevata", "Makoto", "Focalors"]},
    {"game": "Genshin Impact", "q": "Hỏa Thần của quốc gia chiến tranh Natlan có tên là gì?", "opts": ["Mavuika", "Xilonen", "Chasca", "Citlali"]},
    {"game": "Genshin Impact", "q": "Thẩm Phán Tối Cao của Tòa Án Fontaine là ai?", "opts": ["Neuvillette", "Wriothesley", "Clorinde", "Navia"]},
    {"game": "Genshin Impact", "q": "Pháo đài ngầm Meropide ở Fontaine do ai quản lý?", "opts": ["Wriothesley", "Neuvillette", "Sigewinne", "Lyney"]},
    {"game": "Genshin Impact", "q": "Hội Trưởng Đội Kỵ Sĩ Tây Phong hiện tại (đang đi viễn chinh) là ai?", "opts": ["Varka", "Jean", "Kaeya", "Albedo"]},
    {"game": "Genshin Impact", "q": "Tên quán trà bí mật do Hiệp Hội Yashiro quản lý tại Inazuma là gì?", "opts": ["Phòng Trà Komore", "Phòng Trà Yanshang", "Quán Trà Uyuu", "Quán Trà Kim Ngân"]},
    {"game": "Genshin Impact", "q": "Chú chó Shiba làm ông chủ quản lý tại Phòng Trà Komore tên là gì?", "opts": ["Taroumaru", "Kagari", "Komore", "Inu"]},
    {"game": "Genshin Impact", "q": "Ai là người sáng lập kiêm thủ lĩnh của Băng Đảng Arataki?", "opts": ["Arataki Itto", "Kuki Shinobu", "Heizou", "Thoma"]},
    {"game": "Genshin Impact", "q": "Đền Narukami tại Inazuma do ai làm Đại Pháp Chủ (Guuji)?", "opts": ["Yae Miko", "Raiden Ei", "Kujou Sara", "Kokomi"]},
    {"game": "Genshin Impact", "q": "Cố vấn quân sự kiêm Thánh Pháp Chủ của Đảo Watatsumi là ai?", "opts": ["Sangonomiya Kokomi", "Gorou", "Kazuha", "Beidou"]},
    {"game": "Genshin Impact", "q": "Con tàu chiến soái hạm của Thuyền Đội Nam Thập Tự tên là gì?", "opts": ["Tàu Alcor", "Tàu Pearl", "Tàu Waverider", "Tàu Liyue"]},
    {"game": "Genshin Impact", "q": "Người đứng đầu Thất Tinh Liyue giữ vị trí Thiên Quyền Tinh là ai?", "opts": ["Ningguang", "Keqing", "Ganyu", "Yelan"]},
    {"game": "Genshin Impact", "q": "Thư ký tổng vụ mẫn cán nghìn năm của Thất Tinh Liyue là ai?", "opts": ["Ganyu", "Yanfei", "Shenhe", "Xiangling"]},
    {"game": "Genshin Impact", "q": "Thủ hộ Dạ Xoa cuối cùng còn sót lại ở Liyue là ai?", "opts": ["Xiao", "Bosacius", "Menogias", "Indarias"]},
    {"game": "Genshin Impact", "q": "Bảo vật gia truyền mà Kaedehara Kazuha luôn mang theo khi rời Inazuma là gì?", "opts": ["Thanh kiếm Isshin và Vision trống", "Cây quạt tuyết", "Chiếc trâm cài tóc", "Sáo trúc"]},
    {"game": "Genshin Impact", "q": "Ai là Quan Chấp Hành Fatui đứng thứ 11 với mật danh 'Childe'?", "opts": ["Tartaglia", "Scaramouche", "Signora", "Dottore"]},
    {"game": "Genshin Impact", "q": "Cổ quốc đã sụp đổ 500 năm trước vì thảm họa vực sâu tên là gì?", "opts": ["Khaenri'ah", "Sal Vindagnyr", "Remuria", "Enkanomiya"]},
    {"game": "Genshin Impact", "q": "Danh xưng mà người dân Sumeru dùng để gọi Học Phái Kshahrewar là gì?", "opts": ["Diệu Luận Phái", "Tri Luận Phái", "Minh Luận Phái", "Tố Luận Phái"]},
    {"game": "Genshin Impact", "q": "Thần Thú đồng hành cùng đầu bếp Xiangling có tên là gì?", "opts": ["Guoba", "Ushi", "Yuegui", "Oz"]},
    {"game": "Genshin Impact", "q": "Tổ chức ngầm bảo vệ Mondstadt trong bóng tối của Diluc được gọi là gì?", "opts": ["Anh hùng bóng đêm", "Hiệp sĩ bóng đêm", "Thợ săn bóng đêm", "Hắc điệp"]},
    {"game": "Genshin Impact", "q": "Băng Thần của Snezhnaya có tôn hiệu ma thần là gì?", "opts": ["Tsaritsa", "Murata", "Focalors", "Rukkhadevata"]},
    {"game": "Genshin Impact", "q": "Con Rồng Gió Đông từng bị tha hóa tại Mondstadt tên là gì?", "opts": ["Dvalin", "Azhdaha", "Apep", "Durin"]},
    {"game": "Honkai: Star Rail", "q": "Con tàu chở Đội Khai Phá du hành xuyên qua các vì sao tên là gì?", "opts": ["Tàu Astral", "Tàu Xianzhou", "Tàu Belobog", "Tàu Hyperion"]},
    {"game": "Honkai: Star Rail", "q": "Trưởng tàu đáng yêu hình chú thỏ trên tàu Astral tên là gì?", "opts": ["Pom-Pom", "Paimon", "Bangboo", "Herta"]},
    {"game": "Honkai: Star Rail", "q": "Hành tinh đầu tiên Đội Khai Phá ghé thăm sau Trạm Không Gian Herta là?", "opts": ["Jarilo-VI", "Penacony", "Xianzhou Luofu", "Amphoreus"]},
    {"game": "Honkai: Star Rail", "q": "Aeon của Vận Mệnh Hủy Diệt là ai?", "opts": ["Nanook", "Qlipoth", "Lan", "Aha"]},
    {"game": "Honkai: Star Rail", "q": "Aeon của Vận Mệnh Săn Bắn là ai?", "opts": ["Lan", "Nanook", "Yaoshi", "Xipe"]},
    {"game": "Honkai: Star Rail", "q": "Aeon của Vận Mệnh Bảo Hộ đại diện cho việc xây dựng bức tường thiên hà là ai?", "opts": ["Qlipoth", "Fuli", "Nous", "Ena"]},
    {"game": "Honkai: Star Rail", "q": "Aeon của Vận Mệnh Vui Vẻ luôn tìm kiếm tiếng cười vũ trụ là ai?", "opts": ["Aha", "IX", "Tayzzyronth", "Terminus"]},
    {"game": "Honkai: Star Rail", "q": "Kafka là thành viên cốt cán của tổ chức ngầm nào?", "opts": ["Thợ Săn Stellaron", "Công Ty Hành Tinh Hòa Bình (IPC)", "Hội Thiên Tài", "Gia Tộc Penacony"]},
    {"game": "Honkai: Star Rail", "q": "Thủ lĩnh bí ẩn đứng sau điều phối Thợ Săn Stellaron có tên là gì?", "opts": ["Elio", "Blade", "Sam", "Silver Wolf"]},
    {"game": "Honkai: Star Rail", "q": "Chiến giáp Sam rực lửa của Thợ Săn Stellaron thực chất do ai điều khiển?", "opts": ["Firefly", "Kafka", "Silver Wolf", "Ruan Mei"]},
    {"game": "Honkai: Star Rail", "q": "Tướng quân Thần Sách trấn giữ Tiên Chu La Phù (Xianzhou Luofu) là ai?", "opts": ["Jing Yuan", "Fu Xuan", "Yanqing", "Feixiao"]},
    {"game": "Honkai: Star Rail", "q": "Thái Bốc Trưởng của Sở Thái Bốc Tiên Chu La Phù là ai?", "opts": ["Fu Xuan", "Qingque", "Yukong", "Hanya"]},
    {"game": "Honkai: Star Rail", "q": "Ẩm Nguyệt Quân của Tộc Vidyadhara tiền kiếp là hiện thân của ai?", "opts": ["Dan Heng", "Blade", "Jingliu", "Luocha"]},
    {"game": "Honkai: Star Rail", "q": "Kiếm thủ bất tử mang vết thương Ma Âm Nhập Thân của Thợ Săn Stellaron là ai?", "opts": ["Blade", "Jing Yuan", "Luka", "Boothill"]},
    {"game": "Honkai: Star Rail", "q": "Thành phố mộng Penacony được mệnh danh là gì?", "opts": ["Hành Tinh Lễ Hội", "Hành Tinh Băng Giá", "Thành Phố Ngầm", "Trạm Không Gian"]},
    {"game": "Honkai: Star Rail", "q": "Ca sĩ thần tượng nổi tiếng toàn dải ngân hà đến từ Penacony là ai?", "opts": ["Robin", "Sunday", "Sparkle", "Black Swan"]},
    {"game": "Honkai: Star Rail", "q": "Anh trai của ca sĩ Robin, người từng lãnh đạo Gia Tộc Oak ở Penacony là ai?", "opts": ["Sunday", "Gallagher", "Aventurine", "Dr. Ratio"]},
    {"game": "Honkai: Star Rail", "q": "Aventurine là thành viên cấp cao thuộc bộ phận nào của IPC?", "opts": ["Bộ Phận Đầu Tư Chiến Lược (10 Người Có Trái Tim Đá)", "Bộ Phận Tiếp Thị", "Bộ Phận Vật Tư", "Bộ Phận Tài Chính"]},
    {"game": "Honkai: Star Rail", "q": "Viên đá nền tảng đại diện cho Aventurine trong IPC là loại đá nào?", "opts": ["Đá Khổng Tước (Aventurine)", "Đá Topaz", "Đá Ngọc Bích (Jade)", "Đá Hổ Phách"]},
    {"game": "Honkai: Star Rail", "q": "Nghệ danh thật của nhân viên thu hồi nợ Topaz trong IPC là gì?", "opts": ["Jelena", "Numby", "Aventurine", "Clara"]},
    {"game": "Honkai: Star Rail", "q": "Sinh vật nhỏ bé đáng yêu luôn đi cùng Topaz để dò tìm kho báu tên là gì?", "opts": ["Numby", "Diting", "Peppy", "Pom-Pom"]},
    {"game": "Honkai: Star Rail", "q": "Thành viên số 81 của Hội Thiên Tài chuyên nghiên cứu sinh mệnh là ai?", "opts": ["Ruan Mei", "Herta", "Screwllum", "Stephen Lloyd"]},
    {"game": "Honkai: Star Rail", "q": "Chủ nhân thực sự của Trạm Không Gian Herta là ai?", "opts": ["Herta (Đại Herta)", "Asta", "Arlan", "Screwllum"]},
    {"game": "Honkai: Star Rail", "q": "Trưởng trạm quyền lực điều hành hàng ngày tại Trạm Không Gian Herta là ai?", "opts": ["Asta", "Herta", "Ruan Mei", "Yukong"]},
    {"game": "Honkai: Star Rail", "q": "Bác sĩ mang hộp cứu thương kỳ bí du hành đến La Phù là ai?", "opts": ["Luocha", "Gallagher", "Baizhu", "Sampo"]},
    {"game": "Honkai: Star Rail", "q": "Thợ Săn Tiên Chu kiêm Sư Tôn của Jing Yuan từng mang danh kiếm thủ số 1 là ai?", "opts": ["Jingliu", "Feixiao", "Yukong", "Hanya"]},
    {"game": "Honkai: Star Rail", "q": "Thiên Sách Tướng Quân của Tiên Chu Diệu Thanh (Yaoqing) là ai?", "opts": ["Feixiao", "Jing Yuan", "Huohuo", "Lingsha"]},
    {"game": "Honkai: Star Rail", "q": "Cảnh Binh Thiên Hà hệ cơ giới mang phong cách cao bồi viễn tây tên là gì?", "opts": ["Boothill", "Argenti", "Luka", "Sunday"]},
    {"game": "Honkai: Star Rail", "q": "Kỵ Sĩ Thuần Khiết của Đội Kỵ Sĩ Đẹp luôn ca tụng Nữ Thần Idrila là ai?", "opts": ["Argenti", "Boothill", "Welt", "Gepard"]},
    {"game": "Honkai: Star Rail", "q": "Vũ khí chính mà Nhà Khai Phá sử dụng khi thức tỉnh Vận Mệnh Hủy Diệt là gì?", "opts": ["Gậy bóng chày", "Ngọn giáo rực lửa", "Mũ phớt hòa hợp", "Kiếm ánh sáng"]},
    {"game": "Honkai: Star Rail", "q": "Tên thành phố duy nhất còn người sinh sống trên hành tinh băng tuyết Jarilo-VI là gì?", "opts": ["Belobog", "New Eridu", "Luofu", "Khaenri'ah"]},
    {"game": "Honkai: Star Rail", "q": "Thủ lĩnh Đấng Bảo Vệ Tối Cao đời thứ 19 của thành Belobog là ai?", "opts": ["Bronya Rand", "Cocolia Rand", "Serval Landau", "Natasha"]},
    {"game": "Honkai: Star Rail", "q": "Người bảo hộ của cô bé mồ côi Clara dưới lòng đất Belobog là ai?", "opts": ["Robot Svarog", "Oleg", "Sampo", "Luka"]},
    {"game": "Honkai: Star Rail", "q": "Thành viên Kẻ Ngu Đeo Mặt Nạ có tài biến hóa khôn lường tại Penacony là ai?", "opts": ["Sparkle", "Sampo", "Giovanni", "Black Swan"]},
    {"game": "Honkai: Star Rail", "q": "Ký Ức Chi Đình cử nhà chiêm tinh nào đến Penacony thu thập ký ức?", "opts": ["Black Swan", "Acheron", "Robin", "Cipher"]},
    {"game": "Zenless Zone Zero", "q": "Bối cảnh nền văn minh đô thị cuối cùng trong Zenless Zone Zero là thành phố nào?", "opts": ["New Eridu", "Belobog", "Mondstadt", "Penacony"]},
    {"game": "Zenless Zone Zero", "q": "Cặp anh em Proxy nhân vật chính huyền thoại có tên là gì?", "opts": ["Wise và Belle", "Aether và Lumine", "Caelus và Stelle", "Billy và Nicole"]},
    {"game": "Zenless Zone Zero", "q": "Tiệm cho thuê băng đĩa phim mà hai anh em Proxy vận hành tên là gì?", "opts": ["Random Play", "Box Galaxy", "Waterfall Soup", "Tiệm 141"]},
    {"game": "Zenless Zone Zero", "q": "Trợ lý trí tuệ nhân tạo siêu cấp đồng hành cùng hai anh em Proxy là ai?", "opts": ["Fairy", "Paimon", "Pom-Pom", "Eous"]},
    {"game": "Zenless Zone Zero", "q": "Những sinh vật cơ khí nhỏ bé hỗ trợ đắc lực trong Lỗ Hổng (Hollow) được gọi là gì?", "opts": ["Bangboo", "Slime", "Trotter", "Seele"]},
    {"game": "Zenless Zone Zero", "q": "Chú Bangboo mang mã hiệu 'Eous' thuộc quyền sở hữu của ai?", "opts": ["Wise và Belle (Phaethon)", "Nicole Demara", "Anby Demara", "Koleda"]},
    {"game": "Zenless Zone Zero", "q": "Nhóm thợ săn tiền thưởng do Nicole Demara thành lập và lãnh đạo có tên là gì?", "opts": ["Cunning Hares (Nhà Thỏ Xảo Quyệt)", "Victoria Housekeeping", "Section 6", "Belobog Heavy Industries"]},
    {"game": "Zenless Zone Zero", "q": "Thành viên người máy hài hước hâm mộ cuồng nhiệt phim 'Kỵ Sĩ Ánh Sao' trong Cunning Hares là ai?", "opts": ["Billy Kid", "Anton Ivanov", "Ben Bigger", "Seth Lowell"]},
    {"game": "Zenless Zone Zero", "q": "Cô gái điềm tĩnh mê ăn bánh burger của nhóm Cunning Hares tên là gì?", "opts": ["Anby Demara", "Nicole Demara", "Nekomata", "Corin"]},
    {"game": "Zenless Zone Zero", "q": "Cô nàng người mèo nghịch ngợm nhanh nhẹn trong Cunning Hares tên là gì?", "opts": ["Nekomiya Mana (Nekomata)", "Ellen Joe", "Piper Wheel", "Lucy"]},
    {"game": "Zenless Zone Zero", "q": "Công ty xây dựng công nghiệp nặng Belobog do nữ chủ tịch trẻ tuổi nào đứng đầu?", "opts": ["Koleda Belobog", "Grace Howard", "Piper Wheel", "Lucy"]},
    {"game": "Zenless Zone Zero", "q": "Chuyên viên cơ khí cuồng máy móc và coi máy móc như con trong Belobog Heavy Industries là ai?", "opts": ["Grace Howard", "Koleda Belobog", "Corin Wickes", "Rina"]},
    {"game": "Zenless Zone Zero", "q": "Chú gấu khổng lồ làm giám đốc tài chính mẫn cán của Công Nghiệp Nặng Belobog tên là gì?", "opts": ["Ben Bigger", "Billy Kid", "Anton Ivanov", "Von Lycaon"]},
    {"game": "Zenless Zone Zero", "q": "Tổ chức dịch vụ quản gia và người hầu cao cấp đầy bí ẩn tại New Eridu tên là gì?", "opts": ["Victoria Housekeeping", "Cunning Hares", "Section 6", "Sons of Calydon"]},
    {"game": "Zenless Zone Zero", "q": "Quản gia người sói lịch thiệp, thanh lịch của Victoria Housekeeping tên là gì?", "opts": ["Von Lycaon", "Hugo Vlad", "Seth Lowell", "Lighter"]},
    {"game": "Zenless Zone Zero", "q": "Nữ sinh hầu gái cá mập lạnh lùng mê kẹo mút trong Victoria Housekeeping tên là gì?", "opts": ["Ellen Joe", "Corin Wickes", "Alexandrina", "Lucy"]},
    {"game": "Zenless Zone Zero", "q": "Cô bé hầu gái nhút nhát sử dụng chiếc cưa máy khổng lồ trong Victoria Housekeeping là ai?", "opts": ["Corin Wickes", "Ellen Joe", "Rina", "Anby Demara"]},
    {"game": "Zenless Zone Zero", "q": "Băng đảng mô-tô xe máy thống trị vùng ngoại ô Outer Ring tên là gì?", "opts": ["Sons of Calydon (Những Đứa Con Của Calydon)", "Cunning Hares", "Obol Squad", "Section 6"]},
    {"game": "Zenless Zone Zero", "q": "Thủ lĩnh kiêm 'Đại Ca' cưỡi mô-tô dũng mãnh của Sons of Calydon là ai?", "opts": ["Caesar King", "Burnice White", "Piper Wheel", "Lucy"]},
    {"game": "Zenless Zone Zero", "q": "Cô nàng bartender chuyên pha chế đồ uống bằng súng phun lửa rực cháy của Calydon là ai?", "opts": ["Burnice White", "Caesar King", "Lucy", "Piper Wheel"]},
    {"game": "Zenless Zone Zero", "q": "Đội trưởng tài ba của Biệt Đội Ứng Phó Lỗ Hổng Số 6 (Section 6) là ai?", "opts": ["Hoshimi Miyabi", "Tsukishiro Yanagi", "Asaba Harumasa", "Soukaku"]},
    {"game": "Zenless Zone Zero", "q": "Phó đội trưởng thông minh kiêm quân sư của Section 6 là ai?", "opts": ["Tsukishiro Yanagi", "Hoshimi Miyabi", "Soukaku", "Astra Yao"]},
    {"game": "Zenless Zone Zero", "q": "Quỷ lùn màu xanh luôn thèm ăn cầm cây quạt gió trong Section 6 tên là gì?", "opts": ["Soukaku", "Billy", "Eous", "Corin"]},
    {"game": "Zenless Zone Zero", "q": "Tổ chức chấp pháp trị an chuyên duy trì luật lệ tại New Eridu là gì?", "opts": ["Đội Đặc Nhiệm Hình Sự (N.E.P.S)", "Cunning Hares", "Obol Squad", "Hội Tri Thức"]},
    {"game": "Zenless Zone Zero", "q": "Đội trưởng Đội Hình Sự trực thuộc Ty Trị An New Eridu là ai?", "opts": ["Zhu Yuan", "Qingyi", "Jane Doe", "Seth Lowell"]},
    {"game": "Honkai Impact 3rd", "q": "Nữ chiến binh Valkyrie nhân vật chính mang dòng máu Kaslana là ai?", "opts": ["Kiana Kaslana", "Raiden Mei", "Bronya Zaychik", "Fu Hua"]},
    {"game": "Honkai Impact 3rd", "q": "Người bạn thân thiết của Kiana sau này thức tỉnh thành Herrscher of Thunder là ai?", "opts": ["Raiden Mei", "Bronya Zaychik", "Theresa Apocalypse", "Himeko"]},
    {"game": "Honkai Impact 3rd", "q": "Nữ phi công lái robot Project Bunny xuất thân từ trại trẻ mồ côi Cocolia là ai?", "opts": ["Bronya Zaychik", "Seele Vollerei", "Sin Mal", "Liliya"]},
    {"game": "Honkai Impact 3rd", "q": "Hiệu trưởng trường đào tạo nữ chiến binh Thánh Freya (St. Freya) là ai?", "opts": ["Theresa Apocalypse", "Murata Himeko", "Otto Apocalypse", "Einstein"]},
    {"game": "Honkai Impact 3rd", "q": "Đại giáo chủ trị vì tổ chức Schicksal hơn 500 năm để hồi sinh người yêu là ai?", "opts": ["Otto Apocalypse", "Kevin Kaslana", "Welt Yang", "Siegfried Kaslana"]},
    {"game": "Honkai Impact 3rd", "q": "Người yêu sâu đậm thời thơ ấu mà Otto Apocalypse luôn tìm cách hồi sinh là ai?", "opts": ["Kallen Kaslana", "Yae Sakura", "Cecilia Schariac", "Theresa"]},
    {"game": "Honkai Impact 3rd", "q": "Thủ lĩnh tối cao của tổ chức Anti-Entropy kế thừa Danh Xưng Herrscher of Reason là ai?", "opts": ["Welt Yang", "Einstein", "Tesla", "Siegfried"]},
    {"game": "Honkai Impact 3rd", "q": "Giáo viên chủ nhiệm quả cảm của Kiana đã hy sinh trong trận chiến 'Bài Học Cuối Cùng' là ai?", "opts": ["Murata Himeko", "Theresa Apocalypse", "Fu Hua", "Rita Rossweisse"]},
    {"game": "Honkai Impact 3rd", "q": "Chiến binh bảo vệ Thần Châu hàng nghìn năm còn được gọi là Xích Tinh Tiên Nhân là ai?", "opts": ["Fu Hua", "Yae Sakura", "Sushang", "Kiana"]},
    {"game": "Honkai Impact 3rd", "q": "Valkyrie cấp S cầm lưỡi hái trung thành của tổ chức Schicksal là ai?", "opts": ["Rita Rossweisse", "Durandal", "Kiana", "Theresa"]},
    {"game": "Honkai Impact 3rd", "q": "Nữ chiến binh Valkyrie mạnh nhất Schicksal mang tên Bianka Ataegina được biết đến với biệt hiệu gì?", "opts": ["Durandal", "Rita", "Cecilia", "Himeko"]},
    {"game": "Honkai Impact 3rd", "q": "Thủ lĩnh dẫn dắt 13 Anh Kiệt Tiền Văn Minh (Flame-Chasers) chống lại Honkai là ai?", "opts": ["Kevin Kaslana", "Elysia", "Kalpas", "Su"]},
    {"game": "Honkai Impact 3rd", "q": "Anh Kiệt số 2 mang danh nghĩa 'Chân Ngã' với mái tóc hồng rực rỡ và nụ cười ấm áp là ai?", "opts": ["Elysia", "Eden", "Mobius", "Vill-V"]},
    {"game": "Honkai Impact 3rd", "q": "Thanh thần kiếm God Key thứ 7 rực lửa của Murata Himeko tên là gì?", "opts": ["Judgement of Shamash", "Key of Reason", "Oath of Judah", "Abyss Flower"]},
    {"game": "Honkai Impact 3rd", "q": "Trực thăng chiến hạm nổi tiếng của Thánh Freya đưa các Valkyrie vào chiến trường tên là gì?", "opts": ["Hyperion", "Astral", "Helios", "Selene"]},
]


async def setup(bot):
    await bot.add_cog(MinigameCog(bot))
