"""Thực thi lệnh Discord trực tiếp qua giọng nói từ Project AIRI 3D & hợp nhất ký ức chủ bot (Giai đoạn 16)."""

import logging
import re
from typing import Any, Optional

from core import config
from core.guardrails import has_phrase, strip_accents
from core.server_context import collect_server_snapshot
from data.shop_items import SHOP_PETS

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


async def _handle_music_play(
    query: str,
    bot: Any,
    owner_ctx: dict[str, Any],
) -> str:
    guild = owner_ctx.get("guild")
    if guild is None:
        return "Ayaka chưa kết nối tới máy chủ Discord nào để phát nhạc lúc này, cậu kiểm tra lại bot giúp tớ nhé! 🌸"

    music_cog = bot.get_cog("MusicCog") if bot and callable(getattr(bot, "get_cog", None)) else None
    if music_cog is None:
        return "Mô-đun phát nhạc trên Discord hiện chưa sẵn sàng, cậu thử lại sau một chút nhé!"

    owner_member = owner_ctx.get("owner_member")
    member_voice = getattr(owner_member, "voice", None) if owner_member is not None else None
    target_channel = getattr(member_voice, "channel", None) if member_voice is not None else None
    if target_channel is None:
        return (
            f"Cậu hãy vào một kênh thoại trong **{getattr(guild, 'name', 'server Discord')}** trước, "
            "rồi gọi lại để Ayaka bật nhạc cho cậu nghe nhé! 🎵"
        )

    vc = getattr(guild, "voice_client", None)
    try:
        if vc is None:
            vc = await target_channel.connect(timeout=20.0, reconnect=True)
        elif getattr(vc, "channel", None) != target_channel:
            await vc.move_to(target_channel)
    except Exception as exc:
        logger.warning(f"Lỗi kết nối voice Discord từ AIRI 3D: {exc}")
        return f"Ayaka chưa vào được kênh thoại **{target_channel.name}** lúc này: {str(exc)[:80]}"

    default_ch_id = owner_ctx.get("default_channel_id") or 0
    if default_ch_id and callable(getattr(guild, "get_channel", None)):
        text_ch = guild.get_channel(int(default_ch_id))
        if text_ch is not None and hasattr(music_cog, "last_text_channel"):
            music_cog.last_text_channel[guild.id] = text_ch

    requester = getattr(owner_member, "mention", None) or owner_ctx.get("owner_name") or "Nhà Lữ Hành"
    try:
        song_info = await music_cog.extract_info(query, requester, prefer_ytmusic=True)
        queue = music_cog.get_queue(guild.id)
        queue.append(song_info)
        title = str(song_info.get("title") or query)
        is_busy = bool(music_cog.is_playing.get(guild.id, False)) or bool(vc.is_playing() or vc.is_paused())
        if not is_busy:
            bot.loop.create_task(music_cog._async_play_next(guild.id))
            return f"Ayaka đã vào kênh **{target_channel.name}** và bắt đầu phát **{title}** trên Discord rồi đó! 🎵"
        await music_cog.update_player_message(guild.id)
        return f"Ayaka đã thêm **{title}** vào hàng đợi phát nhạc trên Discord rồi nhé! 🎶"
    except Exception as exc:
        logger.warning(f"Lỗi phát nhạc '{query}' từ AIRI 3D: {exc}")
        return f"Xin lỗi cậu, tớ chưa tìm hoặc phát được bài **{query}** lúc này."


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

    # 4) Điều khiển nhạc voice Discord
    music_cog = bot.get_cog("MusicCog") if bot and callable(getattr(bot, "get_cog", None)) else None
    vc = getattr(guild, "voice_client", None) if guild is not None else None
    mentions_voice_scope = any(has_phrase(norm, kw) for kw in _VOICE_SCOPE_KWS)
    is_explicit_cmd = low.startswith(("!play ", "!ytm ", "!p "))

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
) -> tuple[bool, str]:
    """Điều khiển phát nhạc Discord từ API (/v1/music/control) cho Minecraft / công cụ ngoài."""
    act = (action or "").strip().lower()
    guild = owner_ctx.get("guild")
    if guild is None:
        return False, "Ayaka chưa kết nối tới máy chủ Discord nào lúc này."

    music_cog = bot.get_cog("MusicCog") if bot and callable(getattr(bot, "get_cog", None)) else None
    if music_cog is None:
        return False, "Mô-đun phát nhạc trên Discord hiện chưa sẵn sàng."

    if act == "play":
        clean_q = _clean_music_query(query)
        if not clean_q:
            return False, "Cậu hãy nói rõ tên bài hát hoặc link muốn phát nhé!"
        msg = await _handle_music_play(clean_q, bot, owner_ctx)
        ok = "bắt đầu phát" in msg or "đã thêm" in msg
        return ok, msg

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
