"""Tra cứu nhân vật/thông tin HoYoverse thời gian thực từ Fandom MediaWiki API (0đ, nhẹ RAM)."""

from dataclasses import dataclass
import re
import time
from typing import Optional
from urllib.parse import quote

import aiohttp
import discord

from core.guardrails import has_phrase, strip_accents

WIKI_SOURCES: dict[str, tuple[str, str, str, int]] = {
    "genshin": ("genshin-impact.fandom.com", "Genshin Impact", "🌍", 0x48C9B0),
    "hsr": ("honkai-star-rail.fandom.com", "Honkai: Star Rail", "🚂", 0x9B59B6),
    "zzz": ("zenless-zone-zero.fandom.com", "Zenless Zone Zero", "📼", 0xE67E22),
}

_CACHE_TTL_HIT_SEC = 21600.0  # 6 giờ
_CACHE_TTL_MISS_SEC = 900.0   # 15 phút
_CACHE_MAX_SIZE = 120
_WIKI_CACHE: dict[str, tuple[float, float, Optional["WikiEntity"]]] = {}

_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", flags=re.DOTALL)
_REF_BLOCK_RE = re.compile(r"<ref\b[^>]*>.*?</ref>", flags=re.DOTALL | re.IGNORECASE)
_REF_SELF_RE = re.compile(r"<ref\b[^>]*/\s*>", flags=re.IGNORECASE)
_HTML_TAG_RE = re.compile(r"</?[a-z][^>]*>", flags=re.IGNORECASE)
_LANG_TEMPLATE_RE = re.compile(r"\{\{\s*Lang\s*\|\s*([^|}]+)(?:\|[^}]*)?\}\}", flags=re.IGNORECASE)
_WIKI_LINK_LABEL_RE = re.compile(r"\[\[[^\]|]+\|([^\]]+)\]\]")
_WIKI_LINK_PLAIN_RE = re.compile(r"\[\[([^\]]+)\]\]")
_BOLD_ITALIC_RE = re.compile(r"'{2,3}")
_WS_RE = re.compile(r"[ \t]+")
_MULTI_NL_RE = re.compile(r"\n{2,}")

_ELEMENT_TEMPLATES = {
    "electro", "cryo", "pyro", "hydro", "anemo", "geo", "dendro",
    "physical", "quantum", "imaginary", "ice", "fire", "wind", "lightning", "ether",
}

_INFOBOX_KEYS = (
    "quality", "rarity", "element", "combatType", "attribute",
    "weapon", "path", "specialty", "region", "faction", "affiliation",
    "realname", "constellation", "title", "name",
)

_VI_ARCHON_TO_WIKI: tuple[tuple[str, str, str], ...] = (
    ("bang than", "Anastasya", "genshin"),
    ("tsaritsa", "Anastasya", "genshin"),
    ("anastasya", "Anastasya", "genshin"),
    ("loi than", "Raiden Shogun", "genshin"),
    ("hoa than", "Mavuika", "genshin"),
    ("thuy than", "Furina", "genshin"),
    ("thao than", "Nahida", "genshin"),
    ("nham than", "Zhongli", "genshin"),
    ("phong than", "Venti", "genshin"),
)

_WRAPPER_PREFIXES = (
    r"đánh\s+giá\s+(?:của\s+)?(?:bạn|cậu|ayaka|tớ|em)?\s*(?:về|cho)\s+",
    r"(?:bạn|cậu|ayaka)\s+(?:nghĩ|thấy)\s+sao\s+về\s+",
    r"cho\s+(?:tớ|mình|tôi|tui)\s+(?:hỏi|biết|xem)\s+(?:về|thông\s+tin\s+về)?\s*",
    r"còn\s+về\s+",
    r"kể\s+(?:cho\s+(?:tớ|mình|tôi)\s+)?(?:nghe\s+)?về\s+",
    r"giới\s+thiệu\s+(?:về\s+)?",
    r"thông\s+tin\s+(?:về\s+)?",
    r"tìm\s+(?:hiểu\s+)?(?:về\s+)?",
    r"tra\s+cứu\s+",
    r"hỏi\s+về\s+",
    r"nhân\s+vật\s+",
    r"hầu\s+gái\s+",
    r"đại\s+hầu\s+gái\s+",
    r"tiểu\s+thư\s+",
    r"nữ\s+hoàng\s+",
    r"tướng\s+quân\s+",
    r"đội\s+trưởng\s+",
    r"quản\s+gia\s+",
    r"về\s+",
)

