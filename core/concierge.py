"""Trợ lý thông minh không cần API AI: hỗ trợ dịch vụ Server & tra cứu HoYoverse."""

import json
import os
import re
import unicodedata
from typing import Any, Optional

import discord

from core import config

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
    "bang than": "Tsaritsa",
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

STOPWORDS = {
    "la", "ai", "gi", "nao", "o", "dau", "cua", "cho", "minh", "to", "tui", "ban", "cau",
    "hoi", "ve", "co", "duoc", "khong", "nhu", "the", "sao", "thi", "va", "voi", "hay",
    "nhe", "nha", "a", "ayaka", "kamisato", "bot", "em", "anh", "chi", "nhung", "cac",
    "mot", "hai", "trong", "ngoai", "tren", "duoi", "khi", "luc", "bao", "nhieu", "may",
    "ten", "game", "trong", "nay", "kia", "do", "bi", "mat", "lam", "cach", "dung", "lenh",
    "muon", "biet", "xem", "thu", "tim", "giup", "toi", "voi", "tai", "sao", "vi",
}

QUESTION_MARKERS = ("ai", "la gi", "ten gi", "o dau", "bao nhieu", "nhu the nao", "nao", "khi nao", "may gio", "tai sao")

# Các từ tiếng Việt trùng tên ngắn tiếng Anh (vd: "ben" = "bên") cần ngữ cảnh rõ hơn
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
        ("pet", "thu cung", "dong hanh", "taroumaru", "pom pom", "bangboo eous", "tien linh", "shop", "cua hang", "mua", "buy", "bag", "tui do", "equip", "trang bi", "buff", "bua ho menh", "co 4 la", "nen the", "rank", "cap do", "exp", "bang xep hang", "leaderboard"),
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
        ("gacha", "quay", "roll", "cau nguyen", "bo suu tap", "kho nhan vat"),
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
        ("nhac", "music", "play", "ytm", "ytmusic", "youtube music", "lyrics", "loi bai hat", "tempvoice", "phong thoai", "voice", "kenh thoai", "vname", "vlimit", "vlock", "vunlock"),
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
        ("give", "tang", "chuyen tien", "gui nguyen thach"),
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
            "7. **Snezhnaya** (Băng) — *Tsaritsa*"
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

_CHAR_CACHE: Optional[list[dict[str, Any]]] = None
_LORE_CACHE: Optional[list[dict[str, Any]]] = None


def strip_accents(text: str) -> str:
    """Chuẩn hóa chuỗi tiếng Việt: bỏ dấu, chuyển đ->d, chữ thường, gọn khoảng trắng."""
    if not text:
        return ""
    text = text.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", text)
    plain = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    plain = plain.lower()
    plain = re.sub(r"[^\w\s]", " ", plain)
    return re.sub(r"\s+", " ", plain).strip()


def _extract_tokens(norm_text: str, drop_stopwords: bool = True) -> set[str]:
    tokens = {t for t in norm_text.split() if len(t) >= 2}
    if drop_stopwords:
        tokens -= STOPWORDS
    return tokens


def _has_phrase(haystack: str, phrase: str) -> bool:
    return bool(re.search(rf"(?<![\w]){re.escape(phrase)}(?![\w])", haystack))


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


def _build_welcome_embed() -> discord.Embed:
    embed = discord.Embed(
        title="🌸 Kamisato Ayaka — Trợ Lý Server & HoYoverse",
        description=(
            "Xin chào Nhà Lữ Hành! Cậu có thể **`@tag` Ayaka** để hỏi trực tiếp 2 nhóm nội dung (không tốn API, phản hồi tức thì):\n\n"
            "**1. 🛠️ Hướng Dẫn & Dịch Vụ Server:**\n"
            "• `@Ayaka thông tin server` — Xem trạng thái server, kênh bản tin & voice hub\n"
            "• `@Ayaka cách kiếm nguyên thạch` / `thú cưng hiển thị ở đâu`\n"
            "• `@Ayaka cách dùng ytm` / `lịch trình 22h` / `gacha`\n\n"
            "**2. 🎮 Kiến Thức HoYoverse (Genshin, HSR, ZZZ, HI3):**\n"
            "• Hỏi nhân vật: `@Ayaka Furina`, `@Ayaka Firefly`, `@Ayaka Hoshimi Miyabi`\n"
            "• Hỏi cơ chế: `@Ayaka mấy giờ reset`, `@Ayaka nhựa hồi bao lâu`, `@Ayaka pity 50/50`\n"
            "• Hỏi cốt truyện: `@Ayaka chủ quán trà Komore tên gì`, `@Ayaka Aeon Hủy Diệt là ai`\n\n"
            "*Với các câu hỏi ngoài phạm vi Server & HoYoverse, tớ xin phép từ chối nhé! Gõ **`!help`** để mở sổ tay đầy đủ.* 🍵"
        ),
        color=0xFFB7C5,
    )
    embed.set_footer(text="Hiệp Hội Yashiro • Trợ lý nội bộ siêu tốc")
    return embed


