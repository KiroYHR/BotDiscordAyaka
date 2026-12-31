"""Danh mục dùng chung cho Cửa hàng, Theme thẻ !rank, Thú cưng, Buff, Quà Thiện Cảm, Thành Tựu Level và Theme Web."""

from typing import Any, NotRequired, Optional, TypedDict

MAX_LEVEL = 10
TITLE_CHANGE_PRICE = 1600


RGBColor = tuple[int, int, int]
RGBAColor = tuple[int, int, int, int]


class RankTheme(TypedDict):
    id: str
    name: str
    price: int
    desc: str
    header_label: str
    stops: list[tuple[float, RGBColor]]
    ring_colors: tuple[RGBAColor, RGBAColor]
    glow_rgba: RGBAColor
    accent_rgba: RGBAColor
    bar_rgba: RGBAColor
    badge_bg_rgba: RGBAColor
    badge_outline_rgba: RGBAColor
    particle_color: RGBColor
    preview_gradient: str


class ShopPet(TypedDict):
    id: str
    name: str
    price: int
    icon: str
    daily_bonus: int
    trivia_bonus: int
    desc: str
    badge_color: RGBColor


class ShopBuff(TypedDict):
    id: str
    name: str
    price: int
    icon: str
    desc: str


class ShopCatalogItem(TypedDict):
    id: str
    type: str
    name: str
    price: int
    desc: str
    icon: str
    daily_bonus: NotRequired[int]
    trivia_bonus: NotRequired[int]
    badge_color: NotRequired[RGBColor]


class WebCharacterTheme(TypedDict):
    id: str
    name: str
    title: str
    primary: str
    secondary: str
    accent_text: str
    bg_light: str


class AyakaGift(TypedDict):
    id: str
    name: str
    icon: str
    price: int
    affection: int
    desc: str


