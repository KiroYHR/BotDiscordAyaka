"""Client WebSocket siêu nhẹ giao tiếp với AIRI Desktop Server Channel (ws://127.0.0.1:6121/ws).

Tuân thủ giao thức @proj-airi/server-sdk:
1. Nếu có token: gửi `module:authenticate` và đợi `module:authenticated` (`authenticated: true`).
2. Gửi `module:announce` khai báo `name` và `possibleEvents`.
3. Gửi event `input:text`, `context:update`, hoặc `spark:notify`.
Không cần thêm thư viện ngoài (dùng trực tiếp `aiohttp`).
"""

import asyncio
import json
import logging
import os
from typing import Any, Optional

import aiohttp

logger = logging.getLogger("AyakaAIRIWS")

DEFAULT_WS_URL = "ws://127.0.0.1:6121/ws"
DEFAULT_EVENTS = ["input:text", "context:update", "spark:notify"]


def _resolve_ws_settings(ws_url: Optional[str], token: Optional[str]) -> tuple[str, str]:
    url = (ws_url if ws_url is not None else os.getenv("AIRI_WS_URL", DEFAULT_WS_URL)).strip() or DEFAULT_WS_URL
    tok = (token if token is not None else os.getenv("AIRI_WS_TOKEN", "")).strip()
    return url, tok


def _unwrap_event(payload: Any) -> dict[str, Any]:
    """Giải gói SuperJSON của AIRI Desktop v0.16.2 (`{"json": {...}, "meta": ...}`) hoặc JSON thuần."""
    if not isinstance(payload, dict):
        return {}
    inner = payload.get("json")
    if isinstance(inner, dict) and isinstance(inner.get("type"), str):
        return inner
    return payload


async def _send_airi_event(
    event_type: str,
    event_data: dict[str, Any],
    ws_url: Optional[str] = None,
    token: Optional[str] = None,
    client_name: str = "ayaka-companion",
    timeout: float = 4.0,
) -> bool:
    url, tok = _resolve_ws_settings(ws_url, token)
    try:
        client_timeout = aiohttp.ClientTimeout(total=timeout)
        async with aiohttp.ClientSession(timeout=client_timeout) as session:
            async with session.ws_connect(url, heartbeat=15.0) as ws:
                await ws.send_json({"type": "module:authenticate", "data": {"token": tok}})
                auth_ok = False
                deadline = asyncio.get_running_loop().time() + min(3.0, timeout)
                while asyncio.get_running_loop().time() < deadline:
                    rem = max(0.1, deadline - asyncio.get_running_loop().time())
                    try:
                        msg = await ws.receive(timeout=rem)
                    except asyncio.TimeoutError:
                        break
                    if msg.type == aiohttp.WSMsgType.TEXT:
                        try:
                            raw_payload = json.loads(msg.data)
                        except ValueError:
                            continue
                        payload = _unwrap_event(raw_payload)
                        ev_type = payload.get("type")
                        if ev_type == "module:authenticated":
                            auth_ok = bool((payload.get("data") or {}).get("authenticated"))
                            break
                        if ev_type == "error":
                            err_msg = str((payload.get("data") or {}).get("message") or "")
                            if "invalid token" in err_msg.lower() or "not authenticated" in err_msg.lower():
                                logger.warning(
                                    "AIRI Desktop WS từ chối xác thực (%s). Mở Cài Đặt -> Kết nối (Connection), copy Auth Token vào AIRI_WS_TOKEN.",
                                    err_msg,
                                )
                                return False
                    elif msg.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                        break
                if not auth_ok:
                    logger.warning("AIRI Server Channel từ chối xác thực (kiểm tra AIRI_WS_TOKEN).")
                    return False

                await ws.send_json(
                    {
                        "type": "module:announce",
                        "data": {"name": client_name, "possibleEvents": DEFAULT_EVENTS},
                    }
                )
                await ws.send_json({"type": event_type, "data": event_data})
                await asyncio.sleep(0.05)
                return True
    except Exception as exc:
        logger.debug(f"Không gửi được event {event_type} tới AIRI WS ({url}): {exc}")
        return False


async def send_input_text(
    text: str,
    ws_url: Optional[str] = None,
    token: Optional[str] = None,
    client_name: str = "ayaka-companion",
    timeout: float = 4.0,
) -> bool:
    """Đẩy 1 đoạn văn bản thẳng vào khung chat AIRI Desktop để Ayaka 3D nhép miệng & đọc giọng Nhật."""
    clean = (text or "").strip()
    if not clean:
        return False
    return await _send_airi_event(
        "input:text",
        {"text": clean},
        ws_url=ws_url,
        token=token,
        client_name=client_name,
        timeout=timeout,
    )


async def send_context_update(
    context_id: str,
    text: str,
    ws_url: Optional[str] = None,
    token: Optional[str] = None,
    client_name: str = "ayaka-companion",
    timeout: float = 4.0,
) -> bool:
    """Cập nhật ngữ cảnh môi trường (vd: màn hình game / trạng thái) cho bộ điều phối của AIRI."""
    clean = (text or "").strip()
    if not clean:
        return False
    return await _send_airi_event(
        "context:update",
        {"contextId": context_id, "text": clean, "strategy": "replace-self"},
        ws_url=ws_url,
        token=token,
        client_name=client_name,
        timeout=timeout,
    )


async def send_spark_notify(
    headline: str,
    note: str = "",
    ws_url: Optional[str] = None,
    token: Optional[str] = None,
    client_name: str = "ayaka-companion",
    timeout: float = 4.0,
) -> bool:
    """Gửi thông báo chủ động (nhắc uống nước / nghỉ mắt / Nhựa) tới phiên chat AIRI."""
    clean_head = (headline or "").strip()
    if not clean_head:
        return False
    return await _send_airi_event(
        "spark:notify",
        {"headline": clean_head, "note": (note or "").strip()},
        ws_url=ws_url,
        token=token,
        client_name=client_name,
        timeout=timeout,
    )
