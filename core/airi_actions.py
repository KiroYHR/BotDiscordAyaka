"""Thực thi lệnh Discord trực tiếp qua giọng nói từ Project AIRI 3D & hợp nhất ký ức chủ bot (Giai đoạn 16)."""

import logging
import re
from typing import Any, Optional

import aiohttp

from core import config
from core.actions import handle_memory_command, parse_natural_alarm
from core.guardrails import has_phrase, strip_accents
from core.server_context import collect_server_snapshot
from data.database import db_manager as default_db_manager
from data.shop_items import AYAKA_GIFTS, SHOP_PETS, get_affection_tier

logger = logging.getLogger("AyakaAIRIActions")

_DAILY_KWS = ("diem danh giup", "diem danh hom nay", "nhan daily", "nhan qua ngay", "claim daily")
_MONTHLY_KWS = ("nhan qua thang", "nhan monthly", "claim monthly", "qua hang thang")
_WALLET_KWS = (
    "con bao nhieu nguyen thach",
    "xem nguyen thach",
    "bao nhieu nguyen thach",
    "xem vi",
    "xem level cua to",
    "xem cap do cua to",
    "xem ho so",
    "pity cua to",
    "bao hiem gacha",
    "xem tui do",
    "co thu cung nao",
)
_STATUS_KWS = (
    "tren discord co ai online",
    "server co ai online",
    "co ai dang online",
    "bao nhieu nguoi online",
    "ai dang trong voice",
    "discord co ai",
    "discord dang phat nhac gi",
    "dang phat bai gi tren discord",
)
_SKIP_KWS = ("qua bai", "skip nhac", "bo qua bai", "bai tiep theo", "chuyen bai", "bai tiep")
_PAUSE_KWS = ("tam dung nhac", "pause nhac", "dung tam nhac", "cho nhac tam dung", "tam dung bai")
_RESUME_KWS = ("tiep tuc nhac", "resume nhac", "phat tiep nhac", "mo tiep nhac")
_STOP_KWS = ("tat nhac", "dung nhac", "ngung phat nhac", "ngung nhac", "roi kenh thoai")
_HISTORY_PLAY_KWS = (
    "nhung bai da tung nghe",
    "nhung bai da nghe",
    "bai da tung nghe",
    "list da nghe",
    "list nhac da nghe",
    "nhac da tung nghe",
    "nhac hay nghe",
    "list nhac gan day",
    "nhac gan day",
    "lich su nghe nhac",
    "phat lai lich su",
    "mo lai nhac",
)
_FAV_PLAY_KWS = (
    "list nhac yeu thich",
    "playlist yeu thich",
    "nhac yeu thich",
    "list yeu thich",
    "bai yeu thich",
    "bai hat yeu thich",
)
_FAV_SAVE_KWS = (
    "luu bai nay",
    "them bai nay vao yeu thich",
    "luu vao yeu thich",
    "thich bai nay",
    "tim bai nay",
)
_SHUFFLE_KWS = ("tron nhac", "tron hang doi", "xao tron nhac", "shuffle nhac", "xao bai")
_QUEUE_KWS = ("hang doi co bai gi", "sap phat bai nao", "sap phat bai gi", "bai tiep theo la gi", "xem hang doi", "danh sach cho")
_AUTOPLAY_ON_KWS = ("bat radio", "bat autoplay", "bat tu dong phat nhac", "bat che do radio", "bat tu dong phat")
_AUTOPLAY_OFF_KWS = ("tat radio", "tat autoplay", "tat tu dong phat nhac", "tat che do radio", "tat tu dong phat")
_LOOP_OFF_KWS = ("tat lap nhac", "tat lap lai", "bo lap nhac", "ngung lap nhac")
_LOOP_ALL_KWS = ("lap ca hang doi", "lap toan bo", "lap ca list", "lap danh sach", "lap tat ca")
_LOOP_ONE_KWS = ("lap lai bai nay", "lap bai nay", "lap mot bai", "lap 1 bai", "repeat bai nay")
_REMINDER_LIST_KWS = ("xem danh sach nhac hen", "danh sach nhac hen", "co nhac hen nao", "xem nhac hen", "xem lich nhac")
_AFFECTION_KWS = ("do thien cam", "diem thien cam", "muc do thien cam", "thien cam cua to", "thien cam voi cau")
_RESET_KWS = ("bao lau nua reset", "bao gio reset", "may gio reset", "reset ngay", "reset tuan", "reset thang", "gio reset")
_GIFTCODE_KWS = ("giftcode", "code genshin", "code hsr", "code star rail", "code zzz", "code zenless", "code game moi")

_PLAYLIST_RAW_RE = re.compile(
    r"^\s*(?:"
    r"!?(?:playlist|pl|mix)\s+(.+)"
    r"|"
    r"(?:(?:ayaka(?:\s*(?:ơi|oi))?|cậu|em|bạn)[,\s]+)*"
    r"(?:hãy\s+|thử\s+)?"
    r"(?:bật|phát|mở)\s+"
    r"(?:(?:giúp|cho|hộ|dùm|giùm)\s+(?:tớ|mình|tôi|anh|em|chị)?\s*)?"
    r"(?:(?:1|một)\s+)?"
    r"(?:list\s+nhạc|playlist(?:\s+nhạc)?|danh\s+sách\s+nhạc|tuyển\s+tập(?:\s+nhạc)?|tuyển\s+chọn(?:\s+nhạc)?|mix\s+nhạc|album\s+nhạc|list\s+bài(?:\s+hát)?|list)\s+"
    r"(?:của\s+|về\s+|cho\s+)?(.+)"
    r")$",
    re.IGNORECASE,
)
_VOLUME_SET_RE = re.compile(r"(?:âm\s+lượng|volume|vol)(?:\s+nhạc)?\s*(?:là|lên|xuống|về|đặt)?\s*(\d{1,3})\s*%?", re.IGNORECASE)
_WEATHER_RE = re.compile(
    r"(?:thời\s+tiết|nhiệt\s+độ|trời)\s+(?:ở|tại)?\s*([^?.!,]*?)(?:\s+(?:hôm\s+nay|bây\s+giờ|lúc\s+này|thế\s+nào|sao\s+rồi|ra\s+sao|có\s+mưa\s+không|có\s+mưa\s+ko))*\s*[?!.]*$",
    re.IGNORECASE,
)
_GACHA_VOICE_RE = re.compile(
    r"(?:quay|roll|gacha)\s+(?:giúp\s+(?:tớ|mình|tôi|tui)\s+)?(?:gacha\s+)?(\d{1,2})\s*(?:nháy|lượt|lần|pull)?",
    re.IGNORECASE,
)
_GIFT_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("gift_hairpin", ("tram bach hac", "tram tuyet hoa", "tram cai toc")),
    ("gift_fan", ("quat xep", "quat kamisato", "quat bach hac")),
    ("gift_mochi", ("sakura mochi", "banh mochi", "mochi")),
    ("gift_tea", ("tra xanh", "chen tra", "tach tra", "tra inazuma")),
)

