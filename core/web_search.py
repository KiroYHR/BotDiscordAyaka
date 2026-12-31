"""Tra cứu Internet gọn nhẹ (DuckDuckGo Instant Answer + Wikipedia API) — 0 dependency nặng."""

import logging
import re
import time
from typing import Optional
from urllib.parse import quote

import aiohttp

from core.guardrails import has_phrase, strip_accents

logger = logging.getLogger("AyakaWebSearch")

_CACHE_TTL_SEC = 900.0  # 15 phút
_CACHE_MAX_ITEMS = 64
_SEARCH_CACHE: dict[str, tuple[float, list[dict[str, str]]]] = {}

_TRIGGER_PREFIX_RE = re.compile(
    r"^\s*(?:(?:ayaka(?:\s*(?:ơi|oi))?|cậu|bạn|em)[,\s]+)*"
    r"(?:hãy\s+)?"
    r"(?:tìm\s+giúp\s+(?:tớ|mình|tôi|tui|anh|em|chị)|"
    r"tìm\s+trên\s+(?:mạng|web|google)|"
    r"tìm\s+kiếm\s+(?:giúp\s+(?:tớ|mình|tôi|tui)\s+)?|"
    r"tra\s+cứu\s+(?:giúp\s+(?:tớ|mình|tôi|tui)\s+)?|"
    r"search\s+(?:for\s+)?|"
    r"wiki\s+)"
    r"(.+)$",
    flags=re.IGNORECASE,
)
_TIN_MOI_RE = re.compile(
    r"(?:tin\s+mới(?:\s+nhất)?\s+về|công\s+thức\s+(?:chế\s+tạo\s+)?(.+?)\s+(?:trong\s+)?minecraft|cách\s+làm\s+(.+?)\s+trong\s+minecraft)",
    flags=re.IGNORECASE,
)
_TRAILING_CLEAN_RE = re.compile(
    r"\s+(?:giúp\s+(?:tớ|mình|tôi|tui)|trên\s+(?:mạng|web|google)|nhé|nha|nhe|ạ|với|đi|nhỉ)\s*[?!.]*$",
    flags=re.IGNORECASE,
)
_SKIP_KWS = (
    "nhac", "bai hat", "playlist", "giftcode", "code game", "thoi tiet",
    "nhac hen", "bao thuc", "diem danh", "daily", "monthly", "gacha",
    "trinho", "tri nho", "kenh", "online",
)
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def reset_web_search_cache() -> None:
    _SEARCH_CACHE.clear()


def _clean_snippet(raw: str, max_len: int = 240) -> str:
    txt = _HTML_TAG_RE.sub("", str(raw or ""))
    txt = " ".join(txt.split()).strip()
    if len(txt) > max_len:
        return txt[: max_len - 1].rstrip() + "…"
    return txt


def detect_web_search_query(text: str) -> Optional[str]:
    """Nhận diện câu hỏi cần tra cứu web nhanh (chỉ khi user có ý định rõ ràng)."""
    raw = (text or "").strip()
    if not raw or len(raw) < 5:
        return None
    norm = strip_accents(raw)
    if any(has_phrase(norm, kw) for kw in _SKIP_KWS):
        return None

    q = ""
    m = _TRIGGER_PREFIX_RE.match(raw)
    if m:
        q = m.group(1).strip()
    else:
        m2 = _TIN_MOI_RE.search(raw)
        if m2:
            if m2.group(1):
                q = f"minecraft {m2.group(1).strip()} crafting recipe"
            elif m2.group(2):
                q = f"minecraft {m2.group(2).strip()}"
            else:
                tail = raw[m2.end():].strip()
                q = tail
    if not q:
        return None

    for _ in range(3):
        prev = q
        q = _TRAILING_CLEAN_RE.sub("", q).strip(" ?!.,:")
        if q == prev:
            break
    q = q.strip(" ?!.,:")
    return q[:140] if len(q) >= 2 else None


