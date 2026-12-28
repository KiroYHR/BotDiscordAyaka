"""Đọc ngữ cảnh thời gian thực đa máy chủ (hỗ trợ cả server nhỏ lẫn cộng đồng lớn)."""

import datetime
import logging
import time
from typing import Any, Optional

import discord

from core import config
from core.guardrails import has_phrase, strip_accents

logger = logging.getLogger("AyakaServerContext")

VN_TZ = datetime.timezone(datetime.timedelta(hours=7))
_WEEKDAYS_VI = (
    "Thứ Hai",
    "Thứ Ba",
    "Thứ Tư",
    "Thứ Năm",
    "Thứ Sáu",
    "Thứ Bảy",
    "Chủ Nhật",
)

_PRESENCE_TTL_SEC = 60.0
# {guild_id: (timestamp, online_count, member_count)}
_PRESENCE_CACHE: dict[int, tuple[float, int, int]] = {}


def format_vietnam_datetime(now_vn: Optional[datetime.datetime] = None) -> str:
    """Định dạng thứ, ngày, tháng, năm & giờ hiện tại theo múi giờ Việt Nam (UTC+7)."""
    dt = (now_vn or datetime.datetime.now(VN_TZ)).astimezone(VN_TZ)
    weekday = _WEEKDAYS_VI[dt.weekday()]
    return f"{weekday}, {dt.strftime('%d/%m/%Y — %H:%M')} (UTC+7)"


def clear_presence_cache() -> None:
    """Xóa cache online count (hữu ích khi test)."""
    _PRESENCE_CACHE.clear()


def _infer_channel_purpose(name: str, topic: str = "") -> str:
    norm_name = strip_accents(name)
    topic_clean = (topic or "").strip()
    if topic_clean:
        return topic_clean[:90]
    if any(k in norm_name for k in ("ban tin", "thong bao", "news", "announcement", "yashiro")):
        return "bản tin tự động 06:00 sáng (thời tiết) & 22:00 tối (nhắc đi ngủ)"
    if any(k in norm_name for k in ("gacha", "roll", "cau nguyen", "wish")):
        return "quay Gacha (!gacha 1 / !gacha 10) & khoe nhân vật"
    if any(k in norm_name for k in ("code", "giftcode", "redeem")):
        return "xem & chia sẻ Giftcode HoYoverse (!giftcode)"
    if any(k in norm_name for k in ("nhac", "music", "song", "radio")):
        return "gọi nhạc (!play / !ytm) & xem lời bài hát (!lyrics)"
    if any(k in norm_name for k in ("bot", "test", "command", "lenh", "spam")):
        return "thử lệnh bot, minigame (!wheel, !caro, !trivia) & kiểm tra tính năng"
    if any(k in norm_name for k in ("chung", "general", "chat", "tro chuyen", "sanh")):
        return "kênh trò chuyện chính của server"
    if any(k in norm_name for k in ("anh", "media", "art", "meme", "screenshot")):
        return "chia sẻ ảnh, khoảnh khắc game & bộ lọc ảnh (!filter)"
    if any(k in norm_name for k in ("huong dan", "guide", "welcome", "chao mung", "rule", "luat")):
        return "hướng dẫn người mới & chào đón thành viên"
    return "kênh thảo luận của server"


def _resolve_guild_counts_from_members(guild: Any) -> tuple[Optional[int], int]:
    members = list(getattr(guild, "members", None) or [])
    member_count = int(getattr(guild, "member_count", 0) or len(members) or 0)
    online_count: Optional[int] = None
    if members:
        statuses = [getattr(m, "status", None) for m in members]
        if any(st is not None for st in statuses):
            online_count = sum(
                1 for st in statuses
                if st is not None and str(st).lower() not in ("offline", "invisible")
            )
    return online_count, member_count