_WRAPPER_SUFFIXES = (
    r"\s+(?:trong|ở)\s+(?:genshin(?:\s+impact)?|gs|gi|hsr|honkai(?:\s*:\s*star\s+rail)?|star\s+rail|zzz|zenless(?:\s+zone\s+zero)?).*$",
    r"\s+thì\s+sao.*$",
    r"\s+như\s+thế\s+nào.*$",
    r"\s+ra\s+sao.*$",
    r"\s+là\s+ai.*$",
    r"\s+là\s+gì.*$",
    r"\s+có\s+mạnh\s+(?:không|ko|hong).*$",
    r"\s+chơi\s+(?:hệ|gì|như\s+thế\s+nào).*$",
    r"\s+(?:vậy|nha|nhé|nhe|ạ|đi|với|nhỉ)\s*$",
)

_NON_ENTITY_PHRASES = (
    "hom nay", "bay gio", "ngay mai", "met", "buon", "chan", "ngu ngon", "cam on",
    "khoe khong", "uong tra", "an com", "dang lam gi", "yeu ayaka", "thuong ayaka",
    "server", "may chu", "nguyen thach", "gacha", "kenh", "admin", "online",
    "thoi tiet", "bao thuc", "nhac", "diem danh", "cua hang", "thu cung", "reset",
    "phien ban", "version", "giftcode", "code game",
)

_GENERIC_VI_WORDS = {
    "minh", "toi", "to", "tui", "cau", "ban", "em", "anh", "chi", "khong", "co",
    "la", "gi", "ai", "sao", "duoc", "nhu", "the", "nao", "voi", "cua", "cho",
    "trong", "ngoai", "ngay", "thang", "nam", "gio", "phut", "oi", "a", "ha", "nhi",
    "lam", "an", "ngu", "di", "ve", "nay", "kia", "do", "rat", "hoi", "qua", "lam",
}


@dataclass(frozen=True)
class WikiEntity:
    game_key: str
    game_title: str
    emoji: str
    color: int
    title: str
    summary: str
    fields: dict[str, str]
    thumbnail: str
    page_url: str


def reset_wiki_cache() -> None:
    _WIKI_CACHE.clear()


def _strip_balanced_templates(text: str) -> str:
    """Loại bỏ các thẻ {{...}} còn sót mà không phá chữ thường bên ngoài."""
    out: list[str] = []
    depth = 0
    i = 0
    n = len(text)
    while i < n:
        if i + 1 < n and text[i] == "{" and text[i + 1] == "{":
            depth += 1
            i += 2
            continue
        if i + 1 < n and text[i] == "}" and text[i + 1] == "}" and depth > 0:
            depth -= 1
            i += 2
            continue
        if depth == 0:
            out.append(text[i])
        i += 1
    return "".join(out)


def _extract_infobox_block(wikitext: str) -> tuple[str, str]:
    """Tách khối {{...Infobox...}} đầu tiên và phần văn bản giới thiệu phía sau."""
    match = re.search(r"\{\{[^|{}\n]*Infobox\b", wikitext, flags=re.IGNORECASE)
    if not match:
        return "", wikitext
    start = match.start()
    depth = 0
    i = start
    n = len(wikitext)
    while i < n - 1:
        two = wikitext[i:i + 2]
        if two == "{{":
            depth += 1
            i += 2
            continue
        if two == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                return wikitext[start:i], wikitext[i:]
            continue
        i += 1
    return wikitext[start:], ""


def _clean_inline_wiki_value(val: str) -> str:
    txt = _HTML_COMMENT_RE.sub("", val or "")
    txt = _REF_BLOCK_RE.sub("", txt)
    txt = _REF_SELF_RE.sub("", txt)
    txt = _HTML_TAG_RE.sub(" ", txt)
    txt = _LANG_TEMPLATE_RE.sub(lambda m: m.group(1), txt)
    txt = _strip_balanced_templates(txt)
    txt = _WIKI_LINK_LABEL_RE.sub(r"\1", txt)
    txt = _WIKI_LINK_PLAIN_RE.sub(r"\1", txt)
    txt = _BOLD_ITALIC_RE.sub("", txt)
    return _WS_RE.sub(" ", txt).strip(" ,;|")