async def _fetch_ddg_instant(session: aiohttp.ClientSession, query: str) -> list[dict[str, str]]:
    url = f"https://api.duckduckgo.com/?q={quote(query)}&format=json&no_html=1&skip_disambig=1"
    results: list[dict[str, str]] = []
    try:
        async with session.get(url, headers={"User-Agent": "AyakaDiscordBot/1.0"}) as resp:
            if resp.status != 200:
                return []
            data = await resp.json(content_type=None)
    except Exception as err:
        logger.debug(f"DuckDuckGo Instant lỗi ({query}): {err}")
        return []

    abstract = _clean_snippet(data.get("AbstractText") or "")
    if abstract:
        results.append({
            "title": str(data.get("Heading") or query).strip(),
            "snippet": abstract,
            "url": str(data.get("AbstractURL") or "").strip(),
            "source": "DuckDuckGo",
        })

    for topic in (data.get("RelatedTopics") or [])[:4]:
        if not isinstance(topic, dict):
            continue
        txt = _clean_snippet(topic.get("Text") or "")
        if not txt:
            continue
        results.append({
            "title": txt.split(" - ", 1)[0][:80],
            "snippet": txt,
            "url": str(topic.get("FirstURL") or "").strip(),
            "source": "DuckDuckGo",
        })
    return results


async def _fetch_wikipedia_snippets(
    session: aiohttp.ClientSession,
    query: str,
    lang: str = "vi",
    limit: int = 2,
) -> list[dict[str, str]]:
    api_url = (
        f"https://{lang}.wikipedia.org/w/api.php"
        f"?action=query&list=search&srsearch={quote(query)}&srlimit={int(limit)}&format=json"
    )
    results: list[dict[str, str]] = []
    try:
        async with session.get(api_url, headers={"User-Agent": "AyakaDiscordBot/1.0"}) as resp:
            if resp.status != 200:
                return []
            data = await resp.json(content_type=None)
    except Exception as err:
        logger.debug(f"Wikipedia ({lang}) lỗi ({query}): {err}")
        return []

    for item in ((data.get("query") or {}).get("search") or [])[:limit]:
        title = str(item.get("title") or "").strip()
        snippet = _clean_snippet(item.get("snippet") or "")
        if not title or not snippet:
            continue
        page_url = f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
        results.append({
            "title": title,
            "snippet": snippet,
            "url": page_url,
            "source": f"Wikipedia ({lang.upper()})",
        })
    return results


async def web_search_snippets(query: str, limit: int = 3, timeout_sec: float = 5.0) -> list[dict[str, str]]:
    """Tra cứu web gọn nhẹ (DuckDuckGo Instant Answer + Wikipedia VI/EN) có cache RAM 15 phút."""
    clean_q = " ".join(str(query or "").strip().split())
    if not clean_q:
        return []

    cache_key = clean_q.lower()
    now = time.time()
    cached = _SEARCH_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _CACHE_TTL_SEC:
        return list(cached[1][:limit])

    collected: list[dict[str, str]] = []
    seen_titles: set[str] = set()
    timeout = aiohttp.ClientTimeout(total=timeout_sec)

    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            ddg_items = await _fetch_ddg_instant(session, clean_q)
            vi_items = await _fetch_wikipedia_snippets(session, clean_q, lang="vi", limit=2)
            for item in (*ddg_items, *vi_items):
                tkey = item["title"].lower()
                if tkey in seen_titles:
                    continue
                seen_titles.add(tkey)
                collected.append(item)
                if len(collected) >= limit:
                    break
            if not collected:
                en_items = await _fetch_wikipedia_snippets(session, clean_q, lang="en", limit=2)
                for item in en_items:
                    tkey = item["title"].lower()
                    if tkey in seen_titles:
                        continue
                    seen_titles.add(tkey)
                    collected.append(item)
                    if len(collected) >= limit:
                        break
    except Exception as err:
        logger.debug(f"Lỗi tra cứu web ({clean_q}): {err}")

    if collected:
        if len(_SEARCH_CACHE) >= _CACHE_MAX_ITEMS:
            oldest = next(iter(_SEARCH_CACHE))
            _SEARCH_CACHE.pop(oldest, None)
        _SEARCH_CACHE[cache_key] = (now, list(collected))
    return collected[:limit]


def format_web_search_fact(query: str, results: list[dict[str, str]]) -> str:
    if not results:
        return ""
    lines = [f"[KẾT QUẢ TRA CỨU NHANH CHO '{query}']:"]
    for idx, item in enumerate(results, start=1):
        lines.append(f"{idx}. **{item['title']}** ({item['source']}): {item['snippet']}")
    lines.append("Hãy tóm tắt ngắn gọn, dễ hiểu bằng tiếng Việt dựa trên thông tin trên và không bịa thêm.")
    return "\n".join(lines)