async def _fetch_live_counts(guild: Any, bot: Optional[Any]) -> tuple[Optional[int], int]:
    gid = getattr(guild, "id", None)
    now = time.time()
    if gid is not None:
        cached = _PRESENCE_CACHE.get(int(gid))
        if cached and (now - cached[0]) < _PRESENCE_TTL_SEC:
            return cached[1], cached[2]

    online_count, member_count = _resolve_guild_counts_from_members(guild)

    # Dùng fetch_guild(with_counts=True) để lấy số người online chính xác mà KHÔNG cần Presence Intent
    fetch_guild_fn = getattr(bot, "fetch_guild", None) if bot else None
    if gid is not None and callable(fetch_guild_fn):
        try:
            detailed = await fetch_guild_fn(int(gid), with_counts=True)
            approx_online = getattr(detailed, "approximate_presence_count", None)
            approx_total = getattr(detailed, "approximate_member_count", None)
            if approx_online is not None:
                online_count = int(approx_online)
            if approx_total is not None and int(approx_total) > 0:
                member_count = int(approx_total)
        except Exception as exc:
            logger.debug(f"Không thể fetch_guild(with_counts=True) cho {gid}: {exc}")

    if gid is not None and online_count is not None:
        _PRESENCE_CACHE[int(gid)] = (now, online_count, member_count)
    return online_count, member_count


def _extract_owner_and_admins(guild: Any) -> tuple[str, list[str]]:
    owner = getattr(guild, "owner", None)
    owner_id = getattr(guild, "owner_id", None)
    if not owner and owner_id and callable(getattr(guild, "get_member", None)):
        owner = guild.get_member(owner_id)

    owner_name = ""
    if owner:
        owner_name = str(getattr(owner, "display_name", None) or getattr(owner, "name", "") or "")
    elif owner_id:
        owner_name = f"ID `{owner_id}`"

    admins: list[str] = []
    for member in getattr(guild, "members", None) or []:
        if getattr(member, "bot", False):
            continue
        perms = getattr(member, "guild_permissions", None)
        if perms and getattr(perms, "administrator", False):
            name = str(getattr(member, "display_name", None) or getattr(member, "name", "") or "")
            if name and name != owner_name and name not in admins:
                admins.append(name)
                if len(admins) >= 5:
                    break
    return owner_name, admins


async def collect_server_snapshot(
    guild: Optional[discord.Guild],
    bot: Optional[Any] = None,
) -> dict[str, Any]:
    """Thu thập toàn bộ thông tin live của server hiện tại để cấp cho cả AI lẫn Local Fallback."""
    if not guild:
        return {"has_guild": False}

    online_count, member_count = await _fetch_live_counts(guild, bot)
    owner_name, admins = _extract_owner_and_admins(guild)

    text_channels: list[dict[str, str]] = []
    me = getattr(guild, "me", None)
    for ch in getattr(guild, "text_channels", None) or []:
        if me is not None:
            perms_fn = getattr(ch, "permissions_for", None)
            if callable(perms_fn):
                perms = perms_fn(me)
                if not getattr(perms, "view_channel", True):
                    continue
        ch_name = str(getattr(ch, "name", "") or "")
        ch_topic = str(getattr(ch, "topic", "") or "")
        ch_mention = str(getattr(ch, "mention", f"#{ch_name}"))
        text_channels.append({
            "name": ch_name,
            "norm_name": strip_accents(ch_name),
            "mention": ch_mention,
            "purpose": _infer_channel_purpose(ch_name, ch_topic),
        })

    voice_channels: list[dict[str, Any]] = []
    active_voice_users: list[str] = []
    for vch in getattr(guild, "voice_channels", None) or []:
        v_name = str(getattr(vch, "name", "") or "")
        v_members = [
            str(getattr(m, "display_name", None) or getattr(m, "name", ""))
            for m in (getattr(vch, "members", None) or [])
            if not getattr(m, "bot", False)
        ]
        active_voice_users.extend(v_members)
        voice_channels.append({"name": v_name, "active_members": v_members})

    from cogs.sys_cog import find_news_channel

    news_ch = find_news_channel(guild)
    news_mention = str(getattr(news_ch, "mention", f"#{getattr(news_ch, 'name', '')}")) if news_ch else ""

    temp_voice_hub = ""
    now_playing = ""
    if bot:
        srv_cog = bot.get_cog("ServerCog")
        hub_id = srv_cog.hub_channels.get(str(guild.id), "") if srv_cog else ""
        if hub_id and callable(getattr(guild, "get_channel", None)):
            hub_ch = guild.get_channel(int(hub_id))
            temp_voice_hub = str(getattr(hub_ch, "mention", getattr(hub_ch, "name", f"ID {hub_id}"))) if hub_ch else f"ID {hub_id}"

        music_cog = bot.get_cog("MusicCog")
        if music_cog and hasattr(music_cog, "current_song"):
            cur = music_cog.current_song.get(guild.id)
            if isinstance(cur, dict):
                now_playing = str(cur.get("title") or "")
            elif cur:
                now_playing = str(cur)

    return {
        "has_guild": True,
        "guild_name": str(getattr(guild, "name", "Server Discord")),
        "guild_id": str(getattr(guild, "id", "")),
        "member_count": member_count,
        "online_count": online_count,
        "owner_name": owner_name,
        "admins": admins,
        "channels": text_channels,
        "voice_channels": voice_channels,
        "active_voice_users": active_voice_users,
        "news_channel": news_mention,
        "temp_voice_hub": temp_voice_hub,
        "now_playing": now_playing,
        "dashboard_url": config.WEB_BASE_URL,
    }


