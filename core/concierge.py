"""Trợ lý Hybrid Kamisato Ayaka: Priority-0 Guardrail -> Live Context -> Free LLM -> Local Fallback."""

from dataclasses import dataclass
import json
import os
import random
import time
from typing import Any, Optional

import aiohttp
import discord

from core import config
from core.actions import (
    AlarmCancelView,
    MusicSuggestView,
    detect_music_intent,
    handle_memory_command,
    parse_natural_alarm,
)
from core.web_search import (
    detect_web_search_query,
    format_web_search_fact,
    web_search_snippets,
)
from data.shop_items import get_affection_tier
from core.guardrails import (
    build_refusal_reply,
    check_safety_and_scope,
    has_phrase,
    strip_accents,
)
from core.hoyo_wiki import (
    build_wiki_entity_embed,
    extract_wiki_candidate,
    fetch_hoyo_wiki_entity,
    format_wiki_entity_fact,
)
from core.llm_client import generate_ayaka_ai_reply, has_any_llm_key
from core.server_context import (
    answer_natural_server_question,
    collect_server_snapshot,
    format_context_for_prompt,
    format_vietnam_datetime,
)

__all__ = [
    "ConciergeResult",
    "build_concierge_embed",
    "fetch_hoyo_live_versions",
    "format_hoyo_versions_text",
    "generate_concierge_response",
    "parse_hoyo_branches_payload",
    "reset_hoyo_version_cache",
    "strip_accents",
]

HOYO_BRANCHES_URL = "https://sg-hyp-api.hoyoverse.com/hyp/hyp-connect/api/getGameBranches?launcher_id=VYTpXlbWo8"
_HOYO_BIZ_MAP = {
    "hk4e_global": ("genshin", "Genshin Impact", "🌍"),
    "hkrpg_global": ("hsr", "Honkai: Star Rail", "🚂"),
    "nap_global": ("zzz", "Zenless Zone Zero", "📼"),
    "bh3_global": ("hi3", "Honkai Impact 3rd", "⚔️"),
    "hyg_global": ("petit", "Petit Planet", "🪐"),
}
_HOYO_VERSION_TTL_SEC = 3600.0  # 1 giờ
_HOYO_VERSION_CACHE: tuple[float, dict[str, dict[str, str]]] = (0.0, {})

_DATE_QUERY_KWS = (
    "hom nay ngay may",
    "hom nay la ngay may",
    "ngay may roi",
    "hom nay thu may",
    "hom nay la thu may",
    "bay gio may gio",
    "may gio roi",
    "thoi gian hien tai",
)
_VERSION_QUERY_KWS = (
    "phien ban",
    "version",
    "ver may",
    "ban cap nhat",
    "update moi nhat",
    "ban moi nhat",
    "dang ban may",
    "tai truoc",
    "pre download",
)
_GIFTCODE_QUERY_KWS = ("giftcode", "code game", "code moi", "code genshin", "code gs", "code hsr", "code star rail", "code zzz", "code zenless", "xin code")


def _detect_giftcode_game_key(norm: str) -> Optional[str]:
    if not any(has_phrase(norm, kw) for kw in _GIFTCODE_QUERY_KWS):
        return None
    if any(has_phrase(norm, k) for k in ("kenh code", "o dau", "tim kenh")):
        return None
    if any(has_phrase(norm, k) for k in ("zzz", "zenless")):
        return "nap"
    if any(has_phrase(norm, k) for k in ("hsr", "star rail")):
        return "hkrpg"
    return "genshin"


def reset_hoyo_version_cache() -> None:
    global _HOYO_VERSION_CACHE
    _HOYO_VERSION_CACHE = (0.0, {})


def _format_version(ver: str) -> str:
    parts = (ver or "").strip().split(".")
    if len(parts) == 3 and parts[2] == "0":
        return f"{parts[0]}.{parts[1]}"
    return ".".join(parts)


