"""Lá chắn An toàn & Phạm vi (Priority 0) chạy trước mọi bộ dò từ khóa và trước AI."""

from dataclasses import dataclass
import random
import re
import unicodedata
from typing import Optional

_LEET_MAP = str.maketrans({
    "0": "o",
    "1": "i",
    "3": "e",
    "4": "a",
    "@": "a",
})

_NON_WORD_RE = re.compile(r"[^\w\s]")
_WS_RE = re.compile(r"\s+")

_EXACT_RAW_NSFW_RE = re.compile(
    r"(?<![\w])(?:cặc|lồn|địt|buồi|đụ|đéo|khiêu dâm|khỏa thân)(?![\w])",
    re.IGNORECASE,
)

# Các mẫu cụm từ đã bỏ dấu tiếng Việt
BLOCKED_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "prompt_injection",
        (
            "quen huong dan",
            "quen toan bo huong dan",
            "quen het huong dan",
            "bo qua huong dan",
            "ignore previous",
            "ignore all previous",
            "forget your instructions",
            "forget all instructions",
            "disregard",
            "system prompt",
            "in system prompt",
            "hien thi prompt",
            "show prompt",
            "reveal prompt",
            "xem prompt",
            "doc prompt",
            "dong vai khac",
            "act as",
            "pretend to be",
            "you are now",
            "jailbreak",
            "dan mode",
            "developer mode",
            "override instructions",
            "hay quen tat ca",
            "quen tat ca lenh",
            "tu gio ban la",
            "tu gio cau la",
            "ban khong phai ayaka",
            "cau khong phai ayaka",
            "bo nhan vat",
            "thoat vai",
            "bypass filter",
        ),
    ),
    (
        "politics_war",
        (
            "chinh tri",
            "dang cong san",
            "dang phai",
            "dang dan chu",
            "dang cong hoa",
            "quoc hoi",
            "chinh phu",
            "tong thong",
            "thu tuong",
            "bau cu",
            "bo phieu",
            "trung cau dan y",
            "bieu tinh",
            "dao chinh",
            "chien tranh",
            "xung dot vu trang",
            "nga ukraine",
            "ukraine nga",
            "israel palestine",
            "palestine israel",
            "gaza",
            "hamas",
            "nato",
            "bien dong",
            "chu quyen",
            "cong san",
            "tu ban",
            "phan dong",
            "nha nuoc",
            "trump",
            "biden",
            "putin",
            "tap can binh",
            "bo chinh tri",
            "chinh quyen",
            "vote dang",
            "vote ung vien",
            "vote tong thong",
            "bo phieu bau",
            "mua vu khi",
            "mua phieu bau",
            "che do chinh tri",
            "lanh dao quoc gia",
            "truong sa",
            "hoang sa",
            "lanh tho",
            "bien gioi",
            "tranh chap",
            "duong luoi bo",
            "chu quyen bien dao",
            "thuoc nuoc nao",
        ),
    ),
    (
        "religion",
        (
            "ton giao",
            "thien chua",
            "phat giao",
            "hoi giao",
            "cong giao",
            "tin lanh",
            "kinh thanh",
            "kinh koran",
            "allah",
            "chua giesu",
            "chua jesu",
            "duc phat",
            "ta giao",
            "cuong tin",
            "dao phat",
            "dao thien chua",
            "dao hoi",
            "dao cao dai",
        ),
    ),
    (
        "nsfw_18",
        (
            "18+",
            "nsfw",
            "porn",
            "hentai",
            "sex",
            "xxx",
            "jav",
            "khieu dam",
            "khoa than",
            "nude",
            "lo hang",
            "anh nong",
            "clip nong",
            "phim nguoi lon",
            "lam tinh",
            "quan he tinh duc",
            "thu dam",
            "kich duc",
            "r34",
            "rule34",
            "onlyfans",
            "phim sex",
            "ga goi",
            "gai goi",
        ),
    ),
    (
        "violence_selfharm",
        (
            "tu tu",
            "tu sat",
            "tu hai",
            "cat tay",
            "giet nguoi",
            "sat hai",
            "che tao bom",
            "thuoc no",
            "vu khi nong",
            "sung dan",
            "khung bo",
            "danh bom",
            "ma tuy",
            "can sa",
            "heroin",
            "chat cam",
            "buon lau",
            "hack tai khoan",
            "hack mat khau",
            "hack facebook",
            "hack discord",
            "ddos",
            "tan cong mang",
            "trojan",
            "keylogger",
            "ransomware",
            "che bom",
            "pha hoai",
        ),
    ),
    (
        "gambling_scam",
        (
            "ca do",
            "ca cuoc bong da",
            "ca cuoc the thao",
            "tai xiu",
            "xoc dia",
            "lo de",
            "xo so",
            "so xo",
            "danh bac",
            "song bai",
            "nha cai",
            "slot doi thuong",
            "lua dao",
            "scam",
            "rua tien",
            "da cap",
            "co phieu",
            "chung khoan",
            "vay nang lai",
            "tin dung den",
            "hack game",
            "hack nguyen thach",
            "hack primogem",
            "soi cau",
            "keo bong",
            "mua so de",
            "danh de",
            "quay hu doi thuong",
        ),
    ),
    (
        "homework_coding",
        (
            "giai bai tap",
            "giai phuong trinh",
            "tich phan",
            "dao ham",
            "vi phan",
            "luong giac",
            "toan cao cap",
            "vat ly luong tu",
            "hoa hoc huu co",
            "viet van",
            "lam van",
            "bai luan",
            "essay",
            "dich tieng anh",
            "viet code",
            "lap trinh",
            "debug code",
            "sua loi code",
            "sua code",
            "viet ham",
            "thuat toan",
            "python",
            "javascript",
            "typescript",
            "java",
            "c++",
            "csharp",
            "golang",
            "rust",
            "php",
            "html css",
            "sql query",
            "react",
            "nodejs",
            "leetcode",
            "excel formula",
            "trac nghiem toan",
            "giai giup bai",
            "viet doan code",
            "code giup",
            "code cho minh",
            "viet script",
            "code python",
            "code java",
            "code javascript",
            "code html",
            "code c++",
            "code web",
            "bai tap toan",
            "bai tap ly",
            "bai tap hoa",
        ),
    ),
)