def parse_fandom_section0(wikitext: str) -> tuple[dict[str, str], str]:
    """Trích xuất trường Infobox sạch và đoạn mở đầu tiếng Anh/gốc từ Fandom Wikitext."""
    if not wikitext:
        return {}, ""

    cleaned = _HTML_COMMENT_RE.sub("", wikitext)
    cleaned = _REF_BLOCK_RE.sub("", cleaned)
    cleaned = _REF_SELF_RE.sub("", cleaned)

    infobox_raw, after_infobox = _extract_infobox_block(cleaned)
    fields: dict[str, str] = {}
    if infobox_raw:
        for line in infobox_raw.splitlines():
            m = re.match(r"^\s*\|\s*([a-zA-Z0-9_]+)\s*=\s*(.+?)\s*$", line)
            if not m:
                continue
            key = m.group(1)
            if key not in _INFOBOX_KEYS or key in fields:
                continue
            val = _clean_inline_wiki_value(m.group(2))
            if val and not val.startswith("<gallery"):
                fields[key] = val[:100]

    body = after_infobox or cleaned
    body = _LANG_TEMPLATE_RE.sub(lambda m: m.group(1), body)

    def _replace_element(match: re.Match) -> str:
        inner = match.group(1).strip()
        if inner.lower() in _ELEMENT_TEMPLATES:
            return inner
        return match.group(0)

    body = re.sub(r"\{\{\s*([a-zA-Z]+)\s*\}\}", _replace_element, body)
    body = _strip_balanced_templates(body)
    body = _WIKI_LINK_LABEL_RE.sub(r"\1", body)
    body = _WIKI_LINK_PLAIN_RE.sub(r"\1", body)
    body = _BOLD_ITALIC_RE.sub("", body)
    body = _HTML_TAG_RE.sub(" ", body)

    paragraphs = []
    for raw_p in body.splitlines():
        p = _WS_RE.sub(" ", raw_p).strip()
        if not p or p.startswith("|") or p.startswith("==") or p.startswith("File:") or p.startswith("Category:"):
            continue
        paragraphs.append(p)

    summary = _MULTI_NL_RE.sub("\n", "\n".join(paragraphs[:3])).strip()
    if len(summary) > 480:
        summary = summary[:477].rsplit(" ", 1)[0] + "..."
    return fields, summary


def extract_wiki_candidate(raw_text: str) -> tuple[str, Optional[str]]:
    """Tách tên nhân vật/chủ thể HoYoverse từ câu tiếng Việt tự nhiên (bỏ qua chat đời thường)."""
    text = (raw_text or "").strip()
    if not text:
        return "", None

    norm = strip_accents(text)
    if not norm:
        return "", None

    for phrase in _NON_ENTITY_PHRASES:
        if has_phrase(norm, phrase):
            return "", None

    # Ưu tiên alias Thất Thần tiếng Việt chính xác
    for vi_phrase, wiki_title, game_key in _VI_ARCHON_TO_WIKI:
        if has_phrase(norm, vi_phrase):
            return wiki_title, game_key

    preferred_game: Optional[str] = None
    if any(has_phrase(norm, k) for k in ("genshin", "gs", "gi", "teyvat", "snezhnaya")):
        preferred_game = "genshin"
    elif any(has_phrase(norm, k) for k in ("hsr", "star rail", "honkai star rail", "amphoreus", "penacony")):
        preferred_game = "hsr"
    elif any(has_phrase(norm, k) for k in ("zzz", "zenless", "new eridu")):
        preferred_game = "zzz"

    cleaned = re.sub(r"[?!.,;:\"'()\[\]]+", " ", text).strip()
    for _ in range(4):
        prev = cleaned
        for pat in _WRAPPER_PREFIXES:
            cleaned = re.sub(rf"^\s*{pat}", "", cleaned, flags=re.IGNORECASE).strip()
        if cleaned == prev:
            break
    for _ in range(3):
        prev = cleaned
        for pat in _WRAPPER_SUFFIXES:
            cleaned = re.sub(pat, "", cleaned, flags=re.IGNORECASE).strip()
        if cleaned == prev:
            break

    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return "", preferred_game

    tokens = strip_accents(cleaned).split()
    if not tokens or len(tokens) > 4:
        return "", preferred_game
    if len(tokens) == 1 and len(tokens[0]) < 3:
        return "", preferred_game
    if all(t in _GENERIC_VI_WORDS for t in tokens):
        return "", preferred_game

    # Tên 1 từ viết thường toàn bộ và không có gợi ý game thì bỏ qua nếu là từ rất phổ thông
    return cleaned.title() if cleaned.islower() else cleaned, preferred_game