_AIRI_CONTEXT_TAIL_RE = re.compile(r"(?:\r?\n|\s)*\[Context\]\r?\n[\s\S]*$", flags=re.IGNORECASE)
_AIRI_NOTICE_TAIL_RE = re.compile(
    r"(?:\r?\n|\s)*\[Speak about this notice only if it fits now, or stay quiet\.\]\s*$",
    flags=re.IGNORECASE,
)


def strip_airi_runtime_context(text: str) -> str:
    """Loại bỏ block [Context] / [Speak about this notice...] do AIRI Desktop v0.16.2 tự nối vào tin nhắn user."""
    cleaned = _AIRI_NOTICE_TAIL_RE.sub("", text or "")
    cleaned = _AIRI_CONTEXT_TAIL_RE.sub("", cleaned)
    return cleaned.strip()

_PLAY_RAW_RE = re.compile(
    r"^\s*(?:"
    r"!?(?:play|ytm|p)\s+(.+)"
    r"|"
    r"(?:(?:ayaka(?:\s*(?:ơi|oi))?|cậu|em|bạn)[,\s]+)*"
    r"(?:hãy\s+|thử\s+)?"
    r"(?:bật|phát|mở)\s+"
    r"(?:(?:giúp|cho|hộ|dùm|giùm)\s+(?:tớ|mình|tôi|anh|em|chị)?\s*)?"
    r"(?:bài\s+hát|ca\s*khúc|nhạc|bài)\s+(.+)"
    r")$",
    re.IGNORECASE,
)
_VOICE_SCOPE_KWS = ("discord", "voice", "kenh thoai", "phong thoai")
_NON_MUSIC_ARTICLE_PREFIXES = (
    "viet", "tap", "kiem tra", "hoc", "giang", "bao", "thi", "toan", "van", "luan",
)
_TRAILING_PARTICLE_RE = re.compile(
    r"\s+(?:(?:giúp|cho|hộ|dùm|giùm)\s+(?:tớ|mình|tôi|anh|em|chị)|nhé(?:\s+cậu)?|nha(?:\s+cậu)?|nhe|ạ|đi|với|nghe|nào|luôn)\s*$",
    flags=re.IGNORECASE,
)
_TRAILING_SCOPE_RE = re.compile(
    r"\s+(?:trên|ở|trong|bên|vào)\s+(?:server\s+)?(?:discord|voice|kênh\s+thoại|phòng\s+thoại)\s*$",
    flags=re.IGNORECASE,
)


def _select_primary_guild(bot: Any) -> Optional[Any]:
    guilds = list(getattr(bot, "guilds", None) or [])
    if not guilds:
        return None
    primary_id = str(getattr(config, "PRIMARY_GUILD_ID", "") or "").strip()
    if primary_id.isdigit() and callable(getattr(bot, "get_guild", None)):
        found = bot.get_guild(int(primary_id))
        if found is not None:
            return found
    if primary_id:
        for g in guilds:
            if str(getattr(g, "id", "")) == primary_id:
                return g
    return guilds[0]


def _pick_default_channel_id(guild: Optional[Any]) -> int:
    if guild is None:
        return 0
    try:
        from cogs.sys_cog import find_news_channel

        news_ch = find_news_channel(guild)
        if news_ch is not None and getattr(news_ch, "id", None) is not None:
            return int(news_ch.id)
    except Exception:
        pass

    me = getattr(guild, "me", None)
    for ch in getattr(guild, "text_channels", None) or []:
        perms_fn = getattr(ch, "permissions_for", None)
        if me is not None and callable(perms_fn):
            if not getattr(perms_fn(me), "send_messages", True):
                continue
        if getattr(ch, "id", None) is not None:
            return int(ch.id)
    return 0


def resolve_airi_owner_and_guild(bot: Any) -> dict[str, Any]:
    """Xác định server chính, chủ sở hữu Discord & kênh mặc định khi tương tác từ AIRI 3D."""
    guild = _select_primary_guild(bot)
    owner_id = str(getattr(config, "DISCORD_OWNER_ID", "") or "").strip()
    if not owner_id and guild is not None and getattr(guild, "owner_id", None):
        owner_id = str(guild.owner_id)
    if not owner_id and getattr(bot, "owner_id", None):
        owner_id = str(bot.owner_id)

    owner_member = None
    if guild is not None and owner_id.isdigit() and callable(getattr(guild, "get_member", None)):
        owner_member = guild.get_member(int(owner_id))
    if owner_member is None and guild is not None:
        owner_member = getattr(guild, "owner", None)

    owner_name = ""
    if owner_member is not None:
        owner_name = str(getattr(owner_member, "display_name", None) or getattr(owner_member, "name", "") or "")

    return {
        "guild": guild,
        "owner_id": owner_id,
        "owner_member": owner_member,
        "default_channel_id": _pick_default_channel_id(guild),
        "owner_name": owner_name,
    }


def is_unified_owner(user_id: str, bot: Any, guild: Optional[Any] = None) -> bool:
    """Kiểm tra người nhắn trên Discord có phải chủ sở hữu đồng bộ ký ức với AIRI 3D hay không."""
    uid = str(user_id or "").strip()
    if not uid:
        return False
    cfg_owner = str(getattr(config, "DISCORD_OWNER_ID", "") or "").strip()
    if cfg_owner and uid == cfg_owner:
        return True
    bot_owner = getattr(bot, "owner_id", None)
    if bot_owner and uid == str(bot_owner):
        return True
    primary = _select_primary_guild(bot)
    if primary is not None and getattr(primary, "owner_id", None) and uid == str(primary.owner_id):
        if guild is None or str(getattr(guild, "id", "")) == str(getattr(primary, "id", "")):
            return True
    return False