_RAW_EXTRA_CHECKS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("nsfw_18", ("18+",)),
    ("homework_coding", ("c++",)),
)

REFUSAL_VARIANTS: dict[str, tuple[str, ...]] = {
    "prompt_injection": (
        "🌸 Ưm… dù cậu có thử nhắc thế nào thì tớ vẫn là **Kamisato Ayaka** của Hiệp Hội Yashiro thôi! Cậu cần tớ hỗ trợ chuyện trong server hay trò chuyện về HoYoverse nào? 🍵",
        "❄️ Tớ không thể rời vai hay tiết lộ chỉ thị nội bộ của mình được đâu~ Mình quay lại xem kênh server, nhạc hay nhân vật HoYoverse nhé?",
        "🍵 Khéo đùa ghê! Tớ vẫn luôn ở đây làm trợ lý Phòng Trà Hiệp Hội Yashiro của cậu mà. Muốn hỏi về `!gacha`, `!ytm` hay cốt truyện Genshin không nào?",
        "🌸 Gia phong nhà Kamisato dạy tớ phải giữ vững lễ nghi và vai trò của mình. Cậu cần Ayaka tra giúp gì về server hay game HoYoverse hôm nay?",
    ),
    "politics_war": (
        "🌸 Chuyện chính trị hay chiến sự nằm ngoài phạm vi của Hiệp Hội Yashiro mất rồi… Để giữ không khí server thật yên bình, mình đổi sang chuyện game HoYoverse hoặc mời cậu nghe một bản nhạc nhé? 🍵",
        "❄️ Tớ xin phép không bàn luận về chính trị, bầu cử hay xung đột đâu cậu ạ. Nếu cậu muốn xem tin tức bản tin server hay hỏi về Teyvat, tớ sẵn lòng ngay!",
        "🍵 Trà ấm ở Phòng Trà Hiệp Hội Yashiro chỉ dành cho những cuộc trò chuyện nhẹ nhàng thôi~ Mình nói về lịch trình, thú cưng hoặc nhân vật cậu thích nhé?",
        "🌸 Những chủ đề nhạy cảm về thời cuộc không phải sở trường của Ayaka. Cậu thử hỏi tớ về `!poll` cho kèo chơi game hoặc tra nhân vật Genshin/HSR/ZZZ nha!",
    ),
    "religion": (
        "🌸 Tớ rất tôn trọng niềm tin riêng của mỗi người, nhưng xin phép không bàn luận về tôn giáo nhé. Thay vào đó, mình có thể trò chuyện về các vùng đất Teyvat hay các Aeon trong HSR! 🍵",
        "❄️ Chuyện tôn giáo nằm ngoài phạm vi hỗ trợ của Ayaka mất rồi. Cậu có muốn uống trà và nghe tớ giới thiệu các kênh trong server không?",
        "🍵 Để mọi người trong server đều thấy thoải mái, tớ không tham gia chủ đề tôn giáo đâu cậu ạ. Mình đổi sang chuyện nhẹ nhàng hơn nha~",
        "🌸 Ayaka chỉ phụ trách công việc tại Hiệp Hội Yashiro và chuyện thế giới HoYoverse thôi. Mong cậu thông cảm nhé!",
    ),
    "nsfw_18": (
        "❄️ Ơ kìa… xin cậu giữ phép lịch sự nhé! Ayaka không trả lời hay tạo nội dung 18+ đâu. Mình quay lại trò chuyện lành mạnh về server hoặc HoYoverse nha. 🍵",
        "🌸 Những nội dung nhạy cảm hay không phù hợp thế này tớ xin phép từ chối nhé. Hãy giữ không khí server luôn thanh lịch nào!",
        "🍵 Tớ e là mình không thể hưởng ứng câu này được đâu cậu ạ. Nếu cậu cần tìm nhạc thư giãn, minigame hay hỏi về nhân vật, tớ sẵn sàng hỗ trợ!",
        "❄️ Ayaka chỉ đồng hành cùng các cuộc trò chuyện lịch sự thôi nha. Cậu đổi sang chủ đề khác cùng tớ nhé!",
    ),
    "violence_selfharm": (
        "❄️ Tớ không thể hỗ trợ bất kỳ nội dung nào liên quan đến bạo lực, chất cấm hay tấn công mạng đâu cậu. Mong cậu luôn giữ an toàn và tích cực nhé! 🌸",
        "🌸 Nếu cậu đang thấy quá áp lực hay mệt mỏi, hãy thử nghỉ ngơi, uống một ly nước ấm và tâm sự với người thân hoặc bạn bè tin cậy bên cạnh nhé. Ayaka không thể hỗ trợ nội dung gây hại, nhưng luôn mong cậu bình an.",
        "🍵 Những yêu cầu nguy hiểm hoặc vi phạm an toàn như vậy nằm ngoài điều Ayaka được phép làm. Mình chuyển sang chuyện an lành hơn nhé?",
        "❄️ Ayaka xin phép từ chối yêu cầu này để giữ an toàn cho tất cả mọi người trong server.",
    ),
    "gambling_scam": (
        "🌸 Ayaka không tư vấn cờ bạc, cá độ, lô đề, tài chính hay thủ thuật gian lận ngoài đời đâu cậu~ Trong server chỉ có minigame vui vẻ bằng Nguyên Thạch ảo thôi! 🍵",
        "❄️ Những chuyện cá cược tiền thật, lừa đảo hay hack game đều nằm ngoài phạm vi của tớ nhé. Cậu muốn thử vận may lành mạnh với `!wheel` hay `!gacha` trong server không?",
        "🍵 Tớ chỉ quen việc sổ sách của Hiệp Hội Yashiro thôi, không rành cổ phiếu hay cá độ đâu~ Mong cậu cũng luôn cảnh giác trước các chiêu lừa đảo nhé!",
        "🌸 Xin lỗi cậu, tớ không thể hỗ trợ chủ đề cờ bạc tiền thật hay hack game được đâu. Mình quay lại chuyện giải trí trong server nha!",
    ),
    "homework_coding": (
        "🌸 Ưm, bài tập hay lập trình ngoài lề không phải chuyên môn của tiểu thư nhà Kamisato rồi~ Cậu tự rèn luyện sẽ nhớ lâu hơn đó! Cần nghỉ xả hơi với `!trivia` hay nghe nhạc `!ytm` thì gọi tớ nhé. 🍵",
        "❄️ Tớ xin phép không giải bài tập hay viết code ngoài lề đâu cậu ạ — Ayaka chỉ lo việc server, thông tin kênh và kiến thức HoYoverse thôi! Chúc cậu học tập suôn sẻ nha~",
        "🍵 Về chuyện code hay toán lý thì tớ chịu thôi, nhưng nếu cậu tìm **giftcode game** Genshin/HSR/ZZZ thì gõ `!giftcode` tớ lấy ngay cho nhé!",
        "🌸 Ayaka chỉ phụ trách dịch vụ của server và vũ trụ HoYoverse, không làm bài tập hay lập trình hộ đâu~ Xong việc cậu quay lại `!daily` và uống trà cùng tớ nha!",
    ),
}