def _build_live_server_embed(guild: Optional[discord.Guild], bot: Optional[Any]) -> discord.Embed:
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

    hub_line = "Chưa bật (`!tempvoice setup` để mở)"
    if bot:
        srv_cog = bot.get_cog("ServerCog")
        hub_id = srv_cog.hub_channels.get(str(guild.id), "") if srv_cog else ""
        if hub_id:
            hub_ch = guild.get_channel(int(hub_id))
            hub_line = hub_ch.mention if hub_ch else f"Kênh ID `{hub_id}`"

    member_total = guild.member_count or len(guild.members)
    embed = discord.Embed(
        title=f"🏯 Thông Tin Server — {guild.name}",
        description=(
            f"• **Thành viên:** **{member_total:,}** Nhà Lữ Hành\n"
            f"• **Số kênh:** **{len(guild.text_channels)}** kênh chat • **{len(guild.voice_channels)}** kênh thoại\n"
            f"• **Kênh Bản Tin (06:00 & 22:00):** {news_line}\n"
            f"• **Phòng Thoại Tự Động:** {hub_line}\n"
            f"• **Web Dashboard:** {config.WEB_BASE_URL}\n\n"
            "💡 *Gõ `!help` để mở sổ tay, hoặc `@Ayaka <tính năng>` để xem hướng dẫn chi tiết!*"
        ),
        color=0x8ACBEB,
    )
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.set_footer(text="Server không chia Role — mọi thành viên đều dùng tự do các tính năng giải trí!")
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
    has_question_intent = any(_has_phrase(norm_query, m) for m in QUESTION_MARKERS)

    best_entry: Optional[dict[str, Any]] = None
    best_score = 0.0
    for entry in _load_lore_entries():
        overlap_q = len(q_tokens & entry["q_tokens"])
        overlap_all = len(q_tokens & entry["all_tokens"])
        if overlap_q == 0:
            continue
        score = overlap_q * 2.0 + (overlap_all - overlap_q) * 0.5
        coverage = overlap_q / max(1, len(q_tokens))
        min_hits = 2 if not has_question_intent else 2
        if overlap_q >= min_hits and coverage >= 0.4 and score > best_score:
            best_score = score
            best_entry = entry
        elif has_question_intent and overlap_q >= 1 and len(q_tokens) <= 2 and coverage >= 0.5 and score > best_score:
            # Cho phép câu rất ngắn dạng "Aeon Hủy Diệt" khớp chính xác
            if overlap_q / max(1, len(entry["q_tokens"])) >= 0.35:
                best_score = score
                best_entry = entry
    return best_entry


def _match_character(norm_query: str) -> Optional[dict[str, Any]]:
    chars = _load_characters()
    has_hoyo_hint = any(_has_phrase(norm_query, h) for h in ("genshin", "hsr", "star rail", "zzz", "zenless", "nhan vat", "ai la", "choi he", "nguyen to", "van menh", "vai tro"))

    # 1) Kiểm tra alias phổ biến trước
    for alias, target_name in CHAR_ALIASES.items():
        if _has_phrase(norm_query, alias):
            target_norm = strip_accents(target_name)
            for ch in chars:
                if ch["norm_name"] == target_norm:
                    return ch

    # 2) Khớp trực tiếp tên nhân vật trong data/characters.json (ưu tiên tên dài nhất trước)
    best_char: Optional[dict[str, Any]] = None
    best_len = 0
    for ch in chars:
        cname = ch["norm_name"]
        if len(cname) < 2:
            continue
        if cname in AMBIGUOUS_SHORT_NAMES and not has_hoyo_hint and norm_query != cname:
            continue
        if _has_phrase(norm_query, cname) and len(cname) > best_len:
            best_char = ch
            best_len = len(cname)
    return best_char


def _find_related_lore(char_name: str, limit: int = 2) -> list[str]:
    target = strip_accents(char_name)
    if not target:
        return []
    facts: list[str] = []
    for entry in _load_lore_entries():
        if _has_phrase(entry["norm_ans"], target) or _has_phrase(strip_accents(entry["q"]), target):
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


