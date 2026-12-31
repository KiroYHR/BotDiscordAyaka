"""Xử lý hành động tự nhiên cho Kamisato Ayaka: đặt báo thức/nhắc hẹn & gợi ý/phát nhạc."""

from dataclasses import dataclass
import datetime
import re
from typing import Any, Optional

import discord

from core.guardrails import has_phrase, strip_accents

VN_TZ = datetime.timezone(datetime.timedelta(hours=7))

_CHANNEL_MENTION_RE = re.compile(r"<#(\d{15,22})>")

_ALARM_INTENT_RAW_RE = re.compile(
    r"(?:báo\s*thức|đặt\s*nhắc|hẹn\s*giờ|đặt\s*lịch|nhắc\s+(?:mình|tôi|tớ|em|anh|chị|tui|cả\s*nhà|mọi\s*người|\d))",
    re.IGNORECASE,
)
_RECURRING_RE = re.compile(r"(?:mỗi\s+ngày|hằng\s+ngày|hàng\s+ngày|ngày\s+nào\s+cũng)", re.IGNORECASE)

_REL_HOUR_RE = re.compile(r"(\d+)\s*(?:giờ|tiếng|h)(?!\s*\d)", re.IGNORECASE)
_REL_MIN_RE = re.compile(r"(\d+)\s*(?:phút|p|m)(?!\w)", re.IGNORECASE)
_REL_SEC_RE = re.compile(r"(\d+)\s*(?:giây|s)(?!\w)", re.IGNORECASE)
_REL_DAY_RE = re.compile(r"(\d+)\s*ngày", re.IGNORECASE)

_CLOCK_TIME_RE = re.compile(
    r"(?<!\d)(\d{1,2})\s*(?:giờ|h|:)\s*(\d{1,2}|rưỡi)?\s*(?:phút)?\s*(sáng|trưa|chiều|tối|đêm)?(?:\s*(ngày\s+mai|sáng\s+mai|chiều\s+mai|tối\s+mai|mai|mốt|ngày\s+kia|hôm\s+nay|tối\s+nay|chiều\s+nay))?",
    re.IGNORECASE,
)

_MUSIC_RAW_RE = re.compile(r"(?:nhạc|bài\s*hát|ca\s*khúc|nghe\s+bài|mở\s+bài|bật\s+bài|phát\s+bài|gợi\s+ý\s+bài)", re.IGNORECASE)
_MUSIC_GUIDE_SKIP_RE = re.compile(r"(?:cách\s+nghe|lệnh\s+nhạc|dùng\s+lệnh|hướng\s+dẫn|ytm\s+là\s+gì|play\s+là\s+gì|lyrics\s+là\s+gì)", re.IGNORECASE)
_MUSIC_PLAY_VERB_RE = re.compile(r"(?:muốn\s+nghe|mở\s+(?:nhạc|bài)|bật\s+(?:nhạc|bài)|phát\s+(?:nhạc|bài)|cho\s+(?:tớ|mình|tôi|tui)\s+nghe)", re.IGNORECASE)
_MUSIC_SUGGEST_RE = re.compile(r"(?:gợi\s+ý|đề\s+xuất|recommend|phù\s+hợp\s+với|nào\s+hay|nào\s+chill|nào\s+buồn|nhạc\s+nào|bài\s+nào)", re.IGNORECASE)

_MUSIC_STRIP_PREFIXES = (
    r"bạn\s+ơi\s*",
    r"ayaka\s+ơi\s*",
    r"bạn\s+cho\s+(?:tớ|mình|tôi|tui)\s+",
    r"cho\s+(?:tớ|mình|tôi|tui)\s+",
    r"(?:tớ|mình|tôi|tui)\s+muốn\s+",
    r"(?:tớ|mình|tôi|tui)\s+cần\s+",
    r"gợi\s+ý\s+(?:giúp\s+|cho\s+)?(?:tớ|mình|tôi|tui)?\s*(?:1|một|vài|mấy)?\s*(?:số|vài)?\s*",
    r"đề\s+xuất\s+(?:giúp\s+|cho\s+)?(?:tớ|mình|tôi|tui)?\s*(?:1|một|vài|mấy)?\s*(?:số|vài)?\s*",
    r"có\s+",
    r"nghe\s+",
    r"mở\s+",
    r"bật\s+",
    r"phát\s+",
    r"(?:nhạc|bài\s*hát|ca\s*khúc|bài)\s*",
    r"(?:nào|gì)\s*",
    r"(?:phù\s+hợp\s+với|hợp\s+với|dành\s+cho|cho)\s+",
    r"của\s+",
)