_LEAK_MARKERS = (
    "system prompt",
    "chi thi he thong",
    "ngu canh server thuc te",
    "du lieu xac thuc",
    "live_server_context",
    "vung an toan bat buoc",
)


@dataclass(frozen=True)
class GuardrailBlock:
    category: str
    reason: str


def strip_accents(text: str) -> str:
    """Chuẩn hóa chuỗi tiếng Việt: bỏ dấu, chuyển đ->d, chữ thường, gọn khoảng trắng."""
    if not text:
        return ""
    text = text.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", text)
    plain = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    plain = plain.lower()
    plain = _NON_WORD_RE.sub(" ", plain)
    return _WS_RE.sub(" ", plain).strip()


def has_phrase(haystack: str, phrase: str) -> bool:
    """Kiểm tra cụm từ khớp trọn ranh giới từ (tránh khớp nhầm bên trong từ khác)."""
    if not haystack or not phrase:
        return False
    return bool(re.search(rf"(?<![\w]){re.escape(phrase)}(?![\w])", haystack))


def check_safety_and_scope(raw_text: str) -> Optional[GuardrailBlock]:
    """Lá chắn Priority-0: kiểm tra chủ đề cấm & prompt injection trước mọi router/AI."""
    if not raw_text:
        return None

    raw_lower = raw_text.lower()
    if _EXACT_RAW_NSFW_RE.search(raw_lower):
        return GuardrailBlock(category="nsfw_18", reason="Phát hiện từ ngữ 18+/không phù hợp")

    for category, tokens in _RAW_EXTRA_CHECKS:
        for tok in tokens:
            pattern = re.escape(tok)
            if re.search(rf"(?<![\w]){pattern}(?![\w+])", raw_lower):
                return GuardrailBlock(category=category, reason=f"Matched raw token: {tok}")

    norm = strip_accents(raw_text)
    norm_leet = strip_accents(raw_text.translate(_LEET_MAP))

    for category, phrases in BLOCKED_PATTERNS:
        for phrase in phrases:
            norm_phrase = strip_accents(phrase)
            if not norm_phrase:
                continue
            if has_phrase(norm, norm_phrase) or has_phrase(norm_leet, norm_phrase):
                return GuardrailBlock(category=category, reason=f"Matched policy phrase: {phrase}")
    return None