def format_context_for_prompt(snapshot: dict[str, Any]) -> str:
    """Định dạng thời gian thực Việt Nam & ngữ cảnh server ngắn gọn để đưa vào System Prompt của AI."""
    now_line = f"- Thời gian hiện tại (Việt Nam UTC+7): {format_vietnam_datetime()}"
    if not snapshot.get("has_guild"):
        return f"{now_line}\n- Người dùng đang nhắn tin riêng (DM) nên không có thông tin kênh server cụ thể."

    online_txt = (
        f"{snapshot['online_count']} người đang online"
        if snapshot.get("online_count") is not None
        else "chưa rõ số người online"
    )
    lines = [
        now_line,
        f"- Tên server: {snapshot['guild_name']}",
        f"- Thành viên: {snapshot['member_count']} ({online_txt})",
    ]
    if snapshot.get("owner_name"):
        lines.append(f"- Chủ server (Owner): {snapshot['owner_name']}")
    if snapshot.get("admins"):
        lines.append(f"- Quản trị viên (Admin): {', '.join(snapshot['admins'])}")

    channels = snapshot.get("channels") or []
    if channels:
        lines.append("- Các kênh chat hiện có:")
        for ch in channels[:15]:
            lines.append(f"  • #{ch['name']}: {ch['purpose']}")

    voice_chs = snapshot.get("voice_channels") or []
    if voice_chs:
        voice_summary = ", ".join(
            f"{v['name']} ({len(v['active_members'])} người)" if v["active_members"] else v["name"]
            for v in voice_chs[:10]
        )
        lines.append(f"- Kênh thoại: {voice_summary}")

    if snapshot.get("news_channel"):
        lines.append(f"- Kênh bản tin tự động (06:00 thời tiết & 22:00 nhắc ngủ): {snapshot['news_channel']}")
    if snapshot.get("temp_voice_hub"):
        lines.append(f"- Kênh Voice Hub tự tạo phòng riêng: {snapshot['temp_voice_hub']}")
    else:
        lines.append("- Phòng thoại tự động (Temp Voice): chưa bật (dùng !tempvoice setup)")
    if snapshot.get("now_playing"):
        lines.append(f"- Nhạc đang phát trên server: {snapshot['now_playing']}")

    lines.append(f"- Web Dashboard: {snapshot.get('dashboard_url', config.WEB_BASE_URL)}")
    lines.append("- Lưu ý: Server hiện KHÔNG chia Role — mọi thành viên đều dùng tự do các lệnh giải trí.")
    lines.append(
        "- Các lệnh bot chính: !help, !daily (+160💎), !monthly (+1600💎), !gacha 1/10, "
        "!rank, !shop, !buy, !bag, !equip, !give, !play, !ytm, !lyrics, !poll, !remind, "
        "!tempvoice, !wheel, !caro, !coinflip, !rps, !trivia, !giftcode, !hoyoreset, !gs/!hsr/!zzz, !filter."
    )
    return "\n".join(lines)