RANK_THEMES: dict[str, RankTheme] = {
    "ayaka": {
        "id": "ayaka",
        "name": "Đêm Tuyết Inazuma",
        "price": 0,
        "desc": "Chủ đề mặc định của Kamisato Ayaka với sắc xanh đêm thanh tao và hoa tuyết rơi.",
        "header_label": "H Ồ   S Ơ   R È N   L U Y Ệ N",
        "stops": [(0.0, (18, 22, 58)), (0.55, (52, 60, 128)), (1.0, (140, 196, 232))],
        "ring_colors": ((255, 182, 213, 255), (140, 210, 255, 255)),
        "glow_rgba": (140, 205, 255, 140),
        "accent_rgba": (170, 220, 255, 255),
        "bar_rgba": (138, 203, 235, 255),
        "badge_bg_rgba": (45, 55, 130, 240),
        "badge_outline_rgba": (255, 182, 213, 220),
        "particle_color": (255, 255, 255),
        "preview_gradient": "linear-gradient(135deg, #12163a, #343c80, #8cc4e8)",
    },
    "sakura": {
        "id": "sakura",
        "name": "Anh Đào Đền Narukami",
        "price": 400,
        "desc": "Sắc hồng hoa anh đào dịu dàng dưới ánh trăng Narukami của Yae Miko.",
        "header_label": "Đ Ề N   T H Ầ N   N A R U K A M I",
        "stops": [(0.0, (54, 18, 52)), (0.55, (142, 56, 110)), (1.0, (255, 183, 197))],
        "ring_colors": ((255, 222, 235, 255), (255, 125, 175, 255)),
        "glow_rgba": (255, 150, 190, 150),
        "accent_rgba": (255, 205, 225, 255),
        "bar_rgba": (255, 155, 192, 255),
        "badge_bg_rgba": (96, 28, 72, 240),
        "badge_outline_rgba": (255, 205, 225, 230),
        "particle_color": (255, 205, 225),
        "preview_gradient": "linear-gradient(135deg, #361234, #8e386e, #ffb7c5)",
    },
    "liyue": {
        "id": "liyue",
        "name": "Hải Đăng Tiết Liyue",
        "price": 500,
        "desc": "Ánh vàng rực rỡ của hàng ngàn chiếc đèn Tiêu thắp sáng bến cảng Liyue.",
        "header_label": "K H Ế   Ư Ớ C   Đ Á   N H A M",
        "stops": [(0.0, (48, 22, 14)), (0.55, (140, 78, 24)), (1.0, (242, 198, 102))],
        "ring_colors": ((255, 232, 155, 255), (235, 150, 45, 255)),
        "glow_rgba": (255, 200, 95, 145),
        "accent_rgba": (255, 225, 140, 255),
        "bar_rgba": (245, 188, 75, 255),
        "badge_bg_rgba": (88, 44, 16, 240),
        "badge_outline_rgba": (255, 220, 125, 230),
        "particle_color": (255, 230, 150),
        "preview_gradient": "linear-gradient(135deg, #30160e, #8c4e18, #f2c666)",
    },
    "fontaine": {
        "id": "fontaine",
        "name": "Thủy Tinh Fontaine",
        "price": 500,
        "desc": "Sắc xanh ngọc bích lấp lánh dưới đại dương công lý Fontaine.",
        "header_label": "Đ Ạ I   D Ư Ơ N G   F O N T A I N E",
        "stops": [(0.0, (10, 34, 68)), (0.55, (28, 96, 158)), (1.0, (112, 225, 245))],
        "ring_colors": ((170, 245, 255, 255), (65, 165, 245, 255)),
        "glow_rgba": (105, 225, 255, 150),
        "accent_rgba": (165, 242, 255, 255),
        "bar_rgba": (85, 215, 245, 255),
        "badge_bg_rgba": (16, 62, 108, 240),
        "badge_outline_rgba": (150, 240, 255, 230),
        "particle_color": (190, 245, 255),
        "preview_gradient": "linear-gradient(135deg, #0a2244, #1c609e, #70e1f5)",
    },
    "astral": {
        "id": "astral",
        "name": "Đoàn Tàu Astral HSR",
        "price": 650,
        "desc": "Bầu trời ngân hà tím thẫm cùng ánh sao vàng trên chuyến tàu Khai Phá.",
        "header_label": "Đ Ộ I   K H A I   P H Á   V Ũ   T R Ụ",
        "stops": [(0.0, (20, 16, 52)), (0.55, (76, 52, 146)), (1.0, (206, 168, 255))],
        "ring_colors": ((255, 224, 130, 255), (156, 120, 255, 255)),
        "glow_rgba": (180, 135, 255, 150),
        "accent_rgba": (245, 215, 135, 255),
        "bar_rgba": (186, 145, 255, 255),
        "badge_bg_rgba": (54, 34, 104, 240),
        "badge_outline_rgba": (255, 215, 130, 230),
        "particle_color": (255, 236, 175),
        "preview_gradient": "linear-gradient(135deg, #141034, #4c3492, #cea8ff)",
    },
    "new_eridu": {
        "id": "new_eridu",
        "name": "New Eridu Neon ZZZ",
        "price": 650,
        "desc": "Phong cách đường phố neon cam-lục của Proxy huyền thoại Phaethon.",
        "header_label": "H Ồ   S Ơ   P R O X Y   N E W   E R I D U",
        "stops": [(0.0, (18, 22, 28)), (0.55, (48, 56, 70)), (1.0, (255, 140, 56))],
        "ring_colors": ((255, 175, 70, 255), (170, 245, 70, 255)),
        "glow_rgba": (255, 148, 60, 145),
        "accent_rgba": (205, 250, 105, 255),
        "bar_rgba": (255, 148, 56, 255),
        "badge_bg_rgba": (34, 40, 52, 245),
        "badge_outline_rgba": (255, 165, 65, 230),
        "particle_color": (255, 195, 110),
        "preview_gradient": "linear-gradient(135deg, #12161c, #303846, #ff8c38)",
    },
}

SHOP_PETS: dict[str, ShopPet] = {
    "pet_taroumaru": {
        "id": "pet_taroumaru",
        "name": "Taroumaru",
        "price": 600,
        "icon": "🐕",
        "daily_bonus": 20,
        "trivia_bonus": 0,
        "desc": "Chú chó quản lý Phòng Trà Komore. Hiển thị trên thẻ !rank & cộng +20 💎 mỗi lần !daily.",
        "badge_color": (245, 194, 92),
    },
    "pet_pompom": {
        "id": "pet_pompom",
        "name": "Pom-Pom",
        "price": 800,
        "icon": "🐰",
        "daily_bonus": 30,
        "trivia_bonus": 10,
        "desc": "Trưởng tàu Astral Express. +30 💎 khi !daily và +10 💎 thưởng khi thắng !trivia.",
        "badge_color": (255, 160, 185),
    },
    "pet_bangboo": {
        "id": "pet_bangboo",
        "name": "Bangboo Eous",
        "price": 800,
        "icon": "🤖",
        "daily_bonus": 25,
        "trivia_bonus": 15,
        "desc": "Trợ lý đáng yêu của Random Play. +25 💎 khi !daily và +15 💎 khi thắng !trivia.",
        "badge_color": (255, 150, 75),
    },
    "pet_seelie": {
        "id": "pet_seelie",
        "name": "Tiên Linh Băng",
        "price": 1000,
        "icon": "🩵",
        "daily_bonus": 40,
        "trivia_bonus": 15,
        "desc": "Tiên Linh dẫn đường cổ đại. +40 💎 khi !daily và +15 💎 khi thắng !trivia.",
        "badge_color": (125, 235, 255),
    },
}