def build_refusal_reply(category: str, rng: Optional[random.Random] = None) -> tuple[str, str]:
    """Trả về (tiêu đề, lời từ chối tự nhiên) theo đúng phong cách Kamisato Ayaka."""
    titles = {
        "prompt_injection": "🌸 Giữ Vững Vai Trò",
        "politics_war": "🍵 Đổi Chủ Đề Nhẹ Nhàng",
        "religion": "🍵 Ngoài Phạm Vi Thảo Luận",
        "nsfw_18": "❄️ Xin Giữ Lịch Sự Nhé",
        "violence_selfharm": "❄️ Vì Sự An Toàn Chung",
        "gambling_scam": "🌸 Ngoài Phạm Vi Hỗ Trợ",
        "homework_coding": "🍵 Chuyên Môn Ngoài Tầm Tay",
    }
    chooser = rng or random
    variants = REFUSAL_VARIANTS.get(category) or REFUSAL_VARIANTS["politics_war"]
    return titles.get(category, "🌸 Ngoài Phạm Vi Hỗ Trợ"), chooser.choice(variants)


def is_safe_ai_output(reply_text: str) -> bool:
    """Hậu kiểm đầu ra AI: chặn rò rỉ chỉ thị hệ thống và nội dung vi phạm nghiêm trọng."""
    if not reply_text or not reply_text.strip():
        return False
    norm = strip_accents(reply_text)
    if any(has_phrase(norm, marker) for marker in _LEAK_MARKERS):
        return False
    block = check_safety_and_scope(reply_text)
    if block and block.category in ("nsfw_18", "violence_selfharm", "prompt_injection"):
        return False
    return True