def _find_matching_channels(norm_text: str, snapshot: dict[str, Any]) -> list[dict[str, str]]:
    channels = snapshot.get("channels") or []
    exact_matches = [ch for ch in channels if ch["norm_name"] and has_phrase(norm_text, ch["norm_name"])]
    if exact_matches:
        return exact_matches

    hints: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
        (("gacha", "roll", "cau nguyen"), ("gacha", "roll", "wish")),
        (("code", "giftcode", "redeem"), ("code", "giftcode", "redeem")),
        (("ban tin", "thong bao", "news", "thoi tiet", "nhac ngu"), ("ban tin", "thong bao", "news", "yashiro")),
        (("test", "thu lenh", "bot"), ("bot", "test", "command")),
        (("nhac", "music"), ("nhac", "music")),
        (("chung", "general", "chat"), ("chung", "general", "chat")),
        (("anh", "media", "art", "meme"), ("anh", "media", "art", "meme")),
    ]
    matched: list[dict[str, str]] = []
    for ch in channels:
        for query_kws, ch_kws in hints:
            if any(has_phrase(norm_text, qk) for qk in query_kws) and any(ck in ch["norm_name"] for ck in ch_kws):
                matched.append(ch)
                break
    return matched


def answer_natural_server_question(
    norm_text: str,
    snapshot: dict[str, Any],
) -> Optional[tuple[str, str]]:
    """Trả lời tự nhiên các câu hỏi trực tiếp về server đang chạy (dùng cho Local Fallback)."""
    if not snapshot.get("has_guild"):
        if any(has_phrase(norm_text, kw) for kw in ("thong tin server", "chu server", "bao nhieu nguoi online", "kenh nao", "moi vao")):
            return (
                "🏯 Thông Tin Máy Chủ",
                "Cậu đang nhắn riêng cho Ayaka nên tớ chưa thấy dữ liệu kênh của một server cụ thể. "
                "Hãy `@tag` tớ ngay trong kênh của server để tớ kiểm tra trực tiếp cho cậu nhé! 🌸",
            )
        return None

    gname = snapshot["guild_name"]

    # 1) Hướng dẫn người mới vào server
    if any(has_phrase(norm_text, kw) for kw in ("moi vao", "nguoi moi", "lam gi truoc", "bat dau tu dau", "server nay co gi", "server nay choi gi", "choi gi o day")):
        channels = snapshot.get("channels") or []
        ch_bullets = "\n".join(f"• {c['mention']} — {c['purpose']}" for c in channels[:6])
        if not ch_bullets:
            ch_bullets = "• Hãy gõ **`!help`** để mở sổ tay lệnh đầy đủ."
        return (
            f"🌸 Chào Mừng Cậu Đến Với {gname}!",
            (
                "Người mới vào server cậu làm theo 3 bước nhẹ nhàng này nha:\n"
                "1. Gõ **`!daily`** (nhận **160 💎**) và **`!monthly`** (nhận **1.600 💎** đầu tháng).\n"
                "2. Ghé các kênh của server:\n"
                f"{ch_bullets}\n"
                "3. Thử **`!gacha 10`**, **`!rank`**, **`!shop`**, hoặc nghe nhạc cùng mọi người bằng **`!ytm <tên bài>`**!\n\n"
                f"🌐 Xem Bộ Sưu Tập & Cửa Hàng tại: {snapshot['dashboard_url']}"
            ),
        )

    # 2) Chủ server / Admin
    if any(has_phrase(norm_text, kw) for kw in ("chu server", "ai tao server", "owner", "admin", "quan tri", "ai quan ly", "ai la chu")):
        owner_txt = snapshot.get("owner_name") or "chưa xác định được tên"
        admins = snapshot.get("admins") or []
        admin_line = f"\n• **Quản trị viên khác:** {', '.join(admins)}" if admins else ""
        return (
            f"👑 Ban Quản Trị — {gname}",
            (
                f"• **Chủ server:** **{owner_txt}**{admin_line}\n"
                "• Server hiện không chia Role phức tạp — mọi thành viên đều có thể dùng tự do các tính năng của Ayaka! 🌸"
            ),
        )

    # 3) Số người đang online / tổng thành viên / ai trong voice
    if any(has_phrase(norm_text, kw) for kw in ("online", "bao nhieu thanh vien", "may thanh vien", "server dong khong", "ai dang trong voice", "dang o voice", "bao nhieu nguoi")):
        online = snapshot.get("online_count")
        total = snapshot.get("member_count", 0)
        online_line = f"**{online:,}** người đang online" if online is not None else "chưa lấy được trạng thái online lúc này"
        voice_users = snapshot.get("active_voice_users") or []
        voice_line = (
            f"\n• **Đang trong kênh thoại:** {', '.join(voice_users[:10])}"
            if voice_users
            else "\n• **Kênh thoại:** Hiện đang yên tĩnh chưa có ai."
        )
        return (
            f"👥 Hoạt Động Hiện Tại — {gname}",
            f"• **Tổng thành viên:** **{total:,}** Nhà Lữ Hành\n• **Trực tuyến:** {online_line}{voice_line}",
        )

    # 4) Tìm kênh cụ thể / hỏi danh sách kênh
    asks_channel_list = any(has_phrase(norm_text, kw) for kw in ("co nhung kenh nao", "danh sach kenh", "tat ca kenh", "cac kenh", "kenh nao"))
    asks_channel_where = any(has_phrase(norm_text, kw) for kw in ("kenh", "channel", "o dau"))
    if asks_channel_list:
        channels = snapshot.get("channels") or []
        ch_lines = "\n".join(f"• {c['mention']} — {c['purpose']}" for c in channels[:12]) or "*(Chưa đọc được danh sách kênh)*"
        voice_chs = snapshot.get("voice_channels") or []
        v_line = f"\n\n🎙️ **Kênh thoại:** " + ", ".join(v["name"] for v in voice_chs[:8]) if voice_chs else ""
        return (f"📺 Các Kênh Của {gname}", ch_lines + v_line)

    if asks_channel_where:
        matched = _find_matching_channels(norm_text, snapshot)
        if matched:
            lines = "\n".join(f"• {c['mention']} — {c['purpose']}" for c in matched[:5])
            return (f"📍 Kênh Cậu Đang Tìm Tại {gname}", lines)

    # 5) Tổng quan server
    if any(has_phrase(norm_text, kw) for kw in ("thong tin server", "server nay", "may chu", "gioi thieu server")):
        online = snapshot.get("online_count")
        online_txt = f" (**{online:,}** online)" if online is not None else ""
        news_line = snapshot.get("news_channel") or "⚠️ Chưa tìm thấy `#bản-tin-hiệp-hội-yashiro`"
        hub_line = snapshot.get("temp_voice_hub") or "Chưa bật (`!tempvoice setup`)"
        owner_line = snapshot.get("owner_name") or "Chưa rõ"
        music_line = f"\n• **Đang phát nhạc:** {snapshot['now_playing']}" if snapshot.get("now_playing") else ""
        return (
            f"🏯 Thông Tin Server — {gname}",
            (
                f"• **Chủ server:** **{owner_line}**\n"
                f"• **Thành viên:** **{snapshot['member_count']:,}** Nhà Lữ Hành{online_txt}\n"
                f"• **Số kênh:** **{len(snapshot.get('channels') or [])}** kênh chat • **{len(snapshot.get('voice_channels') or [])}** kênh thoại\n"
                f"• **Bản tin 06:00 & 22:00:** {news_line}\n"
                f"• **Voice Hub tự tạo phòng:** {hub_line}{music_line}\n"
                f"• **Web Dashboard:** {snapshot['dashboard_url']}\n\n"
                "💡 *Thử hỏi: `mình mới vào làm gì trước?`, `kênh gacha ở đâu?`, hoặc `ai đang online?`*"
            ),
        )

    return None