def _clean_music_query(raw_query: str) -> str:
    q = strip_airi_runtime_context(raw_query).strip(" .,!?")
    for _ in range(4):
        prev = q
        q = _TRAILING_PARTICLE_RE.sub("", q).strip(" .,!?")
        q = _TRAILING_SCOPE_RE.sub("", q).strip(" .,!?")
        if q == prev:
            break
    return q.strip(" .,!?")


def _is_announcement_channel_name(name: str) -> bool:
    norm = strip_accents(name or "")
    return any(tok in norm for tok in ("ban tin", "hiep hoi yashiro", "code game", "thong bao"))


def _pick_music_panel_channel(
    guild: Any,
    target_voice_channel: Any,
    music_cog: Any,
    default_ch_id: int = 0,
) -> Optional[Any]:
    """Chọn kênh gửi bảng điều khiển nhạc: ưu tiên chat ngay trong kênh thoại đang ở, tránh #bản-tin-hiệp-hội-yashiro."""
    me = getattr(guild, "me", None)

    def _can_send(ch: Any) -> bool:
        if ch is None or not callable(getattr(ch, "send", None)):
            return False
        perms_fn = getattr(ch, "permissions_for", None)
        if me is not None and callable(perms_fn):
            perms = perms_fn(me)
            if not getattr(perms, "send_messages", True) or not getattr(perms, "view_channel", True):
                return False
        return True

    # 1) Ưu tiên cao nhất: khung chat tích hợp ngay trong kênh thoại thành viên đang ngồi
    if _can_send(target_voice_channel):
        return target_voice_channel

    # 2) Giữ kênh text nhạc trước đó nếu KHÔNG phải kênh thông báo/bản tin
    prev = (getattr(music_cog, "last_text_channel", None) or {}).get(guild.id)
    if _can_send(prev) and not _is_announcement_channel_name(getattr(prev, "name", "")):
        return prev

    # 3) Tìm kênh text thường (ưu tiên #chat / #nhac / #music), tránh #bản-tin và #code-game
    candidates = [
        ch for ch in (getattr(guild, "text_channels", None) or [])
        if _can_send(ch) and not _is_announcement_channel_name(getattr(ch, "name", ""))
    ]
    for preferred in ("music", "nhac", "chat", "chung"):
        for ch in candidates:
            if preferred in strip_accents(getattr(ch, "name", "")):
                return ch
    if candidates:
        return candidates[0]

    # 4) Fallback cuối cùng
    if default_ch_id and callable(getattr(guild, "get_channel", None)):
        return guild.get_channel(int(default_ch_id))
    return None


async def _ensure_owner_voice(
    bot: Any,
    owner_ctx: dict[str, Any],
) -> tuple[Optional[Any], Optional[Any], Optional[Any], Optional[str]]:
    guild = owner_ctx.get("guild")
    if guild is None:
        return None, None, None, "Ayaka chưa kết nối tới máy chủ Discord nào để phát nhạc lúc này, cậu kiểm tra lại bot giúp tớ nhé! 🌸"

    music_cog = bot.get_cog("MusicCog") if bot and callable(getattr(bot, "get_cog", None)) else None
    if music_cog is None:
        return guild, None, None, "Mô-đun phát nhạc trên Discord hiện chưa sẵn sàng, cậu thử lại sau một chút nhé!"

    owner_member = owner_ctx.get("owner_member")
    member_voice = getattr(owner_member, "voice", None) if owner_member is not None else None
    target_channel = getattr(member_voice, "channel", None) if member_voice is not None else None
    if target_channel is None:
        return (
            guild,
            music_cog,
            None,
            f"Cậu hãy vào một kênh thoại trong **{getattr(guild, 'name', 'server Discord')}** trước, "
            "rồi gọi lại để Ayaka bật nhạc cho cậu nghe nhé! 🎵",
        )

    vc = getattr(guild, "voice_client", None)
    try:
        if vc is None:
            vc = await target_channel.connect(timeout=20.0, reconnect=True)
        elif getattr(vc, "channel", None) != target_channel:
            await vc.move_to(target_channel)
    except Exception as exc:
        logger.warning(f"Lỗi kết nối voice Discord từ AIRI 3D: {exc}")
        return guild, music_cog, None, f"Ayaka chưa vào được kênh thoại **{target_channel.name}** lúc này: {str(exc)[:80]}"

    if hasattr(music_cog, "last_text_channel"):
        panel_ch = _pick_music_panel_channel(guild, target_channel, music_cog, owner_ctx.get("default_channel_id") or 0)
        if panel_ch is not None:
            music_cog.last_text_channel[guild.id] = panel_ch

    return guild, music_cog, target_channel, None


async def _handle_music_play(
    query: str,
    bot: Any,
    owner_ctx: dict[str, Any],
) -> str:
    guild, music_cog, target_channel, err_msg = await _ensure_owner_voice(bot, owner_ctx)
    if err_msg:
        return err_msg
    assert guild is not None and music_cog is not None and target_channel is not None

    vc = getattr(guild, "voice_client", None)
    owner_member = owner_ctx.get("owner_member")
    requester = getattr(owner_member, "mention", None) or owner_ctx.get("owner_name") or "Nhà Lữ Hành"
    requester_id = str(owner_ctx.get("owner_id") or "")
    try:
        if callable(getattr(music_cog, "is_playlist_url", None)) and music_cog.is_playlist_url(query):
            tracks = await music_cog.extract_playlist_tracks(query, requester, limit=20, requester_id=requester_id)
            if not tracks:
                return "Tớ chưa trích được bài hát nào từ link playlist này cậu ạ."
            added, first = await music_cog.enqueue_tracks(guild.id, tracks, shuffle=False, start_if_idle=True)
            first_title = str((first or {}).get("title") or query)
            return f"Ayaka đã nạp **{added} bài** từ playlist vào **{target_channel.name}**, bắt đầu với **{first_title}**! 🎶"

        song_info = await music_cog.extract_info(query, requester, prefer_ytmusic=True)
        if requester_id:
            song_info["requester_id"] = requester_id
        queue = music_cog.get_queue(guild.id)
        queue.append(song_info)
        title = str(song_info.get("title") or query)
        is_busy = bool(music_cog.is_playing.get(guild.id, False)) or bool(vc and (vc.is_playing() or vc.is_paused()))
        if not is_busy:
            bot.loop.create_task(music_cog._async_play_next(guild.id))
            return f"Ayaka đã vào kênh **{target_channel.name}** và bắt đầu phát **{title}** trên Discord rồi đó! 🎵"
        await music_cog.update_player_message(guild.id)
        return f"Ayaka đã thêm **{title}** vào hàng đợi phát nhạc trên Discord rồi nhé! 🎶"
    except Exception as exc:
        logger.warning(f"Lỗi phát nhạc '{query}' từ AIRI 3D: {exc}")
        return f"Xin lỗi cậu, tớ chưa tìm hoặc phát được bài **{query}** lúc này."