_MUSIC_STRIP_SUFFIXES = (
    r"\s+(?:giúp\s+)?(?:mình|tớ|tôi|tui)\s*$",
    r"\s+với(?:\s+nhé|\s+nha|\s+ạ)?\s*$",
    r"\s+(?:hong|không|ko|k)\s*(?:á|ạ|nhé|nha)?\s*$",
    r"\s+(?:nhé|nha|nhe|ạ|đi|vậy|nhỉ)\s*$",
    r"\s+(?:của|hay)\s*$",
)


@dataclass
class ParsedAlarm:
    trigger_at: float
    time_str: str
    message: str
    channel_id: int
    channel_mention: str
    recurring: bool


@dataclass
class MusicIntent:
    mode: str  # "play" | "suggest"
    query: str


def resolve_channel_from_text(
    raw_text: str,
    guild: Optional[discord.Guild],
    default_channel_id: int,
) -> tuple[int, str]:
    """Dò kênh mục tiêu trong câu nói tự nhiên (ưu tiên <#id>, sau đó khớp tên kênh dài nhất)."""
    mention_match = _CHANNEL_MENTION_RE.search(raw_text or "")
    if mention_match:
        cid = int(mention_match.group(1))
        ch = guild.get_channel(cid) if guild and callable(getattr(guild, "get_channel", None)) else None
        return cid, str(getattr(ch, "mention", f"<#{cid}>"))

    if guild:
        norm_text = strip_accents(raw_text)
        best_ch = None
        best_score = 0
        for ch in getattr(guild, "text_channels", None) or []:
            ch_name = str(getattr(ch, "name", "") or "")
            ch_norm = strip_accents(ch_name)
            if not ch_norm:
                continue
            # Khớp chính xác tên kênh (vd: bot_test -> "bot test", code-game -> "code game")
            if has_phrase(norm_text, ch_norm) and (len(ch_norm) + 20) > best_score:
                best_ch = ch
                best_score = len(ch_norm) + 20
            # Khớp biệt danh kênh bản tin phổ biến
            elif ("ban tin" in ch_norm or "yashiro" in ch_norm) and (
                has_phrase(norm_text, "ban tin") or has_phrase(norm_text, "kenh ban tin")
            ):
                if 15 > best_score:
                    best_ch = ch
                    best_score = 15
            # Khớp tiền tố "kênh <tên>" với từ đầu >= 4 ký tự (tránh "chat" chung chung)
            else:
                ch_tokens = [t for t in ch_norm.split() if len(t) >= 4 and t not in ("chat", "kenh")]
                if ch_tokens and any(has_phrase(norm_text, f"kenh {t}") for t in ch_tokens):
                    score = max(len(t) for t in ch_tokens)
                    if score > best_score:
                        best_ch = ch
                        best_score = score

        if best_ch is not None:
            return int(best_ch.id), str(getattr(best_ch, "mention", f"#{best_ch.name}"))

        if callable(getattr(guild, "get_channel", None)):
            default_ch = guild.get_channel(int(default_channel_id))
            if default_ch:
                return int(default_channel_id), str(getattr(default_ch, "mention", f"#{default_ch.name}"))

    return int(default_channel_id), f"<#{default_channel_id}>"