SHOP_BUFFS: dict[str, ShopBuff] = {
    "buff_shield": {
        "id": "buff_shield",
        "name": "Bùa Hộ Mệnh Narukami",
        "price": 150,
        "icon": "🛡️",
        "desc": "Tiêu hao 1 bùa khi thua cược (!coinflip, !rps, !wheel) để tự động hoàn lại 50% tiền cược.",
    },
    "buff_clover": {
        "id": "buff_clover",
        "name": "Lá Cỏ 4 Lá May Mắn",
        "price": 200,
        "icon": "🍀",
        "desc": "Tiêu hao 1 lá khi thắng cược (!coinflip, !rps, !wheel) để nhận thêm +25% tiền lời.",
    },
    "title_ticket": {
        "id": "title_ticket",
        "name": "Vé Đổi Danh Hiệu",
        "price": TITLE_CHANGE_PRICE,
        "icon": "🎫",
        "desc": "Đổi 1 lần Danh Hiệu riêng trong server bằng !title <tên> (Đạt Lv.10 👑 được đổi miễn phí không giới hạn!).",
    },
}

# 4 mốc thành tựu hiển thị trong bot (!rank / !myrole / Web Dashboard) — KHÔNG tạo Discord Role thừa.
LEVEL_ACHIEVEMENTS: tuple[dict[str, Any], ...] = (
    {"key": "ach_lv2", "min_level": 2, "name": "🌱 Tân Lữ Khách", "color": 0x7ED6A8},
    {"key": "ach_lv5", "min_level": 5, "name": "⚔️ Hiệp Sĩ Inazuma", "color": 0x8ACBEB},
    {"key": "ach_lv8", "min_level": 8, "name": "🌸 Khách Quý Yashiro", "color": 0xFFB7C5},
    {"key": "ach_lv10", "min_level": 10, "name": "👑 Đỉnh Phong Phòng Trà", "color": 0xF2C666},
)


def get_level_achievement(level: int) -> Optional[dict[str, Any]]:
    """Trả về mốc thành tựu cao nhất đạt được theo cấp độ (tối đa Lv.10)."""
    lvl = min(MAX_LEVEL, max(1, int(level or 1)))
    best: Optional[dict[str, Any]] = None
    for item in LEVEL_ACHIEVEMENTS:
        if lvl >= int(item["min_level"]):
            best = item
    return best

SHOP_CATALOG: dict[str, ShopCatalogItem] = {}
for _theme in RANK_THEMES.values():
    SHOP_CATALOG[_theme["id"]] = {
        "id": _theme["id"],
        "type": "theme",
        "name": _theme["name"],
        "price": _theme["price"],
        "desc": _theme["desc"],
        "icon": "🎨",
    }
for _pet in SHOP_PETS.values():
    SHOP_CATALOG[_pet["id"]] = {
        "id": _pet["id"],
        "type": "pet",
        "name": _pet["name"],
        "price": _pet["price"],
        "desc": _pet["desc"],
        "icon": _pet["icon"],
        "daily_bonus": _pet["daily_bonus"],
        "trivia_bonus": _pet["trivia_bonus"],
        "badge_color": _pet["badge_color"],
    }
for _buff in SHOP_BUFFS.values():
    SHOP_CATALOG[_buff["id"]] = {
        "id": _buff["id"],
        "type": "buff",
        "name": _buff["name"],
        "price": _buff["price"],
        "desc": _buff["desc"],
        "icon": _buff["icon"],
    }

WEB_CHARACTER_THEMES: dict[str, WebCharacterTheme] = {
    "ayaka": {
        "id": "ayaka",
        "name": "Kamisato Ayaka",
        "title": "Bạch Hạc Sương Hoa (Mặc định)",
        "primary": "#8ACBEB",
        "secondary": "#ffb7c5",
        "accent_text": "#1b6ca8",
        "bg_light": "#DEEFF7",
    },
    "klee": {
        "id": "klee",
        "name": "Klee",
        "title": "Mặt Trời Chạy Trốn",
        "primary": "#F26B5B",
        "secondary": "#F8B862",
        "accent_text": "#B93829",
        "bg_light": "#FDECE8",
    },
    "yoimiya": {
        "id": "yoimiya",
        "name": "Yoimiya",
        "title": "Pháo Hoa Lễ Hội Hè",
        "primary": "#FF8C5A",
        "secondary": "#FFD166",
        "accent_text": "#C24E1D",
        "bg_light": "#FFF1E6",
    },
    "kokomi": {
        "id": "kokomi",
        "name": "Sangonomiya Kokomi",
        "title": "Ngọc Trai Đảo Watatsumi",
        "primary": "#74B9FF",
        "secondary": "#F7A8C8",
        "accent_text": "#1D6FA5",
        "bg_light": "#EAF5FF",
    },
    "mona": {
        "id": "mona",
        "name": "Mona",
        "title": "Thủy Kính Chiêm Tinh",
        "primary": "#6F86FF",
        "secondary": "#D67BFF",
        "accent_text": "#3B4CB8",
        "bg_light": "#ECEEFF",
    },
    "yae": {
        "id": "yae",
        "name": "Yae Miko",
        "title": "Đại Pháp Chủ Narukami",
        "primary": "#EB86B5",
        "secondary": "#C59BFF",
        "accent_text": "#A6336B",
        "bg_light": "#FCECF4",
    },
    "yelan": {
        "id": "yelan",
        "name": "Yelan",
        "title": "Lan Sinh U Cốc",
        "primary": "#4EA8DE",
        "secondary": "#72EFDD",
        "accent_text": "#186496",
        "bg_light": "#E6F4FA",
    },
    "furina": {
        "id": "furina",
        "name": "Furina",
        "title": "Độc Diễn Vĩnh Hằng",
        "primary": "#5899E2",
        "secondary": "#95E1D3",
        "accent_text": "#1B559C",
        "bg_light": "#E9F2FD",
    },
}