def _build_out_of_scope_embed() -> discord.Embed:
    embed = discord.Embed(
        title="❄️ Câu Hỏi Ngoài Phạm Vi Hỗ Trợ",
        description=(
            "Xin lỗi Nhà Lữ Hành nhé, Ayaka hiện **không sử dụng AI chat tự do** nên chỉ trả lời các nội dung:\n"
            "• 🛠️ **Tính năng & Hướng dẫn Server** (`!play`, `!ytm`, `!gacha`, `!shop`, `!poll`, `!remind`, thông tin kênh/bản tin...)\n"
            "• 🎮 **Kiến thức game HoYoverse** (nhân vật, cốt truyện, cơ chế Nhựa/Pity/Reset của Genshin Impact, HSR, ZZZ, HI3)\n\n"
            "Ví dụ cậu có thể hỏi: `@Ayaka thông tin server`, `@Ayaka thú cưng ở đâu`, `@Ayaka Raiden Shogun`, `@Ayaka mấy giờ reset`."
        ),
        color=0x94A3B8,
    )
    embed.set_footer(text="Gõ !help để mở sổ tay lệnh đầy đủ")
    return embed


def build_concierge_embed(
    text: str,
    guild: Optional[discord.Guild] = None,
    bot: Optional[Any] = None,
) -> discord.Embed:
    """Phân giải câu hỏi khi @tag Ayaka: ưu tiên Server/Bot & HoYoverse, từ chối ngoài phạm vi."""
    norm = strip_accents(text)

    if norm in GREETING_WORDS or len(norm) <= 1:
        return _build_welcome_embed()

    # 1) Thông tin Server trực tiếp
    if any(_has_phrase(norm, kw) for kw in ("thong tin server", "server nay", "may chu", "kenh ban tin", "kenh nao", "thanh vien", "luat server", "gioi thieu server")):
        return _build_live_server_embed(guild, bot)

    # 2) Hỏi giờ reset (ưu tiên trước để đính kèm đếm ngược trực tiếp)
    if any(_has_phrase(norm, kw) for kw in ("reset", "may gio reset", "gio reset", "lich reset", "hoyoreset")):
        return _build_reset_faq_embed()

    # 3) Hỏi về Pity trong game HoYoverse vs Gacha bot
    if any(_has_phrase(norm, kw) for kw in ("50 50", "lech rate", "soft pity", "hard pity", "pity genshin", "pity hsr", "pity zzz", "non anh sang", "banner vu khi", "w engine")):
        _, title, desc, color = HOYO_MECHANICS_FAQ[3]
        embed = discord.Embed(title=title, description=desc, color=color)
        embed.set_footer(text="Kiến thức HoYoverse • Muốn kiểm tra pity bot hãy mở Bộ Sưu Tập Gacha")
        return embed

    # 4) Hướng dẫn dịch vụ & lệnh Bot trên Server
    for keywords, title, desc, color in SERVER_GUIDES:
        if any(_has_phrase(norm, kw) for kw in keywords):
            embed = discord.Embed(title=title, description=desc, color=color)
            embed.set_footer(text="Hướng dẫn Server • Gõ !help để xem toàn bộ danh mục")
            return embed

    # 5) Cơ chế game HoYoverse
    for keywords, title, desc, color in HOYO_MECHANICS_FAQ:
        if any(_has_phrase(norm, kw) for kw in keywords):
            embed = discord.Embed(title=title, description=desc, color=color)
            embed.set_footer(text="Kiến thức HoYoverse (Genshin • HSR • ZZZ)")
            return embed

    # 6) Nếu câu mang dạng hỏi cốt truyện / trivia HoYoverse thì ưu tiên tra bộ Lore trước
    is_question = any(_has_phrase(norm, m) for m in QUESTION_MARKERS)
    if is_question:
        lore = _match_lore_entry(norm)
        if lore:
            embed = discord.Embed(
                title=f"📖 Giải Đáp HoYoverse — {lore['game']}",
                description=f"**Câu hỏi gần nhất:** {lore['q']}\n\n✅ **Trả lời:** **{lore['ans']}**",
                color=0x8ACBEB,
            )
            embed.set_footer(text="Thư viện nguyên tác HoYoverse • Thử tài với !trivia")
            return embed

    # 7) Tra cứu 275 nhân vật HoYoverse
    matched_char = _match_character(norm)
    if matched_char:
        return _build_character_embed(matched_char)

    # 8) Fallback Lore nếu không khớp tên nhân vật trực tiếp
    lore_fallback = _match_lore_entry(norm)
    if lore_fallback:
        embed = discord.Embed(
            title=f"📖 Giải Đáp HoYoverse — {lore_fallback['game']}",
            description=f"**Thông tin liên quan:** {lore_fallback['q']}\n\n✅ **Trả lời:** **{lore_fallback['ans']}**",
            color=0x8ACBEB,
        )
        embed.set_footer(text="Thư viện nguyên tác HoYoverse • Thử tài với !trivia")
        return embed

    # 9) Ngoài phạm vi Server & HoYoverse -> từ chối lịch sự
    return _build_out_of_scope_embed()