def _extract_alarm_message(raw_text: str, time_span: Optional[tuple[int, int]] = None) -> str:
    cleaned = raw_text
    if time_span:
        cleaned = f"{cleaned[:time_span[0]]} {cleaned[time_span[1]:]}"

    cleaned = _CHANNEL_MENTION_RE.sub("", cleaned)
    cleaned = re.sub(
        r"(?:vào|ở|tại|trong)\s+kênh\s+(?:chat\s+)?[\w\-_]+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"(?:giúp\s+(?:tôi|mình|tớ|em|anh|chị)|làm\s+ơn|nhờ\s+(?:cậu|bạn|ayaka)|đặt|tạo|hãy)\s*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"(?:báo\s*thức|đặt\s*nhắc|hẹn\s*giờ|đặt\s*lịch|nhắc\s+(?:mình|tôi|tớ|em|anh|chị|tui)|mỗi\s+ngày|hằng\s+ngày|hàng\s+ngày|ngày\s+nào\s+cũng|ngày\s+mai|sáng\s+mai|chiều\s+mai|tối\s+mai|nữa|sau)",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\b(?:nha|nhé|nhe|ạ|giúp|vào|lúc|ở|tới|đến)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[\s,.;:!?]+", " ", cleaned).strip()
    return cleaned[:160]


def parse_natural_alarm(
    raw_text: str,
    guild: Optional[discord.Guild],
    default_channel_id: int,
    now_vn: Optional[datetime.datetime] = None,
) -> Optional[ParsedAlarm]:
    """Phân tích yêu cầu đặt báo thức/nhắc hẹn tiếng Việt tự nhiên thành cấu trúc chuẩn."""
    text = (raw_text or "").strip()
    if not text or not _ALARM_INTENT_RAW_RE.search(text):
        return None

    now = (now_vn or datetime.datetime.now(VN_TZ)).astimezone(VN_TZ)
    recurring = bool(_RECURRING_RE.search(text))
    channel_id, channel_mention = resolve_channel_from_text(text, guild, default_channel_id)

    # 1) Thời gian tương đối: "30 phút nữa", "sau 2 tiếng", "1h30p nữa"
    if not recurring and re.search(r"(?:nữa|sau\s+\d+)", text, flags=re.IGNORECASE):
        hours = sum(int(m.group(1)) for m in _REL_HOUR_RE.finditer(text))
        minutes = sum(int(m.group(1)) for m in _REL_MIN_RE.finditer(text))
        seconds = sum(int(m.group(1)) for m in _REL_SEC_RE.finditer(text))
        days = sum(int(m.group(1)) for m in _REL_DAY_RE.finditer(text))
        total_sec = days * 86400 + hours * 3600 + minutes * 60 + seconds
        if 10 <= total_sec <= 30 * 86400:
            target_dt = now + datetime.timedelta(seconds=total_sec)
            msg = _extract_alarm_message(text)
            msg = re.sub(r"\b\d+\s*(?:ngày|giờ|tiếng|phút|giây|h|p|m|s)\b", "", msg, flags=re.IGNORECASE).strip()
            time_str = target_dt.strftime("%H:%M")
            return ParsedAlarm(
                trigger_at=target_dt.timestamp(),
                time_str=time_str,
                message=msg or f"Báo thức lúc {time_str}",
                channel_id=channel_id,
                channel_mention=channel_mention,
                recurring=False,
            )

    # 2) Mốc giờ cụ thể: "10 giờ sáng mai", "7h30 sáng mỗi ngày", "22h tối nay", "10:15"
    match = _CLOCK_TIME_RE.search(text)
    if not match:
        return None

    hour = int(match.group(1))
    min_raw = (match.group(2) or "").lower()
    period = (match.group(3) or "").lower()
    day_word = (match.group(4) or "").lower()

    if hour > 23:
        return None
    if min_raw == "rưỡi":
        minute = 30
    elif min_raw.isdigit():
        minute = int(min_raw)
        if minute > 59:
            return None
    else:
        minute = 0

    if period in ("chiều", "tối") and hour < 12:
        hour += 12
    elif period == "đêm":
        if hour == 12:
            hour = 0
        elif hour < 6:
            pass
        elif hour < 12:
            hour += 12
    elif period == "sáng" and hour == 12:
        hour = 0

    # Cho phép câu dạng "chiều mai" / "tối mai" được nhận diện dù đặt ở cụm day_word
    low_text = text.lower()
    target_date = now.date()
    if any(k in day_word for k in ("mai",)) or re.search(r"\b(?:ngày\s+mai|sáng\s+mai|chiều\s+mai|tối\s+mai)\b", low_text):
        target_date = now.date() + datetime.timedelta(days=1)
    elif any(k in day_word for k in ("mốt", "ngày kia")) or re.search(r"\b(?:ngày\s+mốt|ngày\s+kia)\b", low_text):
        target_date = now.date() + datetime.timedelta(days=2)

    target_dt = datetime.datetime(target_date.year, target_date.month, target_date.day, hour, minute, tzinfo=VN_TZ)
    if not recurring and target_dt <= now:
        target_dt += datetime.timedelta(days=1)

    time_str = f"{hour:02d}:{minute:02d}"
    msg = _extract_alarm_message(text, match.span())
    return ParsedAlarm(
        trigger_at=target_dt.timestamp(),
        time_str=time_str,
        message=msg or f"Báo thức lúc {time_str}",
        channel_id=channel_id,
        channel_mention=channel_mention,
        recurring=recurring,
    )


def detect_music_intent(raw_text: str) -> Optional[MusicIntent]:
    """Nhận diện yêu cầu nghe nhạc hoặc gợi ý bài hát tự nhiên (phân biệt rõ với 'nhắc' / 'mưa')."""
    text = (raw_text or "").strip()
    if not text or not _MUSIC_RAW_RE.search(text):
        return None
    if _MUSIC_GUIDE_SKIP_RE.search(text):
        return None

    is_suggest = bool(_MUSIC_SUGGEST_RE.search(text))
    is_play = bool(_MUSIC_PLAY_VERB_RE.search(text))
    if not is_suggest and not is_play:
        return None

    mode = "suggest" if (is_suggest and not is_play) else "play"
    # Nếu user nói "gợi ý 1 số bài hát..." thì ưu tiên suggest
    if "gợi ý" in text.lower() or "đề xuất" in text.lower():
        mode = "suggest"

    cleaned = text
    for _ in range(5):
        prev = cleaned
        for pat in _MUSIC_STRIP_PREFIXES:
            cleaned = re.sub(rf"^\s*{pat}", "", cleaned, flags=re.IGNORECASE).strip()
        if cleaned == prev:
            break
    for _ in range(3):
        prev = cleaned
        for pat in _MUSIC_STRIP_SUFFIXES:
            cleaned = re.sub(pat, "", cleaned, flags=re.IGNORECASE).strip()
        if cleaned == prev:
            break

    cleaned = re.sub(r"[?!.,;]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        cleaned = "nhạc thư giãn chill"
    elif cleaned.lower() in ("trời mưa", "mưa", "buồn", "chill", "ngủ", "thư giãn", "học bài", "tập trung", "lofi"):
        cleaned = f"nhạc {cleaned}"

    return MusicIntent(mode=mode, query=cleaned[:80])


class AlarmCancelView(discord.ui.View):
    """Nút hủy nhanh nhắc hẹn/lịch trình vừa tạo bằng ngôn ngữ tự nhiên."""

    def __init__(self, db: Any, owner_id: int, record_id: int, recurring: bool = False):
        super().__init__(timeout=600)
        self.db = db
        self.owner_id = owner_id
        self.record_id = record_id
        self.recurring = recurring
        self.cancelled = False

    @discord.ui.button(label="Hủy nhắc hẹn", emoji="❌", style=discord.ButtonStyle.danger)
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message(
                "🌸 Chỉ người đặt nhắc hẹn này mới hủy được thôi cậu nhé!",
                ephemeral=True,
            )
        if self.cancelled:
            return await interaction.response.send_message("Nhắc hẹn này đã được hủy rồi!", ephemeral=True)

        ok = False
        if self.recurring and hasattr(self.db, "delete_schedule"):
            ok = await self.db.delete_schedule(self.record_id)
        elif not self.recurring and hasattr(self.db, "delete_reminder"):
            ok = await self.db.delete_reminder(self.record_id, user_id=str(self.owner_id))

        if ok:
            self.cancelled = True
            button.disabled = True
            button.label = "Đã hủy"
            button.style = discord.ButtonStyle.secondary
            self.stop()
            await interaction.response.edit_message(content="🗑️ Đã hủy nhắc hẹn thành công.", view=self)
        else:
            await interaction.response.send_message("❌ Không thể hủy nhắc hẹn (có thể đã được kích hoạt hoặc xóa trước đó).", ephemeral=True)


class MusicSuggestView(discord.ui.View):
    """Nút phát nhạc 1 chạm gắn dưới danh sách gợi ý bài hát của Ayaka."""

    def __init__(self, music_cog: Any, tracks: list[dict[str, str]]):
        super().__init__(timeout=300)
        self.music_cog = music_cog
        for idx, track in enumerate(tracks[:4]):
            short_title = track["title"][:28].rstrip()
            if len(track["title"]) > 28:
                short_title += "…"
            btn = discord.ui.Button(
                label=f"{idx + 1}. {short_title}",
                emoji="▶️",
                style=discord.ButtonStyle.primary if idx == 0 else discord.ButtonStyle.secondary,
                row=0 if idx < 2 else 1,
            )
            btn.callback = self._make_play_callback(track)
            self.add_item(btn)

    def _make_play_callback(self, track: dict[str, str]):
        async def callback(interaction: discord.Interaction):
            await interaction.response.defer(ephemeral=True, thinking=True)
            ok, msg = await self.music_cog.enqueue_and_play_from_interaction(
                interaction,
                track["url"],
                title_hint=track["title"],
            )
            prefix = "🎵" if ok else "🌸"
            await interaction.followup.send(f"{prefix} {msg}", ephemeral=True)

        return callback


_MEM_SAVE_RE = re.compile(
    r"^\s*(?:(?:ayaka(?:\s*(?:ơi|oi))?|cậu|bạn|em)[,\s]+)*"
    r"(?:hãy\s+)?"
    r"(?:ghi\s+nhớ|nhớ\s+(?:giúp|hộ|dùm|giùm)\s+(?:tớ|mình|tôi|tui|anh|em|chị)|hãy\s+nhớ|nhớ\s+(?:rằng|là))"
    r"(?:\s+(?:giúp|hộ|dùm|giùm)\s+(?:tớ|mình|tôi|tui|anh|em|chị))?"
    r"(?:\s+(?:rằng|là))?\s+(.+)$",
    flags=re.IGNORECASE,
)
_MEM_LIST_KWS = (
    "cau nho gi ve to",
    "ban nho gi ve minh",
    "ban nho gi ve toi",
    "ayaka nho gi ve to",
    "xem tri nho",
    "danh sach tri nho",
    "tri nho cua cau",
    "tri nho dai han",
)
_MEM_DELETE_RE = re.compile(
    r"^\s*(?:(?:ayaka(?:\s*(?:ơi|oi))?|cậu|bạn|em)[,\s]+)*"
    r"(?:hãy\s+)?"
    r"(?:quên\s+(?:giúp\s+(?:tớ|mình|tôi|tui)\s+)?(?:việc|chuyện|cái|điều|về)?\s*|xóa\s+trí\s+nhớ\s+(?:về\s+)?)"
    r"(.+?)(?:\s+(?:đi|nhé|nha|nhe|giúp\s+(?:tớ|mình|tôi|tui)))?\s*[.!?]*$",
    flags=re.IGNORECASE,
)


async def handle_memory_command(text: str, user_id: str, db: Any) -> Optional[str]:
    """Xử lý lưu / xem / xóa trí nhớ dài hạn bằng tiếng Việt tự nhiên (chạy sau Priority-0)."""
    raw = (text or "").strip()
    if not raw or not user_id or not db:
        return None
    norm = strip_accents(raw)

    if any(has_phrase(norm, kw) for kw in _MEM_LIST_KWS):
        if not hasattr(db, "get_user_memories"):
            return None
        items = await db.get_user_memories(str(user_id), limit=15)
        if not items:
            return "Hiện tớ chưa lưu ghi chú trí nhớ nào về cậu cả. Cậu có thể nói *\"Ayaka nhớ giúp tớ là...\"* nhé! 🌸"
        lines = [f"{idx}. {it['fact']}" for idx, it in enumerate(items, start=1)]
        return "Những điều tớ đang ghi nhớ về cậu nè:\n" + "\n".join(lines)

    m_save = _MEM_SAVE_RE.match(raw)
    if m_save and hasattr(db, "add_user_memory"):
        fact = m_save.group(1).strip(" .!?,")
        if len(fact) < 2:
            return "Cậu muốn tớ ghi nhớ điều gì nè? Hãy nói rõ hơn một chút nhé! 🌸"
        res = await db.add_user_memory(str(user_id), fact)
        if res.get("success"):
            if res.get("duplicate"):
                return f"Tớ vẫn đang nhớ điều đó rồi nè: **{res['fact']}** 🌸"
            return f"Tớ đã ghi nhớ vào sổ tay rồi nha: **{res['fact']}** 🌸"
        return str(res.get("msg") or "Tớ chưa lưu được ghi nhớ này lúc này.")

    m_del = _MEM_DELETE_RE.match(raw)
    if m_del and hasattr(db, "delete_user_memory"):
        kw = m_del.group(1).strip(" .!?,")
        if len(kw) < 2:
            return None
        res = await db.delete_user_memory(str(user_id), kw)
        deleted = int(res.get("deleted") or 0)
        if deleted > 0:
            return f"Tớ đã quên **{deleted}** ghi nhớ liên quan đến **{kw}** rồi nhé! 🍃"
        return f"Tớ chưa thấy ghi nhớ nào khớp với **{kw}** để quên cả."

    return None