async def _handle_music_playlist(
    query: str,
    bot: Any,
    owner_ctx: dict[str, Any],
) -> tuple[bool, str]:
    guild, music_cog, target_channel, err_msg = await _ensure_owner_voice(bot, owner_ctx)
    if err_msg:
        return False, err_msg
    assert guild is not None and music_cog is not None and target_channel is not None

    owner_member = owner_ctx.get("owner_member")
    requester = getattr(owner_member, "mention", None) or owner_ctx.get("owner_name") or "Nhà Lữ Hành"
    requester_id = str(owner_ctx.get("owner_id") or "")
    try:
        if music_cog.is_playlist_url(query):
            tracks = await music_cog.extract_playlist_tracks(query, requester, limit=20, requester_id=requester_id)
        else:
            tracks = await music_cog.search_playlist_by_query(query, requester, limit=12, requester_id=requester_id)
        if not tracks:
            return False, f"Tớ chưa tìm được list nhạc phù hợp cho **{query}** lúc này."
        added, first = await music_cog.enqueue_tracks(guild.id, tracks, shuffle=False, start_if_idle=True)
        first_title = str((first or {}).get("title") or "")
        return True, f"Ayaka đã nạp **{added} bài** trong list **{query}** vào **{target_channel.name}**, bắt đầu với **{first_title}**! 🎶"
    except Exception as exc:
        logger.warning(f"Lỗi phát playlist '{query}': {exc}")
        return False, f"Xin lỗi cậu, tớ chưa nạp được list nhạc **{query}** lúc này."


async def _handle_music_from_rows(
    rows: list[dict[str, Any]],
    label: str,
    bot: Any,
    owner_ctx: dict[str, Any],
    shuffle: bool = True,
) -> tuple[bool, str]:
    if not rows:
        return False, f"Hiện {label} đang trống nên chưa có bài nào để phát cậu ạ."
    guild, music_cog, target_channel, err_msg = await _ensure_owner_voice(bot, owner_ctx)
    if err_msg:
        return False, err_msg
    assert guild is not None and music_cog is not None and target_channel is not None

    owner_member = owner_ctx.get("owner_member")
    requester = getattr(owner_member, "mention", None) or owner_ctx.get("owner_name") or "Nhà Lữ Hành"
    requester_id = str(owner_ctx.get("owner_id") or "")
    tracks = [music_cog.build_lazy_track(r, requester, requester_id) for r in rows[:20]]
    added, first = await music_cog.enqueue_tracks(guild.id, tracks, shuffle=shuffle, start_if_idle=True)
    first_title = str((first or {}).get("title") or "")
    return True, f"Ayaka đã nạp **{added} bài** từ {label} vào **{target_channel.name}**, mở đầu với **{first_title}**! 🎶"


def _format_duration_vn(seconds: int) -> str:
    sec = max(0, int(seconds))
    h, rem = divmod(sec, 3600)
    m, _ = divmod(rem, 60)
    if h >= 24:
        d, h2 = divmod(h, 24)
        return f"{d} ngày {h2} giờ {m} phút"
    if h > 0:
        return f"{h} giờ {m} phút"
    return f"{m} phút"