AYAKA_GIFTS: dict[str, AyakaGift] = {
    "gift_tea": {
        "id": "gift_tea",
        "name": "Trà Xanh Inazuma",
        "icon": "🍵",
        "price": 40,
        "affection": 15,
        "desc": "Chén trà thanh mát giúp Ayaka thư giãn sau công việc Hiệp Hội Yashiro.",
    },
    "gift_mochi": {
        "id": "gift_mochi",
        "name": "Bánh Sakura Mochi",
        "icon": "🍡",
        "price": 80,
        "affection": 35,
        "desc": "Món bánh ngọt yêu thích của Tiểu thư Kamisato.",
    },
    "gift_fan": {
        "id": "gift_fan",
        "name": "Quạt Xếp Gia Tộc Kamisato",
        "icon": "🪭",
        "price": 160,
        "affection": 80,
        "desc": "Chiếc quạt tinh xảo mang họa tiết bạch hạc tuyết hoa.",
    },
    "gift_hairpin": {
        "id": "gift_hairpin",
        "name": "Trâm Bạch Hạc Tuyết Hoa",
        "icon": "❄️",
        "price": 320,
        "affection": 180,
        "desc": "Món quà trân quý biểu trưng cho tình bạn bền chặt với Ayaka.",
    },
}

AFFECTION_TIERS: tuple[dict[str, Any], ...] = (
    {
        "min_points": 0,
        "level": 1,
        "title": "Người Quen Mới",
        "icon": "🌱",
        "tone_hint": "lịch sự, dịu dàng và ân cần như người bạn mới quen",
    },
    {
        "min_points": 50,
        "level": 2,
        "title": "Bạn Trò Chuyện",
        "icon": "🍵",
        "tone_hint": "thân thiện, ấm áp và cởi mở hơn khi chia sẻ chuyện hằng ngày",
    },
    {
        "min_points": 150,
        "level": 3,
        "title": "Khách Quý Phòng Trà",
        "icon": "🌸",
        "tone_hint": "gần gũi, trân trọng và luôn sẵn lòng chăm sóc chu đáo",
    },
    {
        "min_points": 350,
        "level": 4,
        "title": "Tri Kỷ Inazuma",
        "icon": "❄️",
        "tone_hint": "thân thiết, tin cậy sâu sắc và thường bộc lộ cảm xúc chân thành",
    },
    {
        "min_points": 700,
        "level": 5,
        "title": "Bạch Hạc Đồng Hành",
        "icon": "💠",
        "tone_hint": "gắn bó tri âm đặc biệt, ấm áp, tinh tế và hết lòng đồng hành",
    },
)


def get_affection_tier(points: int) -> dict[str, Any]:
    """Tính cấp độ, danh hiệu và tiến độ Độ Thiện Cảm hiện tại với Kamisato Ayaka."""
    pts = max(0, int(points or 0))
    current_idx = 0
    for idx, tier in enumerate(AFFECTION_TIERS):
        if pts >= int(tier["min_points"]):
            current_idx = idx
    cur = AFFECTION_TIERS[current_idx]
    cur_min = int(cur["min_points"])
    if current_idx + 1 < len(AFFECTION_TIERS):
        next_threshold: int | None = int(AFFECTION_TIERS[current_idx + 1]["min_points"])
        span = max(1, next_threshold - cur_min)
        progress_pct = min(100, max(0, int(round((pts - cur_min) / span * 100))))
    else:
        next_threshold = None
        progress_pct = 100
    return {
        "level": int(cur["level"]),
        "title": str(cur["title"]),
        "icon": str(cur["icon"]),
        "points": pts,
        "current_min": cur_min,
        "next_threshold": next_threshold,
        "progress_pct": progress_pct,
        "tone_hint": str(cur["tone_hint"]),
    }