def parse_hoyo_branches_payload(payload: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Chuyển JSON từ HoYoverse Launcher API (getGameBranches) thành dict phiên bản trực tiếp theo từng game."""
    parsed: dict[str, dict[str, str]] = {}
    data_obj = payload.get("data") or {}
    items = data_obj.get("game_branches") or data_obj.get("game_packages") or []
    for entry in items:
        biz = str((entry.get("game") or {}).get("biz") or "")
        meta = _HOYO_BIZ_MAP.get(biz)
        if not meta or meta[0] in parsed:
            continue
        key, title, emoji = meta
        main_obj = entry.get("main") or {}
        pre_obj = entry.get("pre_download") or {}
        live_raw = str(main_obj.get("tag") or (main_obj.get("major") or {}).get("version") or "").strip()
        pre_raw = str(pre_obj.get("tag") or (pre_obj.get("major") or {}).get("version") or "").strip()
        if not live_raw:
            continue
        parsed[key] = {
            "title": title,
            "emoji": emoji,
            "live": _format_version(live_raw),
            "pre": _format_version(pre_raw) if pre_raw else "",
        }
    return parsed


parse_hoyo_packages_payload = parse_hoyo_branches_payload


async def fetch_hoyo_live_versions() -> dict[str, dict[str, str]]:
    """Lấy phiên bản chính thức đang chạy của Genshin, HSR, ZZZ, HI3, Petit Planet (cache 1 giờ)."""
    global _HOYO_VERSION_CACHE
    now = time.time()
    cached_at, cached_data = _HOYO_VERSION_CACHE
    if cached_data and (now - cached_at) < _HOYO_VERSION_TTL_SEC:
        return dict(cached_data)

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                HOYO_BRANCHES_URL,
                headers={"User-Agent": "AyakaDiscordBot/1.0"},
                timeout=aiohttp.ClientTimeout(total=6.0),
            ) as resp:
                if resp.status == 200:
                    parsed = parse_hoyo_branches_payload(await resp.json())
                    if parsed:
                        _HOYO_VERSION_CACHE = (now, parsed)
                        return dict(parsed)
    except Exception:
        pass
    return dict(cached_data)


def format_hoyo_versions_text(versions: dict[str, dict[str, str]], norm_query: str = "") -> str:
    if not versions:
        return ""
    game_filters = (
        ("genshin", ("genshin", "gs", "gi")),
        ("hsr", ("hsr", "star rail", "honkai star rail")),
        ("zzz", ("zzz", "zenless")),
        ("hi3", ("hi3", "honkai impact")),
        ("petit", ("petit planet", "petit")),
    )
    selected_keys = [k for k, kws in game_filters if any(has_phrase(norm_query, kw) for kw in kws)]
    keys_to_show = selected_keys or ["genshin", "hsr", "zzz", "hi3", "petit"]

    lines: list[str] = []
    for key in keys_to_show:
        info = versions.get(key)
        if not info:
            continue
        pre_txt = f" *(đã mở tải trước **{info['pre']}**)*" if info.get("pre") else ""
        lines.append(f"• {info['emoji']} **{info['title']}:** phiên bản **`{info['live']}`**{pre_txt}")
    return "\n".join(lines)

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHARACTERS_FILE = os.path.join(ROOT_DIR, "data", "characters.json")

GAME_META: dict[str, dict[str, Any]] = {
    "genshin": {"title": "Genshin Impact", "emoji": "🌍", "color": 0x48C9B0},
    "hsr": {"title": "Honkai: Star Rail", "emoji": "🚂", "color": 0x9B59B6},
    "zzz": {"title": "Zenless Zone Zero", "emoji": "📼", "color": 0xE67E22},
}

CHAR_ALIASES: dict[str, str] = {
    "loi than": "Raiden Shogun",
    "raiden ei": "Raiden Shogun",
    "nham than": "Zhongli",
    "morax": "Zhongli",
    "thuy than": "Furina",
    "thao than": "Nahida",
    "kusanali": "Nahida",
    "phong than": "Venti",
    "barbatos": "Venti",
    "hoa than": "Mavuika",
    "dai herta": "The Herta",
    "childe": "Tartaglia",
    "ke lang thang": "Wanderer",
    "ayaka": "Kamisato Ayaka",
    "ayato": "Kamisato Ayato",
    "kazuha": "Kaedehara Kazuha",
    "kokomi": "Sangonomiya Kokomi",
    "ca map": "Ellen Joe",
    "miyabi": "Hoshimi Miyabi",
    "nha lu hanh": "Aether",
    "nha khai pha": "Caelus",
    "sam": "Firefly",
    "am nguyet quan": "Dan Heng • Imbibitor Lunae",
    "sieu cap dan heng": "Dan Heng • Imbibitor Lunae",
    "bac ha": "Citlali",
    "ben bigger": "Ben Bigger",
}

CORE_ARCHON_FACTS: tuple[tuple[tuple[str, ...], str], ...] = (
    (
        ("bang than", "tsaritsa", "anastasya"),
        "[BĂNG THẦN — THE TSARITSA / ANASTASYA]: Băng Thần (The Tsaritsa) tên thật là **Anastasya Feodorovna Snezhnaya** — Nữ hoàng hệ **Băng (Cung 5★)** cai trị quốc gia **Snezhnaya** (ra mắt chơi được ở bản **7.3**, lãnh đạo tối cao phía sau Fatui). TUYỆT ĐỐI KHÔNG nhầm Băng Thần với Raiden Shogun (Raiden Shogun là Lôi Thần của Inazuma)!",
    ),
    (
        ("loi than", "raiden ei", "raiden shogun", "beelzebul"),
        "[LÔI THẦN — RAIDEN EI / RAIDEN SHOGUN]: Lôi Thần cai quản **Inazuma** là **Raiden Ei (Beelzebul)**, sử dụng nguyên tố **Lôi** (chị gái song sinh tiền nhiệm là Raiden Makoto / Baal).",
    ),
    (
        ("nham than", "morax", "rex lapis", "zhongli"),
        "[NHAM THẦN — ZHONGLI / MORAX]: Nham Thần sáng lập **Liyue** là **Morax (Rex Lapis)**, hiện ẩn mình dưới nhân dạng **Zhongli** (nguyên tố **Nham**).",
    ),
    (
        ("phong than", "barbatos", "venti"),
        "[PHONG THẦN — VENTI / BARBATOS]: Phong Thần của **Mondstadt** là **Barbatos**, nay du ngoạn nhân gian với tên thi sĩ **Venti** (nguyên tố **Phong**).",
    ),
    (
        ("thao than", "kusanali", "buer", "nahida"),
        "[THẢO THẦN — NAHIDA / KUSANALI]: Thảo Thần hiện tại của **Sumeru** là **Nahida (Tiểu Vương Kusanali / Buer)** (nguyên tố **Thảo**).",
    ),
    (
        ("thuy than", "focalors", "furina"),
        "[THỦY THẦN — FOCALORS / FURINA]: Thủy Thần của **Fontaine** là **Focalors** (cùng **Furina** từng đóng vai Thủy Thần suốt 500 năm; Ngai Thần Thủy đã được phá hủy để trả lại quyền năng cho Long Vương Neuvillette).",
    ),
    (
        ("hoa than", "mavuika"),
        "[HỎA THẦN — MAVUIKA]: Hỏa Thần cai quản quốc gia chiến tranh **Natlan** là **Mavuika** (nguyên tố **Hỏa**).",
    ),
)

STOPWORDS = {
    "la", "ai", "gi", "nao", "o", "dau", "cua", "cho", "minh", "to", "tui", "ban", "cau",
    "hoi", "ve", "co", "duoc", "khong", "nhu", "the", "sao", "thi", "va", "voi", "hay",
    "nhe", "nha", "a", "ayaka", "kamisato", "bot", "em", "anh", "chi", "nhung", "cac",
    "mot", "hai", "trong", "ngoai", "tren", "duoi", "khi", "luc", "bao", "nhieu", "may",
    "ten", "game", "nay", "kia", "do", "bi", "mat", "lam", "cach", "dung", "lenh",
    "muon", "biet", "xem", "thu", "tim", "giup", "toi", "tai", "vi",
}

QUESTION_MARKERS = ("ai", "la gi", "ten gi", "o dau", "bao nhieu", "nhu the nao", "nao", "khi nao", "may gio", "tai sao")
AMBIGUOUS_SHORT_NAMES = {"ben", "an", "ei", "lu", "mei", "xi"}

GREETING_WORDS = {
    "", "hi", "hello", "chao", "xin chao", "hey", "ayaka", "kamisato ayaka",
    "help", "huong dan", "tro giup", "menu", "bat dau", "start",
}

SERVER_GUIDES: list[tuple[tuple[str, ...], str, str, int]] = [
    (
        ("nguyen thach", "kiem tien", "cay tien", "het tien", "het nguyen thach", "primogem", "daily", "monthly", "diem danh", "qua thang"),
        "💎 Cách Kiếm Nguyên Thạch Trên Server",
        (
            "Cậu có thể tích lũy **Nguyên Thạch 💎** mỗi ngày qua các hoạt động sau:\n"
            "• **`!daily`** (`!diemdanh`): Nhận **160 💎/ngày** + thưởng thêm từ Thú Cưng (tới `+40 💎/ngày`), reset lúc **03:00 sáng**.\n"
            "• **`!monthly`** (`!thang`): Nhận **1.600 💎/tháng** (10 lượt quay), reset mùng 1 hàng tháng.\n"
            "• **`!trivia`**: Trả lời đúng câu hỏi HoYoverse nhận **50 💎** (+thưởng Thú Cưng).\n"
            "• **`!wheel`**, **`!caro`**, **`!coinflip`**, **`!rps`**: Cược minigame nhân thưởng.\n"
            "• **`!give @bạn <số>`**: Nhờ bạn bè tặng thêm (tối đa 500 💎/tháng/người)."
        ),
        0x38BDF8,
    ),
    (
        ("pet", "thu cung", "dong hanh", "taroumaru", "pom pom", "bangboo eous", "tien linh", "shop", "cua hang", "mua pet", "mua thu cung", "mua buff", "mua do", "mua nen", "mua hang", "mua o dau", "mua bang", "cach mua", "buy", "bag", "tui do", "equip", "trang bi", "buff", "bua ho menh", "co 4 la", "nen the", "rank", "cap do", "exp", "bang xep hang", "leaderboard"),
        "🛒 Cửa Hàng, Thú Cưng & Thẻ Cấp Độ (!rank)",
        (
            "• **`!shop`** (hoặc tab **Hồ Sơ & Cửa Hàng** trên Web): Mua **Nền Thẻ `!rank`** (6 mẫu), **Thú Cưng Đồng Hành** (4 bé), và **Buff Minigame** (`🛡️ Bùa Hộ Mệnh`, `🍀 Cỏ 4 Lá`).\n"
            "• **Thú Cưng hiển thị ở đâu?** Sau khi **`!buy <mã>`** hoặc bấm **Nhận nuôi** trên Web, thú cưng được **tự động trang bị** ngay:\n"
            "  - Hiện huy hiệu ngay trên ảnh thẻ **`!rank`**.\n"
            "  - Hiện badge bên trái Sidebar & mục **Đang Trang Bị** trên Web Dashboard.\n"
            "  - Tự động cộng thêm **+20 đến +40 💎** khi **`!daily`** và **+10 đến +15 💎** khi thắng **`!trivia`**.\n"
            "• **`!bag`** xem túi đồ • **`!equip <mã>`** đổi đồ (`!equip none` để cất pet) • Nhắn tin mỗi phút nhận **+5 EXP**."
        ),
        0xFFB7C5,
    ),
    (
        ("gacha", "quay gacha", "quay x1", "quay x10", "quay nhan vat", "quay the", "roll", "cau nguyen", "bo suu tap", "kho nhan vat"),
        "🌠 Hệ Thống Gacha Đa Vũ Trụ",
        (
            "• **`!gacha 1`** (160 💎) hoặc **`!gacha 10`** (1.600 💎): Cầu nguyện **275 nhân vật** từ Genshin Impact, Honkai: Star Rail & Zenless Zone Zero.\n"
            "• **Thứ bậc hiếm:** `L` (Huyền thoại) → `SSR` (5★) → `SR` (4★) → `R` (3★).\n"
            "• **Bảo hiểm Pity:** Bảo hiểm **SR sau 10 lượt** và **SSR sau 100 lượt**.\n"
            "• Vào mục **Bộ Sưu Tập Gacha** trên Web Dashboard để lọc theo game, bậc, hệ nguyên tố và quay trực tiếp!"
        ),
        0xF5AF19,
    ),
    (
        ("nghe nhac", "phat nhac", "mo nhac", "bat nhac", "cach nghe nhac", "lenh nhac", "music", "play", "ytm", "ytmusic", "youtube music", "lyrics", "loi bai hat", "tempvoice", "phong thoai", "voice", "kenh thoai", "vname", "vlimit", "vlock", "vunlock"),
        "🎵 Âm Nhạc & Phòng Thoại Tự Động",
        (
            "• **`!ytm <tên bài/link>`**: Tìm & phát bản audio chính thức trên **YouTube Music** (ưu tiên luồng Opus 192 kbps sạch tiếng).\n"
            "• **`!play <tên/link>`** (`!p`): Phát nhạc từ YouTube / link YTM / SoundCloud.\n"
            "• **`!pause`**, **`!resume`**, **`!skip`**, **`!stop`**, **`!lyrics`**: Điều khiển trình phát & xem lời bài hát.\n"
            "• **`!tempvoice setup`** (`off`, `status`): Tạo kênh Hub — ai bấm vào sẽ tự mở một phòng thoại riêng.\n"
            "• **`!vname`**, **`!vlimit`**, **`!vlock`**, **`!vunlock`**: Chủ phòng thoại tạm tự chỉnh tên, giới hạn người & khóa phòng."
        ),
        0x8ACBEB,
    ),
    (
        ("poll", "binh chon", "vote", "remind", "nhac hen", "hen gio", "lich trinh", "bao thuc", "thoi tiet", "nhac ngu", "10h toi", "22h", "6h sang", "ban tin"),
        "⏰ Bình Chọn, Nhắc Hẹn & Lịch Trình Server",
        (
            "• **`!poll Câu hỏi | A | B`**: Tạo bảng bình chọn có nút bấm & thanh phần trăm trực tiếp.\n"
            "• **`!remind <thời_gian> <nội_dung>`** (vd: `!remind 30m Đánh boss`): Đặt nhắc hẹn cá nhân bền vững (`!reminders`, `!delremind <id>`).\n"
            "• **Báo thức cố định hằng ngày (UTC+7)** gửi vào `#bản-tin-hiệp-hội-yashiro`:\n"
            "  - **06:00 sáng:** Chào buổi sáng & dự báo thời tiết TP.HCM.\n"
            "  - **22:00 tối:** Nhắc nhở các Nhà Lữ Hành nghỉ ngơi đúng giờ.\n"
            "• Cậu cũng có thể tự thêm, xem hoặc **Gửi thử** lịch trình tùy chỉnh tại tab **Lịch Trình** trên Web Dashboard!"
        ),
        0x6366F1,
    ),
    (
        ("minigame", "tro choi", "wheel", "vong quay", "caro", "co caro", "xo", "coinflip", "tung xu", "rps", "oan tu ti", "trivia", "do vui"),
        "🎲 Minigame Giải Trí Cược Nguyên Thạch",
        (
            "• **`!wheel <cược>`**: Vòng quay may mắn kèm GIF động (hệ số thưởng lên tới **x5**).\n"
            "• **`!caro [@bạn] [cược]`**: Cờ Caro 5×5 (thắng 4 ô liên tiếp) đấu bạn bè hoặc AI Ayaka.\n"
            "• **`!coinflip <cược> [sấp/ngửa]`** & **`!rps <cược>`**: Cược nhanh với Ayaka.\n"
            "• **`!trivia`**: Đố vui kiến thức HoYoverse (**50 💎** + thưởng Thú Cưng)."
        ),
        0x7ED6A8,
    ),
    (
        ("give", "tang nguyen thach", "tang primo", "tang ban", "tang tien", "chuyen tien", "gui nguyen thach"),
        "🎁 Chuyển Tặng Nguyên Thạch",
        (
            "• Dùng **`!give @tên_bạn <số_lượng>`** (hoặc `!tang`) để tặng Nguyên Thạch cho bạn bè.\n"
            "• **Giới hạn chống spam:** Tối đa **500 💎/tháng** cho mỗi người nhận khác nhau (có thể tặng cho nhiều người bạn khác nhau)."
        ),
        0x8ACBEB,
    ),
    (
        ("giftcode", "code", "redeem", "uid", "hoyolab"),
        "🎮 Tiện Ích HoYoLAB & Giftcode",
        (
            "• **`!giftcode [gs|hsr|zzz]`**: Xem toàn bộ Giftcode còn hạn kèm link đổi nhanh.\n"
            "• **`!hoyoreset`**: Đồng hồ đếm ngược Reset Ngày / Tuần / Tháng (server Asia).\n"
            "• **`!gs <UID>`**, **`!hsr <UID>`**, **`!zzz <UID>`**: Tra cứu hồ sơ người chơi HoYoLAB."
        ),
        0x48C9B0,
    ),
    (
        ("filter", "loc anh", "chinh anh", "bo loc"),
        "🖼️ Bộ Lọc Ảnh Nhanh",
        (
            "• Đính kèm ảnh hoặc reply tin nhắn có ảnh rồi gõ **`!filter <blur|contour|emboss|bw>`** (hoặc `!boloc`) để Ayaka xử lý và gửi lại ngay!"
        ),
        0xA855F7,
    ),
]

HOYO_MECHANICS_FAQ: list[tuple[tuple[str, ...], str, str, int]] = [
    (
        ("nhua", "resin", "nhua co dac", "condensed resin", "hoi nhua", "la hoan", "abyss", "nha hat gia tuong"),
        "🌙 Cơ Chế Nhựa & Endgame Genshin Impact",
        (
            "• **Nhựa Nguyên Chất (Original Resin):** Giới hạn tối đa **200**, hồi **1 điểm mỗi 8 phút** (đầy 200 trong **26 giờ 40 phút**).\n"
            "• **Nhựa Cô Đọng (Condensed Resin):** Tốn 40 Nhựa + 1 Tinh Hạch để ghép, tối đa mang **5 viên** trong túi.\n"
            "• **La Hoàn Thâm Cảnh (Spiral Abyss):** Reset vào **ngày 16 hàng tháng** lúc 03:00 UTC+7.\n"
            "• **Nhà Hát Giả Tưởng (Imaginarium Theater):** Reset vào **ngày 1 hàng tháng** lúc 03:00 UTC+7."
        ),
        0x48C9B0,
    ),
    (
        ("suc manh khai pha", "trailblaze power", "the luc hsr", "sanh duong", "ke chuyen hu cau", "ao anh tan the"),
        "🚂 Sức Mạnh Khai Phá & Endgame Honkai: Star Rail",
        (
            "• **Sức Mạnh Khai Phá:** Giới hạn **240 điểm**, hồi **1 điểm mỗi 6 phút** (đầy 240 sau đúng **24 giờ**).\n"
            "• **Sức Mạnh Khai Phá Dự Bị:** Tự tích lũy khi đầy 240, tối đa **2.400 điểm** (tốc độ 1 điểm mỗi 18 phút).\n"
            "• **Sảnh Đường Lãng Quên / Kể Chuyện Hư Cấu / Ảo Ảnh Tận Thế:** Luân phiên cập nhật mỗi **2 tuần** vào thứ Hai (03:00 UTC+7)."
        ),
        0x9B59B6,
    ),
    (
        ("pin", "battery", "the luc zzz", "nang luong zzz", "shiyu", "hollow zero", "lo hong so 0"),
        "📼 Năng Lượng Pin & Endgame Zenless Zone Zero",
        (
            "• **Năng Lượng Pin (Battery Charge):** Giới hạn **240 điểm**, hồi **1 điểm mỗi 6 phút** + thêm **60 điểm** mỗi ngày khi uống cà phê tại quán Coff Cafe.\n"
            "• **Pin Dự Bị:** Tối đa **2.400 điểm** khi tràn giới hạn.\n"
            "• **Phòng Tuyến Shiyu & Chiến Trường Kịch Tính:** Reset định kỳ vào thứ Sáu, còn **Lỗ Hổng Số 0** reset hàng tuần vào thứ Hai lúc 03:00 UTC+7."
        ),
        0xE67E22,
    ),
    (
        ("50 50", "lech rate", "soft pity", "hard pity", "pity genshin", "pity hsr", "pity zzz", "banner vu khi", "non anh sang", "w engine", "bao hiem banner"),
        "🌠 Cơ Chế Banner & Pity Trong Game HoYoverse",
        (
            "• **Banner Nhân Vật (Genshin / HSR / ZZZ):** Soft pity bắt đầu từ lượt **74–75**, Hard pity là **90 lượt**. Khi ra 5★ đầu tiên sẽ có tỉ lệ **50/50** (nếu lệch sang nhân vật thường, lượt 5★ tiếp theo **chắc chắn 100%** là nhân vật UP).\n"
            "• **Genshin — Định Chuẩn Sáng Choáng (Capturing Radiance):** Cơ chế bảo hộ khi lệch 50/50 nhiều lần liên tiếp, giúp tỉ lệ thực tế nghiêng khoảng 55/45.\n"
            "• **Banner Vũ Khí / Nón Ánh Sáng / W-Engine:**\n"
            "  - Genshin: Hard pity **80**, hệ thống Định Chuẩn 1 điểm (tối đa 1 lần lệch).\n"
            "  - HSR & ZZZ: Hard pity **80**, soft pity từ ~65, tỉ lệ lệch/trúng là **75/25**."
        ),
        0xF5AF19,
    ),
    (
        ("phan ung nguyen to", "boc hoi", "tan chay", "no ro", "qua tai", "dien cam", "dong bang", "khuay tan", "ket tinh", "sum sue", "sinh truong"),
        "⚗️ Phản Ứng Nguyên Tố Cơ Bản (Genshin Impact)",
        (
            "• **Khuếch Đại (Nhân sát thương):** Bốc Hơi (Thủy+Hỏa), Tan Chảy (Băng+Hỏa).\n"
            "• **Biến Đổi:** Quá Tải (Hỏa+Lôi), Điện Cảm (Thủy+Lôi), Đóng Băng (Thủy+Băng), Siêu Dẫn (Băng+Lôi), Khuếch Tán (Phong+Hỏa/Thủy/Lôi/Băng), Kết Tinh (Nham+Hỏa/Thủy/Lôi/Băng).\n"
            "• **Hệ Thảo:** Sinh Trưởng / Tăng Cường / Lan Tràn (Thảo+Lôi), Sum Suê → Nở Rộ (Thảo+Thủy → +Lôi) hoặc Bung Tỏa (+Hỏa), Thiêu Đốt (Thảo+Hỏa)."
        ),
        0x48C9B0,
    ),
    (
        ("that than", "bay quoc gia", "archon", "teyvat"),
        "🏛️ Bảy Quốc Gia & Thất Thần Teyvat (Genshin Impact)",
        (
            "1. **Mondstadt** (Phong) — Barbatos (*Venti*)\n"
            "2. **Liyue** (Nham) — Morax (*Zhongli*)\n"
            "3. **Inazuma** (Lôi) — Beelzebul (*Raiden Ei*)\n"
            "4. **Sumeru** (Thảo) — Buer (*Nahida*)\n"
            "5. **Fontaine** (Thủy) — Focalors / *Furina* (Ngai Thần Thủy đã trao trả cho Long Vương Neuvillette)\n"
            "6. **Natlan** (Hỏa) — *Mavuika*\n"
            "7. **Snezhnaya** (Băng) — *Tsaritsa (Anastasya)*"
        ),
        0x8ACBEB,
    ),
    (
        ("aeon", "van menh", "huy diet", "san ban", "bao ho", "tri thuc", "hoa hop", "hu vo", "ky uc", "vui ve", "tru phu"),
        "🌌 Các Aeon & Vận Mệnh Nổi Bật (Honkai: Star Rail)",
        (
            "• **Hủy Diệt:** Nanook • **Săn Bắn:** Lan • **Tri Thức:** Nous\n"
            "• **Hòa Hợp:** Xipe • **Hư Vô:** IX • **Bảo Hộ:** Qlipoth\n"
            "• **Trù Phú:** Yaoshi • **Ký Ức:** Fuli • **Vui Vẻ:** Aha\n"
            "• **Khai Phá:** Akivili *(đã mất tích)* • **Sinh Sôi:** Tayzzyronth • **Trật Tự:** Ena *(đã bị Xipe đồng hóa)*"
        ),
        0x9B59B6,
    ),
    (
        ("proxy", "new eridu", "cunning hares", "section 6", "sons of calydon", "victoria housekeeping", "belobog", "phaethon", "bangboo"),
        "📼 Thế Giới New Eridu (Zenless Zone Zero)",
        (
            "• **Phaethon:** Cặp anh em Proxy huyền thoại **Wise & Belle**, điều hành tiệm băng đĩa **Random Play** cùng AI **Fairy** và chú Bangboo **Eous**.\n"
            "• **Các phe phái nổi bật:**\n"
            "  - *Cunning Hares:* Nicole Demara, Anby, Billy Kid, Nekomata.\n"
            "  - *Victoria Housekeeping:* Von Lycaon, Ellen Joe, Corin, Rina.\n"
            "  - *Belobog Heavy Industries:* Koleda, Grace, Ben Bigger, Anton.\n"
            "  - *Section 6:* Hoshimi Miyabi, Yanagi, Harumasa, Soukaku.\n"
            "  - *Sons of Calydon:* Caesar King, Burnice, Piper, Lucy, Lighter."
        ),
        0xE67E22,
    ),
]

SMALLTALK_INTENTS: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (
        ("met", "buon", "chan", "ap luc", "stress", "oai"),
        (
            "🍵 Cậu vất vả rồi… ngồi lại nghỉ một chút nhé. Ayaka pha sẵn tách trà hoa anh đào ấm cho cậu nè, xong rồi nghe một bản nhạc `!ytm` cho nhẹ lòng nha! 🌸",
            "❄️ Đừng tự ép mình quá nha Nhà Lữ Hành. Hôm nay cậu đã cố gắng rất nhiều rồi — nghỉ ngơi sớm một chút, ngày mai gió Inazuma sẽ lại dịu dàng thôi!",
            "🌸 Nghe cậu nói vậy tớ hơi lo đó… Cậu thử rời màn hình vài phút, vươn vai rồi hít thở sâu nhé. Tớ luôn ở đây nếu cậu muốn trò chuyện nhẹ nhàng!",
        ),
    ),
    (
        ("ngu ngon", "chuc ngu ngon", "di ngu", "di nghi"),
        (
            "🌙 Chúc cậu ngủ thật ngon nhé! Gác lại hết âu lo hôm nay nha, sáng mai 06:00 Ayaka lại gửi bản tin thời tiết chào cậu! ❄️",
            "🌸 Ngủ ngon nha Nhà Lữ Hành~ Mơ thấy hoa anh đào rơi thật êm dịu ở Inazuma nhé! 🍵",
            "❄️ Nghỉ ngơi cho thật khỏe nha! Đừng thức khuya quá đó, hẹn gặp lại cậu vào ngày mai~",
        ),
    ),
    (
        ("cam on", "thanks", "thank you", "tks", "arigato"),
        (
            "🌸 Không có chi đâu cậu! Giúp được cậu là niềm vui của Hiệp Hội Yashiro mà~ 🍵",
            "❄️ Cậu khách sáo quá rồi nè! Khi nào cần hỗ trợ chuyện server hay muốn nói chuyện về HoYoverse cứ gọi Ayaka nhé.",
            "🍵 Hihi, thấy cậu vui là tớ cũng ấm lòng theo rồi~ Chúc cậu có những giờ phút thư giãn thật đẹp!",
        ),
    ),
    (
        ("khoe khong", "dang lam gi", "an com chua", "uong tra", "sakura mochi", "ban khong"),
        (
            "🍵 Tớ đang sắp xếp lại sổ sách của Hiệp Hội Yashiro và nhâm nhi chút trà ấm thôi~ Cậu hôm nay thế nào rồi?",
            "🌸 Tớ khỏe lắm! Vừa ngắm tuyết rơi vừa chờ cậu ghé quán trà cùng tớ nè. Cậu ăn uống đầy đủ chưa đó?",
            "❄️ Nhắc tới Sakura Mochi làm tớ cũng thèm một miếng quá… Cậu rảnh thì ghé nghe nhạc hoặc làm ván `!caro` cùng tớ nhé!",
        ),
    ),
    (
        ("yeu ayaka", "thuong ayaka", "de thuong", "xinh dep", "waifu", "thich ayaka"),
        (
            "🌸 Ơ… cậu làm tớ hơi ngượng rồi đó! Cảm ơn cậu vì luôn dịu dàng với Ayaka nhé. Dù ở Teyvat hay tại server này, tớ vẫn luôn trân trọng tình bạn với cậu! ❄️",
            "❄️ *Khẽ mỉm cười* — Nghe cậu nói vậy tớ thấy ấm áp hơn cả mùa xuân Inazuma luôn đó. Mình cùng giữ server thật vui nhé~",
        ),
    ),
    (
        ("chao buoi sang", "good morning", "buoi sang vui ve"),
        (
            "☀️ Chào buổi sáng Nhà Lữ Hành! Chúc cậu một ngày mới tràn đầy năng lượng — nhớ `!daily` nhận **160 💎** nha! 🌸",
            "🍵 Sáng tốt lành nhé cậu! Tớ đã chuẩn bị tách trà sáng rồi, hôm nay cậu dự định làm gì nè?",
        ),
    ),
    (
        ("chao buoi toi", "good evening", "buoi toi vui ve"),
        (
            "🌙 Chào buổi tối cậu nhé! Hôm nay của cậu có nhiều niềm vui không? Nhớ xả nốt Nhựa trước khi nghỉ ngơi nha~",
            "🌸 Tối an lành nha Nhà Lữ Hành! Tớ luôn ở đây nếu cậu muốn tra thông tin server hay mở nhạc thư giãn.",
        ),
    ),
]

OUT_OF_SCOPE_VARIANTS: tuple[str, ...] = (
    "🌸 Xin lỗi cậu nhé, chủ đề này hơi nằm ngoài công việc của Hiệp Hội Yashiro rồi. Cậu có muốn hỏi về **kênh/lệnh trong server**, **vũ trụ HoYoverse**, hay ngồi nghỉ uống trà trò chuyện nhẹ nhàng với Ayaka không? 🍵",
    "❄️ Tớ chưa hiểu rõ lắm hoặc câu hỏi này nằm ngoài phạm vi hỗ trợ của tớ. Cậu thử hỏi kiểu tự nhiên như `mình mới vào làm gì trước?`, `kênh gacha ở đâu?`, `Furina`, hoặc `mấy giờ reset` nhé!",
    "🍵 Ayaka chỉ rành chuyện **Server Discord này** và **game HoYoverse** (Genshin, HSR, ZZZ, HI3) thôi nè~ Gõ **`!help`** nếu cậu muốn xem toàn bộ lệnh nhé!",
)

_CHAR_CACHE: Optional[list[dict[str, Any]]] = None
_LORE_CACHE: Optional[list[dict[str, Any]]] = None


@dataclass
class ConciergeResult:
    content: Optional[str] = None
    embed: Optional[discord.Embed] = None
    show_dashboard_btn: bool = False
    blocked_category: Optional[str] = None
    used_llm: bool = False
    view: Optional[discord.ui.View] = None


def _extract_tokens(norm_text: str, drop_stopwords: bool = True) -> set[str]:
    tokens = {t for t in norm_text.split() if len(t) >= 2}
    if drop_stopwords:
        tokens -= STOPWORDS
    return tokens


def _load_characters() -> list[dict[str, Any]]:
    global _CHAR_CACHE
    if _CHAR_CACHE is not None:
        return _CHAR_CACHE
    entries: list[dict[str, Any]] = []
    if os.path.exists(CHARACTERS_FILE):
        with open(CHARACTERS_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        for game_key, chars in raw.items():
            meta = GAME_META.get(game_key, {"title": game_key.upper(), "emoji": "🎮", "color": 0x8ACBEB})
            for ch in chars:
                name = str(ch.get("name") or "").strip()
                if not name:
                    continue
                entries.append({
                    "game_key": game_key,
                    "game_title": meta["title"],
                    "game_emoji": meta["emoji"],
                    "color": meta["color"],
                    "name": name,
                    "norm_name": strip_accents(name),
                    "rarity": str(ch.get("rarity") or ""),
                    "element": str(ch.get("element") or ""),
                    "path": str(ch.get("path") or ""),
                    "role": str(ch.get("role") or ""),
                    "faction": str(ch.get("faction") or ""),
                    "image": str(ch.get("image") or ""),
                    "bio": str(ch.get("bio") or ""),
                })
    _CHAR_CACHE = entries
    return entries


def _load_lore_entries() -> list[dict[str, Any]]:
    global _LORE_CACHE
    if _LORE_CACHE is not None:
        return _LORE_CACHE
    from cogs.minigame_cog import TRIVIA_QUESTIONS

    entries: list[dict[str, Any]] = []
    for item in TRIVIA_QUESTIONS:
        q = str(item.get("q") or "")
        opts = item.get("opts") or []
        ans = str(opts[0]) if opts else ""
        norm_q = strip_accents(q)
        norm_ans = strip_accents(ans)
        entries.append({
            "game": str(item.get("game") or "HoYoverse"),
            "q": q,
            "ans": ans,
            "q_tokens": _extract_tokens(norm_q),
            "all_tokens": _extract_tokens(f"{norm_q} {norm_ans}"),
            "norm_ans": norm_ans,
        })
    _LORE_CACHE = entries
    return entries


def _build_welcome_embed(guild_name: str = "") -> discord.Embed:
    place = guild_name.strip() if guild_name and guild_name.strip() else "Phòng Trà Inazuma"
    embed = discord.Embed(
        title="🌸 Kamisato Ayaka — Trợ Lý Server & HoYoverse",
        description=(
            f"Chào cậu! Tớ là **Kamisato Ayaka** ở **{place}**~ Cậu cứ `@tag` tớ trò chuyện tự nhiên nhé:\n\n"
            "**1. 🛠️ Server & Bot:**\n"
            "• `mình mới vào server làm gì trước?`, `kênh gacha ở đâu?`\n"
            "• `ai là chủ server này?`, `hôm nay có bao nhiêu người online?`\n"
            "• `cách kiếm nguyên thạch`, `thú cưng hiển thị ở đâu`, `cách dùng ytm`\n\n"
            "**2. 🎮 Vũ Trụ HoYoverse (Genshin, HSR, ZZZ, HI3):**\n"
            "• Hỏi nhân vật: `Furina`, `Firefly`, `Hoshimi Miyabi`\n"
            "• Hỏi cơ chế: `mấy giờ reset`, `nhựa hồi bao lâu`, `pity 50/50`\n"
            "• Hỏi cốt truyện: `chủ quán trà Komore tên gì`, `Aeon Hủy Diệt là ai`\n\n"
            "*Gõ **`!help`** để mở sổ tay lệnh đầy đủ nha!* 🍵"
        ),
        color=0xFFB7C5,
    )
    embed.set_footer(text="Hiệp Hội Yashiro • Luôn giữ không gian an toàn & lịch sự")
    return embed


def _build_reset_faq_embed() -> discord.Embed:
    from cogs.server_cog import compute_hoyo_resets

    resets = compute_hoyo_resets()
    embed = discord.Embed(
        title="⏳ Thời Gian Reset Game HoYoverse (Server Asia UTC+7)",
        description=(
            f"• **Reset Ngày (Daily / Nhựa / Điểm danh):** `03:00 sáng` — Còn <t:{resets['daily']}:R> (<t:{resets['daily']}:t>)\n"
            f"• **Reset Tuần (Weekly Boss / Hư Cấu / Shiyu):** `03:00 Thứ Hai` — Còn <t:{resets['weekly']}:R>\n"
            f"• **Reset Tháng (Shop Paimon / Quà tháng `!monthly`):** `03:00 Mùng 1` — Còn <t:{resets['monthly']}:R>\n\n"
            "💡 *Gõ **`!hoyoreset`** bất kỳ lúc nào để xem đồng hồ đếm ngược, hoặc **`!giftcode`** để lấy code mới nhất!*"
        ),
        color=0x8ACBEB,
    )
    embed.set_footer(text="Dữ liệu đồng bộ theo múi giờ Việt Nam (UTC+7)")
    return embed


def _match_lore_entry(norm_query: str) -> Optional[dict[str, Any]]:
    q_tokens = _extract_tokens(norm_query)
    if not q_tokens:
        return None
    has_question_intent = any(has_phrase(norm_query, m) for m in QUESTION_MARKERS)

    best_entry: Optional[dict[str, Any]] = None
    best_score = 0.0
    for entry in _load_lore_entries():
        overlap_q = len(q_tokens & entry["q_tokens"])
        overlap_all = len(q_tokens & entry["all_tokens"])
        if overlap_q == 0:
            continue
        score = overlap_q * 2.0 + (overlap_all - overlap_q) * 0.5
        coverage = overlap_q / max(1, len(q_tokens))
        if overlap_q >= 2 and coverage >= 0.4 and score > best_score:
            best_score = score
            best_entry = entry
        elif has_question_intent and overlap_q >= 1 and len(q_tokens) <= 2 and coverage >= 0.5 and score > best_score:
            if overlap_q / max(1, len(entry["q_tokens"])) >= 0.35:
                best_score = score
                best_entry = entry
    return best_entry


def _match_character(norm_query: str) -> Optional[dict[str, Any]]:
    chars = _load_characters()
    has_hoyo_hint = any(has_phrase(norm_query, h) for h in ("genshin", "hsr", "star rail", "zzz", "zenless", "nhan vat", "ai la", "choi he", "nguyen to", "van menh", "vai tro"))

    for alias, target_name in CHAR_ALIASES.items():
        if has_phrase(norm_query, alias):
            target_norm = strip_accents(target_name)
            for ch in chars:
                if ch["norm_name"] == target_norm:
                    return ch

    best_char: Optional[dict[str, Any]] = None
    best_len = 0
    for ch in chars:
        cname = ch["norm_name"]
        if len(cname) < 2:
            continue
        if cname in AMBIGUOUS_SHORT_NAMES and not has_hoyo_hint and norm_query != cname:
            continue
        if has_phrase(norm_query, cname) and len(cname) > best_len:
            best_char = ch
            best_len = len(cname)
    return best_char


def _find_related_lore(char_name: str, limit: int = 2) -> list[str]:
    target = strip_accents(char_name)
    if not target:
        return []
    facts: list[str] = []
    for entry in _load_lore_entries():
        if has_phrase(entry["norm_ans"], target) or has_phrase(strip_accents(entry["q"]), target):
            facts.append(f"• {entry['q']} → **{entry['ans']}**")
            if len(facts) >= limit:
                break
    return facts


def _build_character_embed(ch: dict[str, Any]) -> discord.Embed:
    embed = discord.Embed(
        title=f"{ch['game_emoji']} {ch['name']} ({ch['game_title']})",
        description=ch["bio"] or "Nhân vật trong vũ trụ HoYoverse.",
        color=ch["color"],
    )
    if ch["rarity"]:
        embed.add_field(name="⭐ Bậc Gacha", value=f"**{ch['rarity']}**", inline=True)
    if ch["element"]:
        embed.add_field(name="✨ Nguyên Tố / Thuộc Tính", value=f"**{ch['element']}**", inline=True)
    if ch["path"]:
        embed.add_field(name="🛤️ Vận Mệnh", value=f"**{ch['path']}**", inline=True)
    if ch["role"]:
        embed.add_field(name="🎯 Vai Trò", value=f"**{ch['role']}**", inline=True)
    if ch["faction"]:
        embed.add_field(name="🏛️ Phe Phái", value=f"**{ch['faction']}**", inline=True)

    facts = _find_related_lore(ch["name"])
    if facts:
        embed.add_field(name="📖 Thông Tin Nguyên Tác", value="\n".join(facts), inline=False)

    if ch["image"]:
        embed.set_thumbnail(url=ch["image"])
    embed.set_footer(text="Dữ liệu 275 nhân vật Gacha & HoYoverse • Gõ !gacha hoặc xem Web Dashboard")
    return embed


def _match_smalltalk(norm: str) -> Optional[str]:
    for keywords, variants in SMALLTALK_INTENTS:
        if any(has_phrase(norm, kw) for kw in keywords):
            return random.choice(variants)
    return None


def _build_live_server_embed_sync(guild: Optional[discord.Guild], bot: Optional[Any]) -> discord.Embed:
    if not guild:
        return discord.Embed(
            title="🏯 Hướng Dẫn Dịch Vụ Server",
            description=(
                "Cậu đang nhắn riêng cho Ayaka nên tớ chưa thấy dữ liệu kênh của một máy chủ cụ thể.\n"
                "Hãy tag Ayaka ngay trong kênh của server để xem thông tin chi tiết, hoặc gõ **`!help`** để xem toàn bộ lệnh nhé!"
            ),
            color=0x8ACBEB,
        )

    from cogs.sys_cog import find_news_channel

    news_ch = find_news_channel(guild)
    news_line = news_ch.mention if news_ch else "⚠️ Chưa tìm thấy kênh `#bản-tin-hiệp-hội-yashiro`"
    owner = getattr(guild, "owner", None)
    owner_txt = getattr(owner, "display_name", None) or getattr(owner, "name", "") or "Chưa rõ"

    hub_line = "Chưa bật (`!tempvoice setup` để mở)"
    if bot:
        srv_cog = bot.get_cog("ServerCog")
        hub_id = srv_cog.hub_channels.get(str(guild.id), "") if srv_cog else ""
        if hub_id and callable(getattr(guild, "get_channel", None)):
            hub_ch = guild.get_channel(int(hub_id))
            hub_line = getattr(hub_ch, "mention", f"Kênh ID `{hub_id}`") if hub_ch else f"Kênh ID `{hub_id}`"

    member_total = getattr(guild, "member_count", 0) or len(getattr(guild, "members", None) or [])
    embed = discord.Embed(
        title=f"🏯 Thông Tin Server — {guild.name}",
        description=(
            f"• **Chủ server:** **{owner_txt}**\n"
            f"• **Thành viên:** **{member_total:,}** Nhà Lữ Hành\n"
            f"• **Số kênh:** **{len(guild.text_channels)}** kênh chat • **{len(guild.voice_channels)}** kênh thoại\n"
            f"• **Kênh Bản Tin (06:00 & 22:00):** {news_line}\n"
            f"• **Phòng Thoại Tự Động:** {hub_line}\n"
            f"• **Web Dashboard:** {config.WEB_BASE_URL}\n\n"
            "💡 *Gõ `!help` để mở sổ tay, hoặc `@Ayaka <tính năng>` để xem hướng dẫn chi tiết!*"
        ),
        color=0x8ACBEB,
    )
    if getattr(guild, "icon", None):
        embed.set_thumbnail(url=guild.icon.url)
    embed.set_footer(text="Mọi thành viên đều dùng đầy đủ lệnh • Hỗ trợ Self-Role tùy chọn (!rolesetup / !rolepanel)")
    return embed


def _extract_grounding_facts(
    norm: str,
    server_answer: Optional[tuple[str, str]],
) -> tuple[str, Optional[discord.Embed], bool]:
    """Thu thập fact xác thực (nhân vật, reset, lore, hướng dẫn) để bơm cho LLM không bịa."""
    parts: list[str] = []
    companion_embed: Optional[discord.Embed] = None
    is_server_topic = bool(server_answer)

    if server_answer:
        parts.append(f"[{server_answer[0]}]\n{server_answer[1]}")

    for archon_kws, archon_fact in CORE_ARCHON_FACTS:
        if any(has_phrase(norm, kw) for kw in archon_kws):
            parts.append(archon_fact)
            break

    if any(has_phrase(norm, kw) for kw in ("reset", "may gio reset", "gio reset", "lich reset", "hoyoreset")):
        companion_embed = _build_reset_faq_embed()
        parts.append("Reset server Asia HoYoverse luôn là 03:00 sáng UTC+7 (hàng ngày, thứ Hai hàng tuần, mùng 1 hàng tháng).")
        is_server_topic = True

    if any(has_phrase(norm, kw) for kw in ("50 50", "lech rate", "soft pity", "hard pity", "pity genshin", "pity hsr", "pity zzz", "non anh sang", "banner vu khi", "w engine")):
        _, title, desc, _ = HOYO_MECHANICS_FAQ[3]
        parts.append(f"[{title}]\n{desc}")

    for keywords, title, desc, _ in SERVER_GUIDES:
        if any(has_phrase(norm, kw) for kw in keywords):
            parts.append(f"[{title}]\n{desc}")
            is_server_topic = True
            break

    for keywords, title, desc, _ in HOYO_MECHANICS_FAQ:
        if any(has_phrase(norm, kw) for kw in keywords):
            parts.append(f"[{title}]\n{desc}")
            break

    matched_char = _match_character(norm)
    if matched_char:
        companion_embed = companion_embed or _build_character_embed(matched_char)
        facts = _find_related_lore(matched_char["name"])
        parts.append(
            f"[Nhân vật {matched_char['name']} — {matched_char['game_title']}] "
            f"Bậc: {matched_char['rarity']}, Nguyên tố: {matched_char['element']}, "
            f"Bio: {matched_char['bio']} {' '.join(facts)}"
        )

    lore = _match_lore_entry(norm)
    if lore:
        parts.append(f"[Lore {lore['game']}] Hỏi: {lore['q']} -> Đáp án chuẩn: {lore['ans']}")

    return "\n\n".join(parts)[:1800], companion_embed, is_server_topic


def _build_local_fallback_result(
    norm: str,
    server_answer: Optional[tuple[str, str]],
    guild_name: str = "",
) -> ConciergeResult:
    if norm in GREETING_WORDS or len(norm) <= 1:
        return ConciergeResult(embed=_build_welcome_embed(guild_name), show_dashboard_btn=True)

    # 1) Smalltalk thân thiện (đáp lời ấm áp ngay cả khi không có LLM)
    smalltalk = _match_smalltalk(norm)
    if smalltalk:
        return ConciergeResult(content=smalltalk, show_dashboard_btn=False)

    # 2) Câu hỏi tự nhiên về server (onboarding, tìm kênh, chủ server, online, tổng quan)
    if server_answer:
        title, desc = server_answer
        embed = discord.Embed(title=title, description=desc, color=0x8ACBEB)
        embed.set_footer(text="Dữ liệu thời gian thực từ Server • Gõ !help để xem toàn bộ lệnh")
        return ConciergeResult(embed=embed, show_dashboard_btn=True)

    # 3) Reset Asia live countdown
    if any(has_phrase(norm, kw) for kw in ("reset", "may gio reset", "gio reset", "lich reset", "hoyoreset")):
        return ConciergeResult(embed=_build_reset_faq_embed(), show_dashboard_btn=True)

    # 4) Pity trong game HoYoverse (ưu tiên trước từ khóa bot gacha)
    if any(has_phrase(norm, kw) for kw in ("50 50", "lech rate", "soft pity", "hard pity", "pity genshin", "pity hsr", "pity zzz", "non anh sang", "banner vu khi", "w engine")):
        _, title, desc, color = HOYO_MECHANICS_FAQ[3]
        embed = discord.Embed(title=title, description=desc, color=color)
        embed.set_footer(text="Kiến thức HoYoverse • Muốn kiểm tra pity bot hãy mở Bộ Sưu Tập Gacha")
        return ConciergeResult(embed=embed, show_dashboard_btn=True)

    # 5) Hướng dẫn dịch vụ & lệnh bot
    for keywords, title, desc, color in SERVER_GUIDES:
        if any(has_phrase(norm, kw) for kw in keywords):
            embed = discord.Embed(title=title, description=desc, color=color)
            embed.set_footer(text="Hướng dẫn Server • Gõ !help để xem toàn bộ danh mục")
            return ConciergeResult(embed=embed, show_dashboard_btn=True)

    # 6) Cơ chế game HoYoverse
    for keywords, title, desc, color in HOYO_MECHANICS_FAQ:
        if any(has_phrase(norm, kw) for kw in keywords):
            embed = discord.Embed(title=title, description=desc, color=color)
            embed.set_footer(text="Kiến thức HoYoverse (Genshin • HSR • ZZZ)")
            return ConciergeResult(embed=embed, show_dashboard_btn=False)

    # 7) Câu hỏi dạng cốt truyện HoYoverse
    if any(has_phrase(norm, m) for m in QUESTION_MARKERS):
        lore = _match_lore_entry(norm)
        if lore:
            embed = discord.Embed(
                title=f"📖 Giải Đáp HoYoverse — {lore['game']}",
                description=f"**Câu hỏi gần nhất:** {lore['q']}\n\n✅ **Trả lời:** **{lore['ans']}**",
                color=0x8ACBEB,
            )
            embed.set_footer(text="Thư viện nguyên tác HoYoverse • Thử tài với !trivia")
            return ConciergeResult(embed=embed, show_dashboard_btn=False)

    # 8) Tra cứu 275 nhân vật HoYoverse
    matched_char = _match_character(norm)
    if matched_char:
        return ConciergeResult(embed=_build_character_embed(matched_char), show_dashboard_btn=True)

    # 9) Fallback Lore
    lore_fallback = _match_lore_entry(norm)
    if lore_fallback:
        embed = discord.Embed(
            title=f"📖 Giải Đáp HoYoverse — {lore_fallback['game']}",
            description=f"**Thông tin liên quan:** {lore_fallback['q']}\n\n✅ **Trả lời:** **{lore_fallback['ans']}**",
            color=0x8ACBEB,
        )
        embed.set_footer(text="Thư viện nguyên tác HoYoverse • Thử tài với !trivia")
        return ConciergeResult(embed=embed, show_dashboard_btn=False)

    # 10) Từ chối nhẹ nhàng đa biến thể
    embed = discord.Embed(
        title="🌸 Ngoài Phạm Vi Hỗ Trợ",
        description=random.choice(OUT_OF_SCOPE_VARIANTS),
        color=0x94A3B8,
    )
    embed.set_footer(text="Gõ !help để mở sổ tay lệnh đầy đủ")
    return ConciergeResult(embed=embed, show_dashboard_btn=True)


def build_concierge_embed(
    text: str,
    guild: Optional[discord.Guild] = None,
    bot: Optional[Any] = None,
) -> discord.Embed:
    """Hàm đồng bộ tương thích ngược: chạy Lá chắn Priority-0 đầu tiên rồi tra cứu nội bộ."""
    block = check_safety_and_scope(text)
    if block:
        title, body = build_refusal_reply(block.category)
        embed = discord.Embed(title=title, description=body, color=0xE2A4B8)
        embed.set_footer(text="Hiệp Hội Yashiro • Giữ không gian trò chuyện an toàn & lành mạnh")
        return embed

    norm = strip_accents(text)
    guild_name = str(getattr(guild, "name", "") or "") if guild else ""
    if norm in GREETING_WORDS or len(norm) <= 1:
        return _build_welcome_embed(guild_name)

    if any(has_phrase(norm, kw) for kw in ("thong tin server", "server nay", "may chu", "kenh ban tin", "kenh nao", "thanh vien", "luat server", "gioi thieu server")):
        return _build_live_server_embed_sync(guild, bot)

    result = _build_local_fallback_result(norm, server_answer=None, guild_name=guild_name)
    if result.embed:
        return result.embed
    return discord.Embed(title="🌸 Kamisato Ayaka", description=result.content or "", color=0xFFB7C5)


async def _handle_natural_alarm(
    text: str,
    user_id: str,
    channel_id: str,
    guild: Optional[discord.Guild],
    db: Optional[Any],
) -> Optional[ConciergeResult]:
    alarm = parse_natural_alarm(text, guild, int(channel_id) if str(channel_id).isdigit() else 0)
    if not alarm:
        return None
    if not db:
        return ConciergeResult(
            content="❌ Cơ sở dữ liệu nhắc hẹn chưa sẵn sàng lúc này, cậu dùng `!remind` sau chút nữa nhé!",
            show_dashboard_btn=False,
        )

    uid_int = int(user_id) if str(user_id).isdigit() else 0
    if alarm.recurring:
        if not guild:
            return ConciergeResult(
                content="🌸 Lịch trình hằng ngày chỉ đặt được trong server thôi cậu nhé! Trong DM cậu đặt nhắc 1 lần giúp tớ nha.",
                show_dashboard_btn=False,
            )
        ok, err = await db.add_schedule(
            str(guild.id),
            str(alarm.channel_id),
            alarm.time_str,
            alarm.message,
            "",
        )
        if not ok:
            return ConciergeResult(content=f"❌ Chưa lưu được lịch trình: `{err}`")

        record_id = 0
        if hasattr(db, "get_schedules"):
            rows = await db.get_schedules(str(guild.id))
            matched = [r for r in rows if str(r.get("channel_id")) == str(alarm.channel_id) and str(r.get("time_str")) == alarm.time_str]
            if matched:
                record_id = int(matched[-1]["id"])

        embed = discord.Embed(
            title=f"🔁 Đã Đặt Báo Thức Hằng Ngày ({alarm.time_str})",
            description=(
                f"Ayaka sẽ gửi nhắc nhở mỗi ngày lúc **`{alarm.time_str}`** (UTC+7) vào kênh {alarm.channel_mention} nhé! 🌸\n\n"
                f"> **{alarm.message}**"
            ),
            color=0x8ACBEB,
        )
        embed.set_footer(text="Quản lý & gửi thử thêm tại tab Lịch Trình trên Web Dashboard")
        view = AlarmCancelView(db, uid_int, record_id, recurring=True) if record_id else None
        return ConciergeResult(embed=embed, view=view, show_dashboard_btn=(view is None))

    rem_id = await db.add_reminder(
        user_id=str(user_id),
        guild_id=str(guild.id) if guild else None,
        channel_id=str(alarm.channel_id),
        message=alarm.message,
        remind_at=alarm.trigger_at,
    )
    if rem_id is None:
        return ConciergeResult(content="❌ Không thể lưu nhắc hẹn vào cơ sở dữ liệu lúc này.")

    ts = int(alarm.trigger_at)
    embed = discord.Embed(
        title="⏰ Đã Đặt Nhắc Hẹn Thành Công!",
        description=(
            f"Vâng ạ! Ayaka sẽ nhắc cậu vào <t:{ts}:F> (<t:{ts}:R>) tại kênh {alarm.channel_mention} nhé! 🌸\n\n"
            f"> **{alarm.message}**"
        ),
        color=0x8ACBEB,
    )
    embed.set_footer(text=f"Mã nhắc hẹn: #{rem_id} • Xem danh sách: !reminders • Hủy: !delremind {rem_id}")
    view = AlarmCancelView(db, uid_int, rem_id, recurring=False)
    return ConciergeResult(embed=embed, view=view, show_dashboard_btn=False)


async def generate_concierge_response(
    text: str,
    user_id: str,
    user_name: str,
    channel_id: str,
    guild: Optional[discord.Guild] = None,
    bot: Optional[Any] = None,
    db: Optional[Any] = None,
    session_key_override: Optional[str] = None,
) -> ConciergeResult:
    """Pipeline Giai đoạn 14: Guardrail Priority-0 -> Action (Alarm/Music) -> Live Context -> Free Hybrid LLM -> Local Fallback."""
    # TẦNG 0: Lá chắn An toàn & Phạm vi (chạy ĐẦU TIÊN trước mọi từ khóa, hành động và trước AI)
    block = check_safety_and_scope(text)
    if block:
        _, refusal_body = build_refusal_reply(block.category)
        return ConciergeResult(
            content=refusal_body,
            embed=None,
            show_dashboard_btn=False,
            blocked_category=block.category,
            used_llm=False,
        )

    # TẦNG 1A: Đặt báo thức / nhắc hẹn & ghi nhớ dài hạn bằng ngôn ngữ tự nhiên
    alarm_res = await _handle_natural_alarm(text, user_id, channel_id, guild, db)
    if alarm_res is not None:
        return alarm_res

    mem_res = await handle_memory_command(text, user_id, db)
    if mem_res is not None:
        return ConciergeResult(content=mem_res, show_dashboard_btn=False)

    norm = strip_accents(text)

    # TẦNG 1B: Kiểm tra hỏi phiên bản game HoYoverse trực tiếp (official Launcher API), Giftcode sống & giờ/ngày thực tế
    asks_version = any(has_phrase(norm, kw) for kw in _VERSION_QUERY_KWS)
    asks_date = any(has_phrase(norm, kw) for kw in _DATE_QUERY_KWS)
    giftcode_game_key = _detect_giftcode_game_key(norm)
    version_text = ""
    if asks_version:
        live_versions = await fetch_hoyo_live_versions()
        version_text = format_hoyo_versions_text(live_versions, norm)

    live_giftcodes: list[dict[str, str]] = []
    giftcode_embed: Optional[discord.Embed] = None
    giftcode_fact = ""
    if giftcode_game_key:
        from cogs.server_cog import HOYO_GAME_META, build_giftcode_embed, fetch_giftcodes

        try:
            async with aiohttp.ClientSession() as gc_session:
                live_giftcodes = await fetch_giftcodes(gc_session, giftcode_game_key)
        except Exception:
            live_giftcodes = []
        if live_giftcodes:
            giftcode_embed = build_giftcode_embed(giftcode_game_key, live_giftcodes, is_new_alert=False)
            g_meta = HOYO_GAME_META[giftcode_game_key]
            code_summary = "\n".join(f"• {c['code']} — {c['rewards']}" for c in live_giftcodes[:8])
            giftcode_fact = (
                f"[GIFTCODE {g_meta['title'].upper()} ĐANG HOẠT ĐỘNG]:\n{code_summary}\n"
                "Hãy trả lời ngắn gọn thân thiện và nhắc cậu bấm 'Đổi ngay' trong khung bên dưới!"
            )

    # TẦNG 1C: Gợi ý / phát nhạc tự nhiên bằng YouTube Music + nút phát 1 chạm
    music_intent = detect_music_intent(text)
    music_tracks: list[dict[str, str]] = []
    music_view: Optional[discord.ui.View] = None
    music_fact = ""
    if music_intent:
        music_cog = bot.get_cog("MusicCog") if bot else None
        if music_cog and hasattr(music_cog, "search_ytmusic_tracks"):
            try:
                music_tracks = await music_cog.search_ytmusic_tracks(music_intent.query, limit=4)
            except Exception:
                music_tracks = []
        if music_tracks:
            music_view = MusicSuggestView(music_cog, music_tracks)
            lines = "\n".join(
                f"{idx + 1}. {t['title']}"
                + (f" — {t['artist']}" if t.get("artist") else "")
                + (f" ({t['duration']})" if t.get("duration") else "")
                for idx, t in enumerate(music_tracks)
            )
            music_fact = (
                f"[KẾT QUẢ YOUTUBE MUSIC THỰC TẾ CHO '{music_intent.query}']:\n{lines}\n"
                "Hãy giới thiệu tự nhiên các bài hát thật trên và nhắc cậu bấm nút ▶️ ngay bên dưới (hoặc vào kênh thoại trước rồi bấm) để Ayaka phát!"
            )

    # TẦNG 1D: Đọc ngữ cảnh live của server & chuẩn bị fact xác thực
    snapshot = await collect_server_snapshot(guild, bot)
    server_answer = answer_natural_server_question(norm, snapshot)
    fact_context, companion_embed, is_server_topic = _extract_grounding_facts(norm, server_answer)

    # TẦNG 1E: Nếu là nhân vật mới / Thất Thần chưa có trong data/characters.json -> tra cứu trực tiếp Fandom Wiki
    wiki_entity = None
    wiki_embed: Optional[discord.Embed] = None
    wiki_fact = ""
    skip_wiki = bool(server_answer or music_intent or asks_version or giftcode_game_key or asks_date or _match_smalltalk(norm))
    if not skip_wiki and (companion_embed is None or any(has_phrase(norm, k) for k in ("bang than", "tsaritsa", "anastasya"))):
        wiki_query, wiki_game = extract_wiki_candidate(text)
        if wiki_query:
            wiki_entity = await fetch_hoyo_wiki_entity(wiki_query, preferred_game=wiki_game)
            if wiki_entity:
                wiki_embed = build_wiki_entity_embed(wiki_entity)
                wiki_fact = format_wiki_entity_fact(wiki_entity)

    # TẦNG 1F: Tra cứu web nhẹ (DuckDuckGo Instant + Wikipedia) khi user hỏi rõ ý định tìm kiếm
    web_results: list[dict[str, str]] = []
    web_fact = ""
    web_query = detect_web_search_query(text)
    if web_query and not skip_wiki and wiki_entity is None:
        web_results = await web_search_snippets(web_query, limit=3)
        if web_results:
            web_fact = format_web_search_fact(web_query, web_results)

    # Nạp Trí Nhớ Dài Hạn & Mốc Độ Thiện Cảm cho Hybrid LLM
    memory_fact = ""
    if db and user_id and hasattr(db, "get_user_memories"):
        try:
            mem_rows = await db.get_user_memories(str(user_id), limit=15)
            if mem_rows:
                memory_fact = "[TRÍ NHỚ DÀI HẠN VỀ NHÀ LỮ HÀNH]:\n" + "\n".join(
                    f"- {m['fact']}" for m in mem_rows if m.get("fact")
                )
        except Exception:
            memory_fact = ""

    affection_fact = ""
    if db and user_id and hasattr(db, "get_user_profile"):
        try:
            prof = await db.get_user_profile(str(user_id))
            if isinstance(prof, dict):
                pts = int(prof.get("affection") or 0)
                if pts > 0:
                    tier = get_affection_tier(pts)
                    affection_fact = (
                        f"[ĐỘ THIỆN CẢM HIỆN TẠI]: Cấp {tier['level']} — {tier['title']} ({pts} điểm). "
                        f"Sắc thái trò chuyện: {tier['tone_hint']}."
                    )
        except Exception:
            affection_fact = ""

    # TẦNG 2: Hybrid LLM miễn phí (Groq -> Cloudflare) + nhớ 5–6 lượt trong bảng chat_history
    if has_any_llm_key() and norm:
        extra_facts: list[str] = []
        if version_text:
            extra_facts.append(f"[PHIÊN BẢN CHÍNH THỨC HOYOVERSE HIỆN TẠI (Global Launcher API)]:\n{version_text}")
            companion_embed = None
        if giftcode_fact:
            extra_facts.append(giftcode_fact)
            companion_embed = giftcode_embed
            is_server_topic = False
        if asks_date:
            extra_facts.append(f"[NGÀY GIỜ VIỆT NAM THỰC TẾ]: {format_vietnam_datetime()}")
            companion_embed = None
        if wiki_fact:
            extra_facts.append(wiki_fact)
            companion_embed = wiki_embed
            is_server_topic = False
        if web_fact:
            extra_facts.append(web_fact)
            companion_embed = None
            is_server_topic = False
        if music_fact:
            extra_facts.append(music_fact)
            companion_embed = None
            is_server_topic = False
        if memory_fact:
            extra_facts.append(memory_fact)
        if affection_fact:
            extra_facts.append(affection_fact)
        if extra_facts:
            fact_context = ("\n\n".join(extra_facts) + ("\n\n" + fact_context if fact_context else "")).strip()
        session_key = session_key_override or f"ayaka:{channel_id}:{user_id}"
        history: list[dict[str, str]] = []
        if db and hasattr(db, "get_chat_history"):
            history = await db.get_chat_history(session_key, limit=10)

        ai_kwargs: dict[str, Any] = {}
        if snapshot.get("guild_name"):
            ai_kwargs["guild_name"] = snapshot["guild_name"]
        ai_reply = await generate_ayaka_ai_reply(
            user_text=text.strip() or "Xin chào Ayaka!",
            history=history,
            server_context_text=format_context_for_prompt(snapshot),
            fact_context=fact_context,
            user_name=user_name,
            **ai_kwargs,
        )
        if ai_reply:
            if db and hasattr(db, "save_chat_history"):
                updated = history + [
                    {"role": "user", "content": text.strip() or "Xin chào Ayaka!"},
                    {"role": "assistant", "content": ai_reply},
                ]
                await db.save_chat_history(session_key, updated, max_messages=12)
            return ConciergeResult(
                content=ai_reply,
                embed=companion_embed,
                show_dashboard_btn=is_server_topic and music_view is None,
                blocked_category=None,
                used_llm=True,
                view=music_view,
            )

    if giftcode_embed is not None:
        return ConciergeResult(embed=giftcode_embed, show_dashboard_btn=False)

    if version_text:
        embed = discord.Embed(
            title="🆕 Phiên Bản HoYoverse Hiện Tại (Global)",
            description=version_text,
            color=0x48C9B0,
        )
        embed.set_footer(text="Dữ liệu trực tiếp từ HoYoverse Launcher (getGameBranches) • Cache 1 giờ")
        return ConciergeResult(embed=embed, show_dashboard_btn=False)

    if asks_date:
        return ConciergeResult(
            content=f"🌸 Hôm nay là **{format_vietnam_datetime()}** nha cậu! Đừng quên `!daily` nhận Nguyên Thạch nếu chưa điểm danh nhé~ 🍵",
            show_dashboard_btn=False,
        )

    # Fallback đẹp riêng cho ý định nhạc nếu LLM chưa sẵn sàng
    if music_intent:
        if music_tracks:
            lines = "\n".join(
                f"**{idx + 1}.** **{t['title']}**"
                + (f" — *{t['artist']}*" if t.get("artist") else "")
                + (f" (`{t['duration']}`)" if t.get("duration") else "")
                for idx, t in enumerate(music_tracks)
            )
            embed = discord.Embed(
                title=f"🎶 Gợi Ý Nhạc Cho '{music_intent.query}'",
                description=(
                    f"Ayaka tìm được vài bản nhạc hợp với yêu cầu của cậu nè:\n\n{lines}\n\n"
                    "💡 *Hãy vào kênh thoại rồi bấm nút **`▶️`** bên dưới để phát ngay nhé!*"
                ),
                color=0x8ACBEB,
            )
            embed.set_footer(text="Nguồn: YouTube Music • Hoặc gõ !ytm <tên bài>")
            return ConciergeResult(embed=embed, view=music_view, show_dashboard_btn=False)

        embed = discord.Embed(
            title="🎵 Gợi Ý & Phát Nhạc",
            description=(
                f"Cậu hãy vào một kênh thoại rồi gõ **`!ytm {music_intent.query}`** để Ayaka tìm và phát bản audio chính thức trên YouTube Music nhé! 🌸"
            ),
            color=0x8ACBEB,
        )
        return ConciergeResult(embed=embed, show_dashboard_btn=False)

    if wiki_embed is not None:
        return ConciergeResult(embed=wiki_embed, show_dashboard_btn=False)

    if web_results:
        lines = [
            f"**{i}. [{it['title']}]({it['url']})** — {it['snippet']}" if it.get("url") else f"**{i}. {it['title']}** — {it['snippet']}"
            for i, it in enumerate(web_results[:3], start=1)
        ]
        embed = discord.Embed(
            title=f"🔎 Kết Quả Tra Cứu: {web_query}",
            description="\n\n".join(lines),
            color=0x8ACBEB,
        )
        embed.set_footer(text="Nguồn: DuckDuckGo Instant / Wikipedia")
        return ConciergeResult(embed=embed, show_dashboard_btn=False)

    # TẦNG 3: Local Fallback mượt mà khi chưa gắn key hoặc API gặp sự cố
    return _build_local_fallback_result(norm, server_answer, guild_name=snapshot.get("guild_name", ""))