async def execute_airi_discord_action(
    text: str,
    bot: Any,
    db: Any,
    owner_ctx: dict[str, Any],
) -> Optional[str]:
    """Thực thi hành động Discord bằng giọng nói từ AIRI 3D. Trả None nếu là câu chat thông thường."""
    raw = strip_airi_runtime_context(text)
    if not raw:
        return None
    norm = strip_accents(raw)
    low = raw.lower()
    owner_id = str(owner_ctx.get("owner_id") or "").strip()
    guild = owner_ctx.get("guild")

    # 1) Điểm danh hằng ngày (!daily)
    if low.startswith("!daily") or any(has_phrase(norm, kw) for kw in _DAILY_KWS):
        if not owner_id:
            return "Cậu hãy đặt biến DISCORD_OWNER_ID trên Render để tớ điểm danh đúng tài khoản Discord của cậu nhé! 🌸"
        if not db or not hasattr(db, "claim_daily"):
            return "Cơ sở dữ liệu điểm danh đang tạm bận, cậu thử lại sau nhé!"
        res = await db.claim_daily(owner_id)
        if res.get("success"):
            primos = int(res.get("primos_gained", 160))
            streak = int(res.get("streak", 1))
            pet_bonus = int(res.get("pet_bonus", 0) or 0)
            pet_name = str(res.get("pet_name") or "")
            bonus_txt = f" (gồm +{pet_bonus} từ bé {pet_name})" if pet_bonus > 0 and pet_name else ""
            return (
                f"Tớ đã điểm danh giúp cậu rồi nè! Hôm nay cậu nhận được {primos:,} Nguyên Thạch{bonus_txt} "
                f"và chuỗi hiện tại là {streak} ngày liên tiếp đó! 🌸"
            )
        return str(res.get("msg") or "Hôm nay cậu đã điểm danh rồi nè!")

    # 2) Nhận quà tháng (!monthly)
    if low.startswith("!monthly") or any(has_phrase(norm, kw) for kw in _MONTHLY_KWS):
        if not owner_id:
            return "Cậu hãy đặt biến DISCORD_OWNER_ID trên Render để tớ nhận quà tháng đúng tài khoản của cậu nhé!"
        if not db or not hasattr(db, "claim_monthly"):
            return "Cơ sở dữ liệu đang tạm bận, cậu thử lại sau nhé!"
        res = await db.claim_monthly(owner_id)
        if res.get("success"):
            primos = int(res.get("primos_gained", 1600))
            return f"Tớ đã nhận quà tháng trên Discord giúp cậu rồi — cộng thêm {primos:,} Nguyên Thạch vào túi nha! 💎"
        return str(res.get("msg") or "Tháng này cậu đã nhận quà rồi nè!")

    # 3) Xem Nguyên Thạch / Cấp độ / Pity / Hồ sơ
    if any(has_phrase(norm, kw) for kw in _WALLET_KWS):
        if not owner_id:
            return "Cậu hãy cấu hình DISCORD_OWNER_ID để tớ tra cứu ví Nguyên Thạch Discord giúp cậu nhé!"
        if not db or not hasattr(db, "get_user_profile"):
            return "Cơ sở dữ liệu hồ sơ đang tạm bận, cậu thử lại sau nhé!"
        profile = await db.get_user_profile(owner_id) or {}
        summary = await db.get_gacha_summary(owner_id) if hasattr(db, "get_gacha_summary") else {}
        primos = int(profile.get("primogems") or 0)
        level = int(profile.get("level") or 1)
        exp = int(profile.get("exp") or 0)
        streak = int(profile.get("streak") or 0)
        p4 = int(summary.get("pity_4star") or 0)
        p5 = int(summary.get("pity_5star") or 0)
        owned = int(summary.get("owned_count") or 0)
        pet_id = str(profile.get("equipped_pet") or "")
        pet_txt = f" Bé đồng hành hiện tại là {SHOP_PETS[pet_id]['name']}." if pet_id in SHOP_PETS else ""
        return (
            f"Cậu đang ở Cấp {level} ({exp:,} EXP), có {primos:,} Nguyên Thạch và chuỗi điểm danh {streak} ngày. "
            f"Gacha đang sở hữu {owned} nhân vật với bảo hiểm SR {p4}/10 và SSR {p5}/100.{pet_txt}"
        )

    # 4) Điều khiển nhạc voice Discord (15 hành động: playlist, lịch sử, yêu thích, radio, lặp, trộn, âm lượng, hàng đợi)
    music_cog = bot.get_cog("MusicCog") if bot and callable(getattr(bot, "get_cog", None)) else None
    vc = getattr(guild, "voice_client", None) if guild is not None else None
    mentions_voice_scope = any(has_phrase(norm, kw) for kw in _VOICE_SCOPE_KWS)
    is_explicit_cmd = low.startswith(("!play ", "!ytm ", "!p "))

    # 4A) Phát list nhạc đã từng nghe
    if low.startswith("!history play") or any(has_phrase(norm, kw) for kw in _HISTORY_PLAY_KWS):
        _, msg = await control_discord_music("history", "", bot, owner_ctx, db=db)
        return msg

    # 4B) Lưu bài hiện tại vào yêu thích
    if any(has_phrase(norm, kw) for kw in _FAV_SAVE_KWS):
        _, msg = await control_discord_music("favorite_current", "", bot, owner_ctx, db=db)
        return msg

    # 4C) Phát list nhạc yêu thích
    if low.startswith("!fav play") or any(has_phrase(norm, kw) for kw in _FAV_PLAY_KWS):
        _, msg = await control_discord_music("favorites", "", bot, owner_ctx, db=db)
        return msg

    # 4D) Phát list theo ca sĩ / chủ đề / link playlist (đặt trước _PLAY_RAW_RE!)
    pl_match = _PLAYLIST_RAW_RE.match(raw)
    if pl_match:
        raw_pl_q = pl_match.group(1) or pl_match.group(2) or ""
        pl_q = _clean_music_query(raw_pl_q)
        if pl_q:
            _, msg = await control_discord_music("playlist", pl_q, bot, owner_ctx, db=db)
            return msg

    # 4E) Loop / Shuffle / Volume / Queue / Autoplay
    if any(has_phrase(norm, kw) for kw in _AUTOPLAY_ON_KWS):
        _, msg = await control_discord_music("autoplay", "on", bot, owner_ctx, db=db)
        return msg
    if any(has_phrase(norm, kw) for kw in _AUTOPLAY_OFF_KWS):
        _, msg = await control_discord_music("autoplay", "off", bot, owner_ctx, db=db)
        return msg
    if any(has_phrase(norm, kw) for kw in _LOOP_OFF_KWS):
        _, msg = await control_discord_music("loop", "off", bot, owner_ctx, db=db)
        return msg
    if any(has_phrase(norm, kw) for kw in _LOOP_ALL_KWS):
        _, msg = await control_discord_music("loop", "all", bot, owner_ctx, db=db)
        return msg
    if any(has_phrase(norm, kw) for kw in _LOOP_ONE_KWS):
        _, msg = await control_discord_music("loop", "one", bot, owner_ctx, db=db)
        return msg
    if any(has_phrase(norm, kw) for kw in _SHUFFLE_KWS):
        _, msg = await control_discord_music("shuffle", "", bot, owner_ctx, db=db)
        return msg
    if any(has_phrase(norm, kw) for kw in _QUEUE_KWS):
        _, msg = await control_discord_music("queue", "", bot, owner_ctx, db=db)
        return msg
    if any(has_phrase(norm, kw) for kw in ("tang am luong", "cho nhac to len", "nhac to len")):
        _, msg = await control_discord_music("volume", "+10", bot, owner_ctx, db=db)
        return msg
    if any(has_phrase(norm, kw) for kw in ("giam am luong", "cho nhac nho lai", "nhac nho xuong", "nhac nho lai")):
        _, msg = await control_discord_music("volume", "-10", bot, owner_ctx, db=db)
        return msg
    vol_match = _VOLUME_SET_RE.search(raw)
    if vol_match and any(has_phrase(norm, kw) for kw in ("am luong", "volume", "vol")):
        _, msg = await control_discord_music("volume", vol_match.group(1), bot, owner_ctx, db=db)
        return msg

    if music_cog and guild is not None and vc is not None:
        is_active = bool(vc.is_playing() or vc.is_paused())
        if any(has_phrase(norm, kw) for kw in _SKIP_KWS) and (mentions_voice_scope or is_active):
            if is_active:
                music_cog._manual_action[guild.id] = "skip"
                vc.stop()
                return "Tớ đã bỏ qua bài hiện tại trên Discord rồi đó! ⏭️"
            return "Hiện không có bài hát nào đang phát trên Discord đâu cậu."
        if any(has_phrase(norm, kw) for kw in _PAUSE_KWS) and (mentions_voice_scope or vc.is_playing()):
            if vc.is_playing():
                vc.pause()
                if callable(getattr(music_cog, "mark_paused", None)):
                    music_cog.mark_paused(guild.id)
                await music_cog.update_player_message(guild.id)
                return "Tớ đã tạm dừng nhạc trên Discord rồi nhé! ⏸️"
            return "Nhạc trên Discord hiện không đang phát đâu cậu."
        if any(has_phrase(norm, kw) for kw in _RESUME_KWS) and (mentions_voice_scope or vc.is_paused()):
            if vc.is_paused():
                vc.resume()
                if callable(getattr(music_cog, "mark_resumed", None)):
                    music_cog.mark_resumed(guild.id)
                await music_cog.update_player_message(guild.id)
                return "Tớ tiếp tục phát nhạc trên Discord cho cậu rồi nè! ▶️"
            return "Nhạc trên Discord không ở trạng thái tạm dừng đâu cậu."
        if any(has_phrase(norm, kw) for kw in _STOP_KWS) and (mentions_voice_scope or is_active):
            await music_cog._stop_playback(guild.id, vc)
            return "Tớ đã dừng phát nhạc và rời kênh thoại Discord rồi nhé! 🌸"

    play_match = _PLAY_RAW_RE.match(raw)
    if play_match:
        raw_q = play_match.group(1) or play_match.group(2) or ""
        query = _clean_music_query(raw_q)
        query_norm = strip_accents(query)
        looks_non_music = any(
            query_norm == p or query_norm.startswith(f"{p} ")
            for p in _NON_MUSIC_ARTICLE_PREFIXES
        )
        if query and (is_explicit_cmd or mentions_voice_scope or not looks_non_music):
            return await _handle_music_play(query, bot, owner_ctx)

    # 4F) Trí nhớ dài hạn bằng giọng nói
    if owner_id and db:
        mem_reply = await handle_memory_command(raw, owner_id, db)
        if mem_reply is not None:
            return mem_reply

    # 4G) Xem danh sách nhắc hẹn & đặt nhắc hẹn nhanh bằng giọng nói
    if owner_id and db and any(has_phrase(norm, kw) for kw in _REMINDER_LIST_KWS):
        if hasattr(db, "get_user_reminders"):
            rems = await db.get_user_reminders(owner_id)
            if not rems:
                return "Hiện cậu chưa có nhắc hẹn nào đang chờ cả nè! 🌸"
            lines = [f"{i}. {r.get('message', '')}" for i, r in enumerate(rems[:5], start=1)]
            return "Danh sách nhắc hẹn sắp tới của cậu nè:\n" + "\n".join(lines)

    default_ch_id = int(owner_ctx.get("default_channel_id") or 0)
    alarm_intent = parse_natural_alarm(raw, guild, default_ch_id)
    if alarm_intent is not None and owner_id and db:
        ch_id = str(alarm_intent.channel_id or default_ch_id or "")
        gid_str = str(getattr(guild, "id", "") or "")
        if alarm_intent.recurring and hasattr(db, "add_schedule"):
            ok, err_msg = await db.add_schedule(gid_str, ch_id, alarm_intent.time_str, alarm_intent.message, "")
            if ok:
                return f"Tớ đã đặt lịch nhắc hằng ngày lúc **{alarm_intent.time_str}**: {alarm_intent.message} 🌸"
            return f"Tớ chưa đặt được lịch nhắc lúc này: {err_msg}"
        if not alarm_intent.recurring and alarm_intent.trigger_at is not None and hasattr(db, "add_reminder"):
            rid = await db.add_reminder(owner_id, gid_str, ch_id, alarm_intent.message, alarm_intent.trigger_at)
            if rid:
                return f"Tớ đã đặt nhắc hẹn **#{rid}** cho cậu: **{alarm_intent.message}** rồi nha! ⏰"

    # 4H) Thời tiết theo thành phố
    if any(has_phrase(norm, kw) for kw in ("thoi tiet", "nhiet do", "troi hom nay", "co mua khong")):
        sys_cog = bot.get_cog("SysCog") if bot and callable(getattr(bot, "get_cog", None)) else None
        if sys_cog and callable(getattr(sys_cog, "get_weather_text", None)):
            wm = _WEATHER_RE.search(raw)
            loc = (wm.group(1).strip(" ,.") if wm else "")
            if strip_accents(loc) in ("", "hom nay", "bay gio", "nay"):
                loc = "Ho Chi Minh City,VN"
            weather_txt = await sys_cog.get_weather_text(loc)
            if weather_txt:
                label_loc = "TP.HCM" if "Ho Chi Minh" in loc else loc
                return f"Thời tiết ở **{label_loc}** hiện tại: {weather_txt}. ☁️"

    # 4I) Đồng hồ reset HoYoverse & Giftcode sống (ngắn gọn dễ đọc TTS)
    if any(has_phrase(norm, kw) for kw in _RESET_KWS):
        import time as _time
        from cogs.server_cog import compute_hoyo_resets

        resets = compute_hoyo_resets()
        now_s = int(_time.time())
        d_left = _format_duration_vn(resets["daily"] - now_s)
        w_left = _format_duration_vn(resets["weekly"] - now_s)
        m_left = _format_duration_vn(resets["monthly"] - now_s)
        return f"Theo giờ server Asia (03:00 sáng): Reset ngày còn **{d_left}**, reset tuần còn **{w_left}** và reset tháng còn **{m_left}** nữa nha cậu! ⏳"

    if any(has_phrase(norm, kw) for kw in _GIFTCODE_KWS):
        from cogs.server_cog import HOYO_GAME_META, fetch_giftcodes

        gkey = "nap" if any(k in norm for k in ("zzz", "zenless")) else ("hkrpg" if any(k in norm for k in ("hsr", "star rail")) else "genshin")
        try:
            async with aiohttp.ClientSession() as gc_session:
                codes = await fetch_giftcodes(gc_session, gkey)
        except Exception:
            codes = []
        g_title = HOYO_GAME_META[gkey]["title"]
        if codes:
            names = ", ".join(c["code"] for c in codes[:5])
            return f"Hiện {g_title} đang có {len(codes)} giftcode hoạt động, nổi bật gồm: {names}. Cậu xem link đổi nhanh ở kênh code trên Discord nhé! 🎁"
        return f"Hiện chưa ghi nhận giftcode mới nào đang hoạt động cho {g_title} cậu ạ."

    # 4J) Quay Gacha bằng giọng nói
    gacha_match = _GACHA_VOICE_RE.search(raw)
    if gacha_match and owner_id:
        amount = int(gacha_match.group(1))
        if amount not in (1, 10):
            return "Mỗi lần cậu chỉ quay gacha **1** hoặc **10** nháy thôi nhé! 🌸"
        gacha_cog = bot.get_cog("GachaCog") if bot and callable(getattr(bot, "get_cog", None)) else None
        if gacha_cog and callable(getattr(gacha_cog, "perform_pulls", None)):
            res = await gacha_cog.perform_pulls(owner_id, amount)
            if not res.get("success"):
                return str(res.get("msg") or "Chưa quay gacha được lúc này.")
            cards = res.get("pulled_cards") or []
            names = ", ".join(f"{c['name']} ({c['rarity']})" for c in cards[:10])
            rem = int(res.get("remaining_primos") or 0)
            return f"Tớ đã quay giúp cậu {amount} nháy nè! Kết quả: {names}. Số Nguyên Thạch còn lại: {rem:,}. 🌠"

    # 4K) Tặng quà & hỏi Độ Thiện Cảm với Ayaka
    if owner_id and db and any(has_phrase(norm, kw) for kw in ("tang cau", "tang cho cau", "tang ayaka", "gui tang")):
        for gift_id, kws in _GIFT_KEYWORDS:
            if any(has_phrase(norm, kw) for kw in kws):
                if hasattr(db, "give_ayaka_gift"):
                    res = await db.give_ayaka_gift(owner_id, gift_id)
                    if res.get("success"):
                        tier = res.get("tier") or {}
                        lvl_txt = f" Mối quan hệ của chúng ta vừa lên mốc **{tier.get('title')}** rồi đó!" if res.get("leveled_up") else ""
                        return f"{res['msg']} Hiện cậu đang có **{res['affection']}** điểm Thiện Cảm.{lvl_txt} 🌸"
                    return str(res.get("msg") or "Cậu chưa đủ Nguyên Thạch để tặng món quà này.")

    if owner_id and db and any(has_phrase(norm, kw) for kw in _AFFECTION_KWS):
        profile = await db.get_user_profile(owner_id) if hasattr(db, "get_user_profile") else {}
        pts = int((profile or {}).get("affection") or 0)
        tier = get_affection_tier(pts)
        next_txt = f", cần thêm {tier['next_threshold'] - pts} điểm để lên cấp kế tiếp" if tier.get("next_threshold") else " (đã đạt mốc cao nhất!)"
        return f"Điểm Thiện Cảm của cậu với Ayaka hiện là **{pts}**, danh hiệu **{tier['icon']} {tier['title']}** (Cấp {tier['level']}){next_txt}. 🌸"

    # 5) Kiểm tra trạng thái online / voice / nhạc đang phát trên Discord
    if any(has_phrase(norm, kw) for kw in _STATUS_KWS):
        if guild is None:
            return "Hiện bot chưa có mặt trong máy chủ Discord nào để kiểm tra cậu ạ."
        snap = await collect_server_snapshot(guild, bot)
        online = snap.get("online_count")
        total = int(snap.get("member_count") or 0)
        voice_users = snap.get("active_voice_users") or []
        now_playing = str(snap.get("now_playing") or "").strip()

        online_txt = f"{online} người đang online" if online is not None else "chưa rõ số người online"
        voice_txt = (
            f"Trong kênh thoại đang có {', '.join(voice_users[:8])}."
            if voice_users
            else "Các kênh thoại hiện đang yên tĩnh chưa có ai."
        )
        music_txt = f" Nhạc đang phát là {now_playing}." if now_playing else ""
        return f"Ở {snap.get('guild_name', 'Discord')} hiện có tổng {total} thành viên, {online_txt}. {voice_txt}{music_txt}"

    return None