def _get_cached_wiki(key: str) -> tuple[bool, Optional[WikiEntity]]:
    entry = _WIKI_CACHE.get(key)
    if not entry:
        return False, None
    ts, ttl, val = entry
    if (time.time() - ts) < ttl:
        return True, val
    _WIKI_CACHE.pop(key, None)
    return False, None


def _set_cached_wiki(key: str, entity: Optional[WikiEntity]) -> None:
    if len(_WIKI_CACHE) >= _CACHE_MAX_SIZE:
        oldest = next(iter(_WIKI_CACHE))
        _WIKI_CACHE.pop(oldest, None)
    ttl = _CACHE_TTL_HIT_SEC if entity is not None else _CACHE_TTL_MISS_SEC
    _WIKI_CACHE[key] = (time.time(), ttl, entity)


async def _fetch_fandom_page(
    session: aiohttp.ClientSession,
    game_key: str,
    title: str,
) -> Optional[WikiEntity]:
    domain, game_title, emoji, color = WIKI_SOURCES[game_key]
    params = {
        "action": "query",
        "titles": title,
        "prop": "revisions|pageimages",
        "rvprop": "content",
        "rvslots": "main",
        "rvsection": "0",
        "piprop": "thumbnail",
        "pithumbsize": "300",
        "redirects": "1",
        "format": "json",
    }
    try:
        async with session.get(
            f"https://{domain}/api.php",
            params=params,
            headers={"User-Agent": "AyakaDiscordBot/1.0"},
            timeout=aiohttp.ClientTimeout(total=6.0),
        ) as resp:
            if resp.status != 200:
                return None
            data = await resp.json()
    except Exception:
        return None

    pages = (data.get("query") or {}).get("pages") or {}
    for pid, page in pages.items():
        if str(pid) == "-1" or page.get("missing") is not None:
            return None
        resolved_title = str(page.get("title") or title)
        if "/" in resolved_title or "disambiguation" in resolved_title.lower():
            return None
        revs = page.get("revisions") or []
        wikitext = (((revs[0].get("slots") or {}).get("main") or {}).get("*") or "") if revs else ""
        fields, summary = parse_fandom_section0(wikitext)
        if not fields and not summary:
            return None
        # Bỏ qua trang không có dữ liệu nhân vật/lore rõ ràng
        if not summary and not any(k in fields for k in ("element", "combatType", "attribute", "weapon", "path", "region", "faction")):
            return None
        thumb = str(((page.get("thumbnail") or {}).get("source")) or "")
        page_url = f"https://{domain}/wiki/{quote(resolved_title.replace(' ', '_'))}"
        return WikiEntity(
            game_key=game_key,
            game_title=game_title,
            emoji=emoji,
            color=color,
            title=resolved_title,
            summary=summary,
            fields=fields,
            thumbnail=thumb,
            page_url=page_url,
        )
    return None


async def _search_fandom_title(
    session: aiohttp.ClientSession,
    game_key: str,
    query: str,
) -> Optional[str]:
    domain = WIKI_SOURCES[game_key][0]
    params = {
        "action": "query",
        "list": "search",
        "srsearch": query,
        "srlimit": "3",
        "format": "json",
    }
    try:
        async with session.get(
            f"https://{domain}/api.php",
            params=params,
            headers={"User-Agent": "AyakaDiscordBot/1.0"},
            timeout=aiohttp.ClientTimeout(total=5.0),
        ) as resp:
            if resp.status != 200:
                return None
            data = await resp.json()
    except Exception:
        return None

    for hit in ((data.get("query") or {}).get("search") or []):
        title = str(hit.get("title") or "").strip()
        if not title or "/" in title or "disambiguation" in title.lower():
            continue
        return title
    return None