async def control_discord_music(
    action: str,
    query: str,
    bot: Any,
    owner_ctx: dict[str, Any],
    db: Any = None,
) -> tuple[bool, str]:
    """Điều khiển phát nhạc Discord từ API (/v1/music/control, Web, Minecraft, AIRI 3D)."""
    act = (action or "").strip().lower()
    active_db = db if db is not None else default_db_manager
    guild = owner_ctx.get("guild")
    if guild is None:
        return False, "Ayaka chưa kết nối tới máy chủ Discord nào lúc này."

    music_cog = bot.get_cog("MusicCog") if bot and callable(getattr(bot, "get_cog", None)) else None
    if music_cog is None:
        return False, "Mô-đun phát nhạc trên Discord hiện chưa sẵn sàng."

    owner_id = str(owner_ctx.get("owner_id") or "").strip()

    if act == "play":
        clean_q = _clean_music_query(query)
        if not clean_q:
            return False, "Cậu hãy nói rõ tên bài hát hoặc link muốn phát nhé!"
        msg = await _handle_music_play(clean_q, bot, owner_ctx)
        ok = "bắt đầu phát" in msg or "đã thêm" in msg or "đã nạp" in msg
        return ok, msg

    if act == "playlist":
        clean_q = _clean_music_query(query)
        if not clean_q:
            return False, "Cậu hãy nói rõ tên ca sĩ, chủ đề hoặc link playlist nhé!"
        return await _handle_music_playlist(clean_q, bot, owner_ctx)

    if act == "history":
        sort_by = "top" if (query or "").strip().lower() == "top" else "recent"
        rows = await active_db.get_music_history(str(guild.id), limit=15, sort_by=sort_by) if hasattr(active_db, "get_music_history") else []
        return await _handle_music_from_rows(rows, "danh sách bài đã từng nghe", bot, owner_ctx, shuffle=True)

    if act == "favorites":
        if not owner_id:
            return False, "Cậu hãy cấu hình DISCORD_OWNER_ID hoặc đăng nhập Discord để mở list Yêu thích nhé!"
        rows = await active_db.get_music_favorites(owner_id, limit=20) if hasattr(active_db, "get_music_favorites") else []
        return await _handle_music_from_rows(rows, "danh sách Yêu thích của cậu", bot, owner_ctx, shuffle=False)

    if act == "favorite_current":
        if not owner_id:
            return False, "Cậu hãy đăng nhập Discord để lưu bài hát yêu thích nhé!"
        current = music_cog.current_song.get(guild.id)
        if not current:
            return False, "Hiện không có bài hát nào đang phát để lưu."
        url = str(current.get("webpage_url") or current.get("url") or "").strip()
        title = str(current.get("clean_title") or current.get("title") or "bài hát")
        if hasattr(active_db, "is_music_favorite") and await active_db.is_music_favorite(owner_id, url):
            return True, f"Bài **{title}** đã có sẵn trong danh sách Yêu thích của cậu rồi! 💖"
        if hasattr(active_db, "add_music_favorite"):
            await active_db.add_music_favorite(owner_id, current)
        return True, f"Đã lưu **{title}** vào danh sách Yêu thích của cậu rồi nhé! ❤️"

    if act == "status":
        if callable(getattr(music_cog, "get_now_playing_state", None)):
            np = music_cog.get_now_playing_state(guild.id)
            if np.get("active"):
                status_txt = "đang tạm dừng" if np.get("is_paused") else "đang phát"
                title = np.get("clean_title") or np.get("title") or "bài hát"
                artist = f" - {np['artist']}" if np.get("artist") else ""
                mode = f" ({np['audio_mode']})" if np.get("audio_mode") else ""
                return True, f"Discord {status_txt}: {title}{artist}{mode}."
        return True, "Hiện Discord không phát bài hát nào cả cậu ạ."

    if act == "queue":
        queue = music_cog.get_queue(guild.id) if callable(getattr(music_cog, "get_queue", None)) else []
        if not queue:
            return True, "Hàng đợi phát nhạc trên Discord hiện đang trống cậu ạ."
        preview = ", ".join(str(q.get("clean_title") or q.get("title") or "Bài hát") for q in queue[:5])
        more = f" và {len(queue) - 5} bài nữa" if len(queue) > 5 else ""
        return True, f"Hàng đợi đang có {len(queue)} bài: {preview}{more}. 🎶"

    if act == "loop":
        m = (query or "").strip().lower()
        if m in ("off", "tat", "0"):
            new_mode = 0
        elif m in ("one", "1", "bai", "track"):
            new_mode = 1
        elif m in ("all", "2", "queue", "list"):
            new_mode = 2
        else:
            new_mode = (int(music_cog.loop_mode.get(guild.id, 0)) + 1) % 3
        music_cog.loop_mode[guild.id] = new_mode
        if callable(getattr(music_cog, "update_player_message", None)):
            await music_cog.update_player_message(guild.id)
        labels = {0: "Đã tắt lặp lại nhạc trên Discord.", 1: "Đã bật lặp 1 bài hiện tại trên Discord! 🔂", 2: "Đã bật lặp toàn bộ hàng đợi trên Discord! 🔁"}
        return True, labels[new_mode]

    if act == "shuffle":
        queue = music_cog.get_queue(guild.id) if callable(getattr(music_cog, "get_queue", None)) else []
        if len(queue) < 2:
            return False, "Cần ít nhất 2 bài trong hàng đợi mới trộn được cậu ạ."
        import random as _random

        _random.shuffle(queue)
        if callable(getattr(music_cog, "update_player_message", None)):
            await music_cog.update_player_message(guild.id)
        return True, f"Đã trộn ngẫu nhiên {len(queue)} bài trong hàng đợi trên Discord! 🔀"

    if act == "autoplay":
        m = (query or "").strip().lower()
        if not hasattr(music_cog, "autoplay_mode"):
            music_cog.autoplay_mode = {}
        if m in ("on", "true", "1", "bat"):
            new_state = True
        elif m in ("off", "false", "0", "tat"):
            new_state = False
        else:
            new_state = not bool(music_cog.autoplay_mode.get(guild.id, False))
        music_cog.autoplay_mode[guild.id] = new_state
        if callable(getattr(music_cog, "update_player_message", None)):
            await music_cog.update_player_message(guild.id)
        return True, (
            "Đã bật chế độ Autoplay Radio trên Discord! Hết hàng đợi sẽ tự phát bài cùng gu. ♾️"
            if new_state
            else "Đã tắt chế độ Autoplay Radio trên Discord."
        )

    if act == "volume":
        cur_pct = int(round(float(music_cog.volumes.get(guild.id, 1.0)) * 100))
        q = (query or "").strip()
        if q.startswith("+") and q[1:].isdigit():
            new_pct = cur_pct + int(q[1:])
        elif q.startswith("-") and q[1:].isdigit():
            new_pct = cur_pct - int(q[1:])
        elif q.isdigit():
            new_pct = int(q)
        else:
            return True, f"Âm lượng nhạc Discord hiện tại là {cur_pct}%."
        clamped = max(10, min(100, new_pct))
        new_vol = round(clamped / 100.0, 2)
        music_cog.volumes[guild.id] = new_vol
        vc_vol = getattr(guild, "voice_client", None)
        if vc_vol and getattr(vc_vol, "source", None) is not None and hasattr(vc_vol.source, "volume"):
            vc_vol.source.volume = new_vol
        if callable(getattr(music_cog, "update_player_message", None)):
            await music_cog.update_player_message(guild.id)
        return True, f"Đã đặt âm lượng nhạc Discord ở mức {clamped}%! 🔊"

    vc = getattr(guild, "voice_client", None)
    if vc is None:
        return False, "Bot Discord chưa ở trong kênh thoại nào cả."

    is_playing = bool(vc.is_playing())
    is_paused = bool(vc.is_paused())

    if act == "skip":
        if is_playing or is_paused:
            music_cog._manual_action[guild.id] = "skip"
            vc.stop()
            return True, "Tớ đã bỏ qua bài hiện tại trên Discord rồi đó!"
        return False, "Hiện không có bài hát nào đang phát trên Discord."

    if act == "pause":
        if is_playing:
            vc.pause()
            if callable(getattr(music_cog, "mark_paused", None)):
                music_cog.mark_paused(guild.id)
            await music_cog.update_player_message(guild.id)
            return True, "Tớ đã tạm dừng nhạc trên Discord rồi nhé!"
        return False, "Nhạc trên Discord hiện không đang phát."

    if act == "resume":
        if is_paused:
            vc.resume()
            if callable(getattr(music_cog, "mark_resumed", None)):
                music_cog.mark_resumed(guild.id)
            await music_cog.update_player_message(guild.id)
            return True, "Tớ tiếp tục phát nhạc trên Discord cho cậu rồi nè!"
        return False, "Nhạc trên Discord không ở trạng thái tạm dừng."

    if act == "stop":
        await music_cog._stop_playback(guild.id, vc)
        return True, "Tớ đã dừng phát nhạc và rời kênh thoại Discord rồi nhé!"

    return False, f"Hành động nhạc không hợp lệ: {act}"