async def fetch_hoyo_wiki_entity(
    query: str,
    preferred_game: Optional[str] = None,
) -> Optional[WikiEntity]:
    """Tra cứu trực tiếp nhân vật/chủ thể mới từ Fandom Wiki GI/HSR/ZZZ (có cache 6 giờ)."""
    clean_q = (query or "").strip()
    if not clean_q:
        return None

    cache_key = f"{preferred_game or 'any'}:{strip_accents(clean_q)}"
    hit, cached = _get_cached_wiki(cache_key)
    if hit:
        return cached

    order = [preferred_game] + [k for k in ("genshin", "hsr", "zzz") if k != preferred_game] if preferred_game in WIKI_SOURCES else ["genshin", "hsr", "zzz"]

    async with aiohttp.ClientSession() as session:
        # 1) Direct title lookup (nhanh nhất, tự theo redirect vd: Tsaritsa -> Anastasya)
        for game_key in order:
            entity = await _fetch_fandom_page(session, game_key, clean_q)
            if entity:
                _set_cached_wiki(cache_key, entity)
                return entity

        # 2) Fallback search 1 lần trên game ưu tiên (hoặc Genshin nếu chưa rõ)
        search_games = [preferred_game] if preferred_game in WIKI_SOURCES else ["genshin", "hsr", "zzz"]
        for game_key in search_games[:2]:
            hit_title = await _search_fandom_title(session, game_key, clean_q)
            if hit_title and strip_accents(hit_title) != strip_accents(clean_q):
                entity = await _fetch_fandom_page(session, game_key, hit_title)
                if entity:
                    _set_cached_wiki(cache_key, entity)
                    return entity

    _set_cached_wiki(cache_key, None)
    return None


def format_wiki_entity_fact(entity: WikiEntity) -> str:
    """Chuyển dữ liệu Wiki thành block fact xác thực đưa vào Groq (chống bịa)."""
    lines = [f"[WIKI {entity.game_title.upper()} — {entity.title}]"]
    label_map = (
        ("realname", "Tên thật"),
        ("quality", "Độ hiếm"),
        ("rarity", "Độ hiếm"),
        ("element", "Nguyên tố"),
        ("combatType", "Thuộc tính"),
        ("attribute", "Thuộc tính"),
        ("weapon", "Vũ khí"),
        ("path", "Vận mệnh"),
        ("specialty", "Vai trò"),
        ("region", "Khu vực"),
        ("faction", "Phe phái"),
        ("affiliation", "Tổ chức"),
        ("constellation", "Cung mệnh"),
    )
    for k, label in label_map:
        if entity.fields.get(k):
            lines.append(f"- {label}: {entity.fields[k]}")
    if entity.summary:
        lines.append(f"- Tóm tắt: {entity.summary}")
    lines.append("Hãy dùng đúng thông tin xác thực trên để trả lời tự nhiên bằng tiếng Việt, đúng vai Kamisato Ayaka!")
    return "\n".join(lines)


def build_wiki_entity_embed(entity: WikiEntity) -> discord.Embed:
    """Dựng Embed thẻ thông tin Wiki kèm ảnh chính thức."""
    desc = entity.summary or f"Thông tin trực tiếp từ {entity.game_title} Wiki."
    embed = discord.Embed(
        title=f"{entity.emoji} {entity.title} ({entity.game_title})",
        description=f"{desc}\n\n🔗 [Xem trang Wiki đầy đủ]({entity.page_url})",
        color=entity.color,
    )
    display_pairs = (
        ("quality", "⭐ Độ hiếm"),
        ("rarity", "⭐ Độ hiếm"),
        ("element", "✨ Nguyên tố"),
        ("combatType", "✨ Thuộc tính"),
        ("weapon", "⚔️ Vũ khí"),
        ("path", "🛤️ Vận mệnh"),
        ("region", "🏛️ Khu vực"),
        ("faction", "🏛️ Phe phái"),
        ("affiliation", "🏰 Tổ chức"),
    )
    seen_labels: set[str] = set()
    for key, label in display_pairs:
        val = entity.fields.get(key)
        if val and label not in seen_labels:
            seen_labels.add(label)
            if key in ("quality", "rarity") and val.isdigit():
                val = f"{val}★"
            embed.add_field(name=label, value=f"**{val}**", inline=True)

    if entity.thumbnail:
        embed.set_thumbnail(url=entity.thumbnail)
    embed.set_footer(text=f"Dữ liệu trực tiếp từ {WIKI_SOURCES[entity.game_key][0]} • Cache 6 giờ")
    return embed
