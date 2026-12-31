"""Hệ thống Role tinh gọn cho Phòng Trà Inazuma + Thành tựu Max Lv.10 + Đổi Danh Hiệu + Khóa Kênh & Kênh Thoại."""

import logging
import re
from typing import Any, Optional

import discord
from discord.ext import commands

from core.guardrails import check_safety_and_scope, strip_accents
from data.database import db_manager
from data.shop_items import LEVEL_ACHIEVEMENTS, MAX_LEVEL, TITLE_CHANGE_PRICE, get_level_achievement

logger = logging.getLogger("AyakaRoles")

STAFF_ROLES: dict[str, dict[str, Any]] = {
    "staff_owner": {
        "name": "👑 Chủ Phòng Trà",
        "color": 0xF2C666,
        "hoist": True,
        "admin": True,
    },
    "staff_manager": {
        "name": "🍵 Quản Lý Phòng Trà",
        "color": 0x8ACBEB,
        "hoist": True,
        "admin": False,
    },
}

GAME_SELF_ROLES: dict[str, dict[str, Any]] = {
    "game_genshin": {
        "name": "Nhà Lữ Hành",
        "emoji": "🌍",
        "color": 0,
        "giftcode_key": "genshin",
        "label": "Nhà Lữ Hành",
    },
    "game_hkrpg": {
        "name": "Nhà Khai Phá",
        "emoji": "🚂",
        "color": 0,
        "giftcode_key": "hkrpg",
        "label": "Nhà Khai Phá",
    },
    "game_nap": {
        "name": "Người Kết Nối",
        "emoji": "📼",
        "color": 0,
        "giftcode_key": "nap",
        "label": "Người Kết Nối",
    },
    "game_minecraft": {
        "name": "Minecraft",
        "emoji": "⛏️",
        "color": 0,
        "giftcode_key": "",
        "label": "Minecraft",
    },
}

CLONE_ROLE: dict[str, Any] = {
    "key": "misc_clone",
    "name": "🎭 Clone",
    "color": 0,
    "role_type": "clone",
}

LEVEL_ROLE_TIERS: tuple[dict[str, Any], ...] = LEVEL_ACHIEVEMENTS

LEGACY_LEVEL_ROLE_NAMES: tuple[str, ...] = (
    "👑 Bạch Hạc Sương Hoa",
    "🌸 Khách Quý Yashiro",
    "⚔️ Hiệp Sĩ Inazuma",
    "🌱 Tân Lữ Khách",
)
LEGACY_VOICE_REPLACE_NAMES: tuple[str, ...] = ("🌍 Phòng HoYoverse",)
LEGACY_VOICE_OPTIONAL_CLEAN_NAMES: tuple[str, ...] = ("➕ Tạo Phòng Thoại", "🔇 Treo Máy (AFK)")
GAME_VOICE_ROOM_MAP: dict[str, str] = {
    "game_genshin": "🌍 Genshin Impact",
    "game_hkrpg": "🚂 Honkai: Star Rail",
    "game_nap": "📼 Zenless Zone Zero",
    "game_minecraft": "⛏️ Minecraft",
}
_ACH_ICONS: tuple[str, ...] = ("🌱", "⚔️", "🌸", "👑", "✨")
_KNOWN_ACH_TITLES: tuple[str, ...] = tuple(
    " ".join(str(t["name"]).split()[1:]).strip().lower()
    for t in LEVEL_ACHIEVEMENTS
    if len(str(t["name"]).split()) > 1
)


def strip_achievement_nick_prefix(raw_name: str) -> str:
    """Bỏ icon thành tựu đầu tên và phần ' • <thành tựu>' cuối tên để gắn lại không bị trùng."""
    text = " ".join(str(raw_name or "").replace("\ufe0f", "").split()).strip()
    changed = True
    while changed and text:
        changed = False
        for icon in _ACH_ICONS:
            clean_icon = icon.replace("\ufe0f", "")
            if text.startswith(clean_icon):
                text = text[len(clean_icon):].strip()
                changed = True
    if " • " in text:
        left, right = text.rsplit(" • ", 1)
        if right.strip().lower() in _KNOWN_ACH_TITLES:
            text = left.strip()
    return text.strip()


def format_member_achievement_nick(
    base_name: str,
    level: int,
    custom_title: str = "",
    style: str = "icon",
) -> Optional[str]:
    """Tạo biệt danh Discord (tối đa 32 ký tự) kèm icon/danh hiệu thành tựu ngay kế bên tên."""
    ach = get_level_achievement(level)
    custom = " ".join(str(custom_title or "").strip().split())
    if ach is None and not custom:
        return None
    if ach is not None:
        parts = str(ach["name"]).split(" ", 1)
        icon = parts[0]
        ach_title = parts[1].strip() if len(parts) > 1 else ""
    else:
        icon = "✨"
        ach_title = ""

    clean_base = strip_achievement_nick_prefix(base_name) or "Nhà Lữ Hành"
    title_text = custom or ach_title

    if (style or "icon").strip().lower() == "full" and title_text:
        full_with_icon = f"{icon} {clean_base} • {title_text}"
        if len(full_with_icon) <= 32:
            return full_with_icon
        full_no_icon = f"{clean_base} • {title_text}"
        if len(full_no_icon) <= 32:
            return full_no_icon

    nick_icon = f"{icon} {clean_base}"
    return nick_icon[:32].strip()


async def sync_member_achievement_nick(
    member: Any,
    level: int,
    custom_title: str = "",
    style: str = "icon",
    db: Any = None,
    force: bool = False,
) -> tuple[bool, str]:
    """Tự động gắn icon/danh hiệu thành tựu vào biệt danh Discord của thành viên (tôn trọng giới hạn Discord)."""
    guild = getattr(member, "guild", None)
    if guild is None:
        return False, "no_guild"

    active_db = db if db is not None else db_manager
    if not force and hasattr(active_db, "get_user_profile"):
        prof = await active_db.get_user_profile(str(getattr(member, "id", "")))
        if prof is not None and int(prof.get("nick_badge_enabled", 1)) == 0:
            return False, "disabled"
        if not custom_title and prof is not None:
            custom_title = str(prof.get("custom_title") or "")

    base = str(getattr(member, "nick", None) or getattr(member, "display_name", None) or getattr(member, "name", ""))
    desired = format_member_achievement_nick(base, level, custom_title=custom_title, style=style)
    if not desired:
        return False, "no_achievement"

    if getattr(member, "id", None) == getattr(guild, "owner_id", None):
        return False, f"owner:{desired}"

    me = getattr(guild, "me", None)
    perms = getattr(me, "guild_permissions", None) if me is not None else None
    if not getattr(perms, "manage_nicknames", False):
        return False, "missing_perm"

    bot_top = getattr(me, "top_role", None)
    mem_top = getattr(member, "top_role", None)
    if mem_top is not None and bot_top is not None:
        if int(getattr(mem_top, "position", 0) or 0) >= int(getattr(bot_top, "position", 0) or 0):
            return False, f"hierarchy:{desired}"

    if str(getattr(member, "nick", "") or "") == desired:
        return True, "unchanged"

    try:
        await member.edit(nick=desired, reason=f"Ayaka: gắn huy hiệu thành tựu Lv.{level}")
        return True, desired
    except Exception as exc:
        logger.warning(f"Không đổi được nickname cho {getattr(member, 'name', member)}: {exc}")
        return False, f"error:{str(exc)[:80]}"

GIFTCODE_TO_ROLE_KEY: dict[str, str] = {
    meta["giftcode_key"]: key
    for key, meta in GAME_SELF_ROLES.items()
    if meta.get("giftcode_key")
}

VOICE_CATEGORIES_LAYOUT: tuple[dict[str, Any], ...] = (
    {
        "category": "🎧 KHU VỰC THOẠI & NHẠC",
        "channels": (
            {"name": "🎵 Phòng Nghe Nhạc", "is_hub": False, "user_limit": 0},
            {"name": "🍵 Sảnh Trà Trò Chuyện", "is_hub": False, "user_limit": 0},
        ),
    },
    {
        "category": "🎮 PHÒNG CHƠI GAME",
        "channels": (
            {"name": "🌍 Genshin Impact", "is_hub": False, "user_limit": 0},
            {"name": "🚂 Honkai: Star Rail", "is_hub": False, "user_limit": 0},
            {"name": "📼 Zenless Zone Zero", "is_hub": False, "user_limit": 0},
            {"name": "⛏️ Minecraft", "is_hub": False, "user_limit": 0},
        ),
    },
)

_FORBIDDEN_TITLE_TOKENS = (
    "chu phong tra",
    "quan ly phong tra",
    "administrator",
    "admin",
    "moderator",
    "mod",
    "owner",
    "kamisato ayaka",
    "everyone",
    "here",
)
_HEX_COLOR_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


def validate_custom_title(raw_title: str) -> tuple[bool, str]:
    """Kiểm tra tính hợp lệ & an toàn của tên Danh Hiệu người dùng muốn đặt."""
    clean = " ".join((raw_title or "").strip().split())
    if len(clean) < 2 or len(clean) > 32:
        return False, "Danh hiệu phải dài từ **2 đến 32 ký tự** cậu nhé!"

    norm = strip_accents(clean)
    for token in _FORBIDDEN_TITLE_TOKENS:
        if norm == token or f" {token} " in f" {norm} ":
            return False, f"Danh hiệu không được chứa từ khóa mạo danh quản trị (**{token}**)."

    block = check_safety_and_scope(clean)
    if block is not None:
        return False, "Danh hiệu chứa nội dung không phù hợp với quy tắc Phòng Trà, cậu chọn tên khác nhẹ nhàng hơn nhé! 🌸"

    return True, clean


def check_bot_role_permission(
    guild: Any,
    target_role: Optional[Any] = None,
) -> tuple[bool, str]:
    """Kiểm tra bot có quyền Manage Roles và vị trí Role cao hơn target_role hay không."""
    me = getattr(guild, "me", None)
    if me is None:
        return False, "Không xác định được thông tin bot trong máy chủ này."
    perms = getattr(me, "guild_permissions", None)
    if not getattr(perms, "manage_roles", False):
        return (
            False,
            "Ayaka chưa được bật quyền **Manage Roles (Quản lý Vai trò)**. "
            "Hãy vào **Server Settings → Roles → Role của Ayaka** và bật quyền này nhé!",
        )
    if target_role is not None:
        top_role = getattr(me, "top_role", None)
        bot_pos = int(getattr(top_role, "position", 0) or 0)
        target_pos = int(getattr(target_role, "position", 0) or 0)
        if target_pos >= bot_pos:
            return (
                False,
                f"Role **{getattr(target_role, 'name', 'mục tiêu')}** đang nằm **cao hơn hoặc ngang** Role của Ayaka. "
                "Hãy vào **Server Settings → Roles** kéo Role của Ayaka lên trên Role đó nhé!",
            )
    return True, ""


def resolve_guild_role(
    guild: Any,
    role_key: str,
    fallback_name: str,
    saved_map: dict[str, dict[str, str]],
) -> Optional[Any]:
    """Tìm Role theo role_id đã lưu trong DB, fallback khớp tên (không phân biệt hoa thường)."""
    entry = saved_map.get(role_key)
    if entry and str(entry.get("role_id") or "").isdigit() and callable(getattr(guild, "get_role", None)):
        found = guild.get_role(int(entry["role_id"]))
        if found is not None:
            return found

    target_low = (fallback_name or "").strip().lower()
    if target_low:
        for role in getattr(guild, "roles", None) or []:
            if str(getattr(role, "name", "") or "").strip().lower() == target_low:
                return role
    return None


def pick_level_tier_for_level(level: int) -> Optional[dict[str, Any]]:
    """Trả về mốc thành tựu cao nhất đạt được theo Level (Lv.2 / 5 / 8 / 10)."""
    return get_level_achievement(level)


def _group_specs(group: str) -> list[dict[str, Any]]:
    """Trả danh sách đặc tả Role từ CAO → THẤP (không bao gồm vị trí bot)."""
    g = (group or "all").strip().lower()
    specs: list[dict[str, Any]] = []
    if g in ("all", "staff"):
        for key, meta in STAFF_ROLES.items():
            specs.append({
                "key": key,
                "type": "staff",
                "name": str(meta["name"]),
                "color": int(meta["color"]),
                "hoist": bool(meta.get("hoist", True)),
                "mentionable": False,
                "admin": bool(meta.get("admin", False)),
            })
    if g in ("all", "game"):
        for key, meta in GAME_SELF_ROLES.items():
            specs.append({
                "key": key,
                "type": "game",
                "name": str(meta["name"]),
                "color": int(meta["color"]),
                "hoist": False,
                "mentionable": True,
                "admin": False,
            })
    if g in ("all", "clone"):
        specs.append({
            "key": str(CLONE_ROLE["key"]),
            "type": "clone",
            "name": str(CLONE_ROLE["name"]),
            "color": int(CLONE_ROLE["color"]),
            "hoist": False,
            "mentionable": False,
            "admin": False,
        })
    return specs


def _build_staff_permissions(is_admin: bool) -> discord.Permissions:
    if is_admin:
        return discord.Permissions(administrator=True)
    return discord.Permissions(
        manage_messages=True,
        manage_channels=True,
        manage_roles=True,
        view_audit_log=True,
        manage_events=True,
        create_events=True,
        kick_members=True,
        moderate_members=True,
        manage_nicknames=True,
        create_instant_invite=True,
        manage_threads=True,
        mention_everyone=True,
        send_messages=True,
        embed_links=True,
        attach_files=True,
        add_reactions=True,
        read_message_history=True,
        mute_members=True,
        deafen_members=True,
        move_members=True,
        priority_speaker=True,
        connect=True,
        speak=True,
        stream=True,
    )


def _build_everyone_permissions() -> discord.Permissions:
    """Bộ quyền nền an toàn cho @everyone (giữ chat/voice/emoji bình thường, tắt spam/quản trị)."""
    return discord.Permissions(
        view_channel=True,
        create_instant_invite=True,
        change_nickname=True,
        send_messages=True,
        send_messages_in_threads=True,
        embed_links=True,
        attach_files=True,
        add_reactions=True,
        use_external_emojis=True,
        use_external_stickers=True,
        read_message_history=True,
        use_application_commands=True,
        send_polls=True,
        connect=True,
        speak=True,
        stream=True,
        use_voice_activation=True,
        use_soundboard=True,
        use_external_sounds=True,
    )


async def apply_role_permissions_matrix(
    guild: Any,
    db: Any = None,
) -> tuple[list[str], list[str]]:
    """Tự động áp bộ phân quyền chuẩn cho @everyone, Quản Lý Phòng Trà, 4 Role Game & Clone."""
    ok, perm_msg = check_bot_role_permission(guild)
    if not ok:
        return [], [perm_msg]

    active_db = db if db is not None else db_manager
    saved_map = await active_db.get_guild_roles(str(guild.id)) if hasattr(active_db, "get_guild_roles") else {}
    me = getattr(guild, "me", None)
    can_manage_channels = bool(getattr(getattr(me, "guild_permissions", None), "manage_channels", False))

    applied: list[str] = []
    warnings: list[str] = []

    # 1) @everyone
    default_role = getattr(guild, "default_role", None)
    if default_role is not None:
        try:
            await default_role.edit(
                permissions=_build_everyone_permissions(),
                reason="Ayaka: chuẩn hóa quyền nền an toàn cho @everyone",
            )
            applied.append("🌐 **@everyone:** giữ chat/ảnh/voice bình thường; tắt `@everyone`/`@here`, `TTS`, tạo Thread tự do & toàn bộ quyền quản trị.")
        except Exception as exc:
            warnings.append(f"Không sửa được quyền `@everyone`: {str(exc)[:80]}")

    # 2) Quản Lý Phòng Trà
    mgr_role = resolve_guild_role(guild, "staff_manager", str(STAFF_ROLES["staff_manager"]["name"]), saved_map)
    if mgr_role is not None:
        ok_m, m_err = check_bot_role_permission(guild, mgr_role)
        if ok_m:
            try:
                await mgr_role.edit(
                    permissions=_build_staff_permissions(False),
                    reason="Ayaka: áp quyền điều hành cho Quản Lý Phòng Trà",
                )
                applied.append(
                    f"🍵 **{mgr_role.name}:** bật quản lý tin nhắn/kênh/role/nhật ký/sự kiện, đổi biệt danh, Kick/Timeout & điều phối voice (tắt `Administrator`)."
                )
            except Exception as exc:
                warnings.append(f"Không sửa được quyền **{mgr_role.name}**: {str(exc)[:80]}")
        else:
            warnings.append(f"Role **{mgr_role.name}** đang nằm trên Ayaka — giữ nguyên quyền hiện tại (kéo Ayaka lên trên nếu muốn bot tự cập nhật).")

    # 3) 4 Role Game (quyền nền sạch + mentionable + ưu tiên nhẹ ở phòng thoại game tương ứng)
    voice_by_name = {
        str(getattr(vc, "name", "") or "").strip().lower(): vc
        for vc in (getattr(guild, "voice_channels", None) or [])
    }
    game_updated = 0
    game_vc_perks = 0
    for rkey, meta in GAME_SELF_ROLES.items():
        grole = resolve_guild_role(guild, rkey, str(meta["name"]), saved_map)
        if grole is None:
            continue
        if check_bot_role_permission(guild, grole)[0]:
            try:
                await grole.edit(
                    permissions=discord.Permissions.none(),
                    mentionable=True,
                    reason="Ayaka: Role Game sạch & bật tag nhận Giftcode",
                )
                game_updated += 1
            except Exception as exc:
                warnings.append(f"Không sửa được Role **{grole.name}**: {str(exc)[:80]}")
        if can_manage_channels:
            vc_target_name = GAME_VOICE_ROOM_MAP.get(rkey, "").strip().lower()
            vc_obj = voice_by_name.get(vc_target_name)
            if vc_obj is not None:
                try:
                    await vc_obj.set_permissions(
                        grole,
                        overwrite=discord.PermissionOverwrite(priority_speaker=True, create_instant_invite=True),
                        reason="Ayaka: ưu tiên nhẹ cho thành viên có Role game",
                    )
                    game_vc_perks += 1
                except Exception as exc:
                    warnings.append(f"Không gắn quyền phòng thoại cho **{grole.name}**: {str(exc)[:80]}")
    if game_updated or game_vc_perks:
        applied.append(
            f"🎮 **4 Role Game:** đã chuẩn hóa **{game_updated}** Role (quyền sạch + bật `Mentionable` nhận Giftcode) & gắn ưu tiên `Priority Speaker`/mời vào phòng game tương ứng cho **{game_vc_perks}** phòng thoại."
        )

    # 4) Clone (hạn chế spam, tạo link mời, thread, TTS, file/embed, soundboard — bỏ qua kênh bot_test)
    clone_role = resolve_guild_role(guild, str(CLONE_ROLE["key"]), str(CLONE_ROLE["name"]), saved_map)
    if clone_role is not None:
        if check_bot_role_permission(guild, clone_role)[0]:
            try:
                await clone_role.edit(
                    permissions=discord.Permissions.none(),
                    mentionable=False,
                    reason="Ayaka: giữ quyền gốc Clone sạch",
                )
            except Exception as exc:
                warnings.append(f"Không sửa được Role **{clone_role.name}**: {str(exc)[:80]}")
        if can_manage_channels:
            clone_text_ow = discord.PermissionOverwrite(
                create_instant_invite=False,
                mention_everyone=False,
                create_public_threads=False,
                create_private_threads=False,
                send_tts_messages=False,
                embed_links=False,
                attach_files=False,
            )
            clone_vc_ow = discord.PermissionOverwrite(
                create_instant_invite=False,
                priority_speaker=False,
                use_soundboard=False,
                use_external_sounds=False,
            )
            tc_count = 0
            vc_count = 0
            for ch in list(getattr(guild, "text_channels", None) or []):
                cname = str(getattr(ch, "name", "") or "").lower()
                if "bot_test" in cname or "bot test" in cname:
                    continue
                try:
                    await ch.set_permissions(clone_role, overwrite=clone_text_ow, reason="Ayaka: hạn chế tài khoản phụ Clone")
                    tc_count += 1
                except Exception as exc:
                    warnings.append(f"Không hạn chế Clone ở #{getattr(ch, 'name', '?')}: {str(exc)[:80]}")
            for vc in list(getattr(guild, "voice_channels", None) or []):
                vname = str(getattr(vc, "name", "") or "").lower()
                if "bot test" in vname or "bot_test" in vname:
                    continue
                try:
                    await vc.set_permissions(clone_role, overwrite=clone_vc_ow, reason="Ayaka: hạn chế tài khoản phụ Clone")
                    vc_count += 1
                except Exception as exc:
                    warnings.append(f"Không hạn chế Clone ở phòng thoại {getattr(vc, 'name', '?')}: {str(exc)[:80]}")
            applied.append(
                f"🎭 **{clone_role.name}:** đã siết quyền tài khoản phụ trên **{tc_count}** kênh chat & **{vc_count}** kênh thoại (tắt tạo link mời, `@everyone`, tạo thread, `TTS`, gửi file/embed & soundboard; vẫn chat/nghe bình thường)."
            )

    return applied, warnings


async def arrange_managed_role_positions(
    guild: Any,
    db: Any = None,
) -> tuple[int, Optional[str]]:
    """Tự động xếp thứ tự Role thành viên (4 Game > Clone) ngay dưới Role của Ayaka."""
    ok, perm_msg = check_bot_role_permission(guild)
    if not ok:
        return 0, perm_msg

    active_db = db if db is not None else db_manager
    saved_map = await active_db.get_guild_roles(str(guild.id)) if hasattr(active_db, "get_guild_roles") else {}
    if not saved_map:
        return 0, None

    top_role = getattr(getattr(guild, "me", None), "top_role", None)
    bot_pos = int(getattr(top_role, "position", 0) or 0)

    ordered_roles: list[Any] = []
    seen_ids: set[int] = set()
    for spec in _group_specs("all"):
        if spec["type"] == "staff":
            continue
        rkey = spec["key"]
        if rkey not in saved_map:
            continue
        role = resolve_guild_role(guild, rkey, spec["name"], saved_map)
        if role is None:
            continue
        rid = int(getattr(role, "id", 0) or 0)
        if rid in seen_ids:
            continue
        if int(getattr(role, "position", 0) or 0) >= bot_pos:
            continue
        seen_ids.add(rid)
        ordered_roles.append(role)

    if len(ordered_roles) < 2:
        return 0, None
    edit_fn = getattr(guild, "edit_role_positions", None)
    if not callable(edit_fn):
        return 0, None

    top_slot = bot_pos - 1
    if top_slot < 1:
        return 0, "Role của Ayaka đang nằm quá thấp, chưa đủ khoảng trống bên dưới để sắp xếp."

    positions: dict[Any, int] = {
        role: max(1, top_slot - idx)
        for idx, role in enumerate(ordered_roles)
    }
    try:
        await edit_fn(positions=positions)
        return len(positions), None
    except Exception as exc:
        logger.warning(f"Không thể tự sắp xếp thứ tự Role tại {getattr(guild, 'name', guild)}: {exc}")
        return 0, f"Chưa tự sắp xếp thứ tự Role được: {str(exc)[:100]}"


async def ensure_roles_exist(
    guild: Any,
    group: str = "all",
    db: Any = None,
) -> tuple[dict[str, Any], list[str]]:
    """Tạo mới hoặc tái sử dụng Role trùng tên sẵn có rồi lưu mapping & tự sắp thứ tự."""
    active_db = db if db is not None else db_manager
    ok, perm_msg = check_bot_role_permission(guild)
    if not ok:
        return {}, [perm_msg]

    gid = str(guild.id)
    saved_map = await active_db.get_guild_roles(gid) if hasattr(active_db, "get_guild_roles") else {}
    resolved: dict[str, Any] = {}
    warnings: list[str] = []

    for spec in _group_specs(group):
        rkey = spec["key"]
        rtype = spec["type"]
        rname = spec["name"]
        rcolor = spec["color"]
        role = resolve_guild_role(guild, rkey, rname, saved_map)
        if role is None:
            try:
                kwargs: dict[str, Any] = {
                    "name": rname,
                    "color": discord.Color.default() if rcolor == 0 else discord.Color(rcolor),
                    "hoist": spec["hoist"],
                    "mentionable": spec["mentionable"],
                    "reason": "Ayaka Role Setup (Tinh gọn)",
                }
                if rtype == "staff":
                    kwargs["permissions"] = _build_staff_permissions(spec["admin"])
                role = await guild.create_role(**kwargs)
            except Exception as exc:
                warnings.append(f"Không tạo được Role **{rname}**: {str(exc)[:80]}")
                continue
        else:
            ok_r, r_msg = check_bot_role_permission(guild, role)
            if not ok_r:
                warnings.append(r_msg)

        if hasattr(active_db, "set_guild_role"):
            await active_db.set_guild_role(gid, rkey, str(role.id), rtype)
        resolved[rkey] = role

    if resolved:
        _, sort_err = await arrange_managed_role_positions(guild, db=active_db)
        if sort_err:
            warnings.append(sort_err)

    return resolved, warnings


async def toggle_game_role(
    member: Any,
    role_key: str,
    db: Any = None,
) -> tuple[bool, str]:
    """Bật/tắt 1 trong 4 Role game (Nhà Lữ Hành / Nhà Khai Phá / Người Kết Nối / Minecraft)."""
    meta = GAME_SELF_ROLES.get(role_key)
    if not meta:
        return False, "Không tìm thấy Role game hợp lệ."
    guild = getattr(member, "guild", None)
    if guild is None:
        return False, "Chỉ dùng được trong máy chủ Discord."

    active_db = db if db is not None else db_manager
    saved_map = await active_db.get_guild_roles(str(guild.id), role_type="game") if hasattr(active_db, "get_guild_roles") else {}
    role = resolve_guild_role(guild, role_key, str(meta["name"]), saved_map)
    if role is None:
        return False, f"Server chưa thiết lập Role **{meta['name']}**. Chủ Phòng Trà hãy gõ `!rolesetup game` nhé!"

    ok, err_msg = check_bot_role_permission(guild, role)
    if not ok:
        return False, err_msg

    current_roles = list(getattr(member, "roles", None) or [])
    if role in current_roles or any(getattr(r, "id", None) == getattr(role, "id", None) for r in current_roles):
        await member.remove_roles(role, reason="Ayaka Self-Role (gỡ game)")
        return True, f"Đã gỡ Role {meta['emoji']} **{role.name}** khỏi hồ sơ của cậu."
    await member.add_roles(role, reason="Ayaka Self-Role (nhận game)")
    return True, f"Đã gắn Role {meta['emoji']} **{role.name}** cho cậu rồi nha!"


async def sync_member_level_roles(
    member: Any,
    level: int,
    db: Any = None,
) -> Optional[Any]:
    """Các mốc Level nay chỉ là Thành Tựu trên !rank & Web Dashboard (không tạo/gắn Discord Role thừa)."""
    return None


async def cleanup_legacy_level_roles(
    guild: Any,
    db: Any = None,
) -> tuple[list[str], list[str]]:
    """Xóa sạch 4 Role mốc level cũ thừa khỏi Discord và dọn mapping role_type='level' trong DB."""
    ok, perm_msg = check_bot_role_permission(guild)
    if not ok:
        return [], [perm_msg]

    active_db = db if db is not None else db_manager
    saved_level = (
        await active_db.get_guild_roles(str(guild.id), role_type="level")
        if hasattr(active_db, "get_guild_roles")
        else {}
    )
    legacy_ids = {
        int(entry["role_id"])
        for entry in (saved_level or {}).values()
        if str(entry.get("role_id") or "").isdigit()
    }
    legacy_names_low = {name.strip().lower() for name in LEGACY_LEVEL_ROLE_NAMES}

    matched_roles: list[Any] = []
    seen_ids: set[int] = set()
    for role in list(getattr(guild, "roles", None) or []):
        rid = int(getattr(role, "id", 0) or 0)
        if rid in seen_ids:
            continue
        rname_low = str(getattr(role, "name", "") or "").strip().lower()
        if rid in legacy_ids or rname_low in legacy_names_low:
            seen_ids.add(rid)
            matched_roles.append(role)

    deleted: list[str] = []
    errors: list[str] = []
    for role in matched_roles:
        rname = str(getattr(role, "name", "Role cũ"))
        ok_r, r_msg = check_bot_role_permission(guild, role)
        if not ok_r:
            errors.append(r_msg)
            continue
        try:
            await role.delete(reason="Ayaka: bỏ 4 Role mốc level thừa, chuyển sang Thành Tựu trên !rank/Web")
            deleted.append(rname)
        except Exception as exc:
            errors.append(f"Không xóa được Role **{rname}**: {str(exc)[:80]}")

    if hasattr(active_db, "clear_guild_roles"):
        await active_db.clear_guild_roles(str(guild.id), role_type="level")

    return deleted, errors


async def resolve_giftcode_ping_role(
    guild: Any,
    game_key: str,
    db: Any = None,
) -> Optional[Any]:
    """Tìm Role game tương ứng (Nhà Lữ Hành / Nhà Khai Phá / Người Kết Nối) để tag khi có Giftcode mới."""
    role_key = GIFTCODE_TO_ROLE_KEY.get((game_key or "").strip().lower())
    if not role_key or guild is None:
        return None
    active_db = db if db is not None else db_manager
    saved_map: dict[str, dict[str, str]] = {}
    if active_db and hasattr(active_db, "get_guild_roles"):
        saved_map = await active_db.get_guild_roles(str(guild.id), role_type="game")
    if not saved_map:
        return None
    meta = GAME_SELF_ROLES[role_key]
    return resolve_guild_role(guild, role_key, str(meta["name"]), saved_map)


async def configure_readonly_announcement_channels(
    guild: Any,
    db: Any = None,
) -> tuple[list[str], list[str]]:
    """Khóa kênh #bản-tin-hiệp-hội-yashiro và #code-game chỉ bot nhắn tin được."""
    from cogs.server_cog import find_giftcode_channel
    from cogs.sys_cog import find_news_channel

    me = getattr(guild, "me", None)
    perms = getattr(me, "guild_permissions", None) if me is not None else None
    if not (getattr(perms, "manage_channels", False) and getattr(perms, "manage_roles", False)):
        return [], ["Ayaka cần đủ cả 2 quyền **Manage Channels** và **Manage Roles** để khóa kênh thông báo!"]

    active_db = db if db is not None else db_manager
    saved_staff = await active_db.get_guild_roles(str(guild.id), role_type="staff") if hasattr(active_db, "get_guild_roles") else {}
    mgr_role = resolve_guild_role(guild, "staff_manager", str(STAFF_ROLES["staff_manager"]["name"]), saved_staff)

    seen_ids: set[int] = set()
    targets: list[Any] = []
    for ch in (find_news_channel(guild), find_giftcode_channel(guild)):
        if ch is not None and getattr(ch, "id", None) not in seen_ids:
            seen_ids.add(ch.id)
            targets.append(ch)

    if not targets:
        return [], ["Không tìm thấy kênh `#bản-tin-hiệp-hội-yashiro` hoặc `#code-game` trong server."]

    locked: list[str] = []
    errors: list[str] = []
    readonly_ow = discord.PermissionOverwrite(
        view_channel=True,
        send_messages=False,
        send_messages_in_threads=False,
        create_public_threads=False,
        create_private_threads=False,
        add_reactions=True,
        read_message_history=True,
    )
    bot_ow = discord.PermissionOverwrite(
        view_channel=True,
        send_messages=True,
        embed_links=True,
        attach_files=True,
        mention_everyone=True,
    )

    for ch in targets:
        try:
            await ch.set_permissions(guild.default_role, overwrite=readonly_ow, reason="Ayaka: chỉ bot nhắn tin kênh thông báo")
            if mgr_role is not None:
                await ch.set_permissions(mgr_role, overwrite=readonly_ow, reason="Ayaka: giữ kênh thông báo chỉ bot nhắn tin")
            await ch.set_permissions(me, overwrite=bot_ow, reason="Ayaka: cho phép bot đăng thông báo")
            locked.append(getattr(ch, "mention", f"#{ch.name}"))
        except Exception as exc:
            errors.append(f"Không khóa được #{getattr(ch, 'name', '?')}: {str(exc)[:80]}")
    return locked, errors


async def setup_voice_categories(
    guild: Any,
    bot: Any = None,
    db: Any = None,
    clean_legacy: bool = False,
) -> tuple[list[str], list[str]]:
    """Tạo/cập nhật 2 mục kênh thoại cha + 6 phòng thoại nhỏ (3 game HoYoverse + Minecraft), chống tạo trùng."""
    me = getattr(guild, "me", None)
    perms = getattr(me, "guild_permissions", None) if me is not None else None
    if not getattr(perms, "manage_channels", False):
        return [], ["Ayaka cần quyền **Manage Channels (Quản lý Kênh)** để tạo các mục kênh thoại!"]

    active_db = db if db is not None else db_manager
    created: list[str] = []
    errors: list[str] = []
    managed_cat_names_low = {str(g["category"]).strip().lower() for g in VOICE_CATEGORIES_LAYOUT}
    existing_cats = {
        str(getattr(c, "name", "")).strip().lower(): c
        for c in (getattr(guild, "categories", None) or [])
    }

    for group in VOICE_CATEGORIES_LAYOUT:
        cat_name = str(group["category"])
        cat_obj = existing_cats.get(cat_name.lower())
        if cat_obj is None:
            try:
                cat_obj = await guild.create_category(name=cat_name, reason="Ayaka Voice Layout Setup")
                existing_cats[cat_name.lower()] = cat_obj
                created.append(f"📁 **{cat_name}**")
            except Exception as exc:
                errors.append(f"Không tạo được mục **{cat_name}**: {str(exc)[:80]}")
                continue

        existing_vcs = {
            str(getattr(v, "name", "")).strip().lower(): v
            for v in (getattr(guild, "voice_channels", None) or [])
            if getattr(v, "category_id", None) == getattr(cat_obj, "id", None)
            or getattr(v, "category", None) is cat_obj
        }

        # Đổi tên phòng cũ "⛏️ Phòng Minecraft" -> "⛏️ Minecraft" nếu chưa có phòng mới
        if cat_name == "🎮 PHÒNG CHƠI GAME":
            old_mc = existing_vcs.get("⛏️ phòng minecraft")
            if old_mc is not None and "⛏️ minecraft" not in existing_vcs:
                try:
                    await old_mc.edit(name="⛏️ Minecraft", reason="Ayaka Voice Layout Update")
                    existing_vcs.pop("⛏️ phòng minecraft", None)
                    existing_vcs["⛏️ minecraft"] = old_mc
                    created.append("  └ ✏️ Đổi tên ⛏️ Phòng Minecraft → ⛏️ Minecraft")
                except Exception as exc:
                    errors.append(f"Không đổi tên được phòng **⛏️ Phòng Minecraft**: {str(exc)[:80]}")

        for ch_spec in group["channels"]:
            ch_name = str(ch_spec["name"])
            vc_obj = existing_vcs.get(ch_name.lower())
            if vc_obj is None:
                try:
                    vc_obj = await guild.create_voice_channel(
                        name=ch_name,
                        category=cat_obj,
                        user_limit=int(ch_spec.get("user_limit", 0)),
                        reason="Ayaka Voice Layout Setup",
                    )
                    existing_vcs[ch_name.lower()] = vc_obj
                    created.append(f"  └ 🔊 {ch_name}")
                except Exception as exc:
                    errors.append(f"Không tạo được phòng **{ch_name}**: {str(exc)[:80]}")
                    continue

            if ch_spec.get("is_hub") and vc_obj is not None:
                if hasattr(active_db, "set_temp_voice_hub"):
                    await active_db.set_temp_voice_hub(str(guild.id), str(vc_obj.id))
                srv_cog = bot.get_cog("ServerCog") if bot and callable(getattr(bot, "get_cog", None)) else None
                if srv_cog is not None and hasattr(srv_cog, "hub_channels"):
                    srv_cog.hub_channels[str(guild.id)] = str(vc_obj.id)

        # Gỡ phòng cũ "🌍 Phòng HoYoverse" khi đang trống (đã tách thành 3 phòng riêng)
        if cat_name == "🎮 PHÒNG CHƠI GAME":
            for old_name in LEGACY_VOICE_REPLACE_NAMES:
                old_vc = existing_vcs.get(old_name.strip().lower())
                if old_vc is None:
                    continue
                if len(getattr(old_vc, "members", None) or []) == 0:
                    try:
                        await old_vc.delete(reason="Ayaka: thay bằng 3 phòng game HoYoverse riêng")
                        existing_vcs.pop(old_name.strip().lower(), None)
                        created.append(f"  └ 🗑️ Đã gỡ phòng cũ: {old_name}")
                    except Exception as exc:
                        errors.append(f"Không gỡ được phòng cũ **{old_name}**: {str(exc)[:80]}")
                else:
                    errors.append(f"Bỏ qua phòng cũ **{old_name}** vì đang có người ngồi trong đó.")

    # Dọn tùy chọn các phòng phụ ("➕ Tạo Phòng Thoại", "🔇 Treo Máy (AFK)") CHỈ trong 2 category do bot quản lý
    if clean_legacy:
        opt_clean_low = {n.strip().lower() for n in LEGACY_VOICE_OPTIONAL_CLEAN_NAMES}
        managed_cat_ids = {
            getattr(existing_cats[cname], "id", None)
            for cname in managed_cat_names_low
            if cname in existing_cats
        }
        for vc in list(getattr(guild, "voice_channels", None) or []):
            vc_cat_id = getattr(vc, "category_id", None)
            if vc_cat_id is None and getattr(vc, "category", None) is not None:
                vc_cat_id = getattr(vc.category, "id", None)
            if vc_cat_id not in managed_cat_ids:
                continue
            vc_name = str(getattr(vc, "name", "") or "").strip()
            vc_low = vc_name.lower()
            if vc_low not in opt_clean_low:
                continue
            if len(getattr(vc, "members", None) or []) > 0:
                errors.append(f"Bỏ qua phòng **{vc_name}** vì đang có người ngồi trong đó.")
                continue
            try:
                await vc.delete(reason="Ayaka Voice Cleanup")
                created.append(f"  └ 🗑️ Đã dọn phòng: {vc_name}")
                if vc_low == "➕ tạo phòng thoại":
                    if hasattr(active_db, "set_temp_voice_hub"):
                        await active_db.set_temp_voice_hub(str(guild.id), "")
                    srv_cog = bot.get_cog("ServerCog") if bot and callable(getattr(bot, "get_cog", None)) else None
                    if srv_cog is not None and hasattr(srv_cog, "hub_channels"):
                        srv_cog.hub_channels.pop(str(guild.id), None)
            except Exception as exc:
                errors.append(f"Không dọn được phòng **{vc_name}**: {str(exc)[:80]}")

    return created, errors


def build_game_role_embed() -> discord.Embed:
    lines = [
        f"• {meta['emoji']} **{meta['name']}**"
        + (" *(nhận tag khi có Giftcode mới)*" if meta.get("giftcode_key") else " *(rủ chơi chung)*")
        for meta in GAME_SELF_ROLES.values()
    ]
    embed = discord.Embed(
        title="🎮 Chọn Role Game & Nhận Giftcode",
        description="Bấm nút bên dưới để **tự gắn** hoặc **gỡ** Role bất cứ lúc nào:\n\n" + "\n".join(lines),
        color=0x8ACBEB,
    )
    embed.set_footer(text="Có thể chọn nhiều Role cùng lúc • Bấm lại để gỡ")
    return embed


class GameRolePanelView(discord.ui.View):
    """Bảng nút Persistent cho phép thành viên tự bật/tắt 4 Role Game."""

    def __init__(self):
        super().__init__(timeout=None)
        for idx, (key, meta) in enumerate(GAME_SELF_ROLES.items()):
            btn = discord.ui.Button(
                label=str(meta["label"]),
                emoji=str(meta["emoji"]),
                style=discord.ButtonStyle.primary if idx < 3 else discord.ButtonStyle.secondary,
                custom_id=f"ayaka:role:game:{key}",
                row=0 if idx < 2 else 1,
            )
            btn.callback = self._make_callback(key)
            self.add_item(btn)

    @staticmethod
    def _make_callback(role_key: str):
        async def callback(interaction: discord.Interaction):
            if not isinstance(interaction.user, discord.Member):
                await interaction.response.send_message("Chỉ dùng được trong máy chủ Discord thôi cậu nhé!", ephemeral=True)
                return
            _, msg = await toggle_game_role(interaction.user, role_key)
            await interaction.response.send_message(msg, ephemeral=True)

        return callback


class RoleCog(commands.Cog):
    """Quản lý Role tinh gọn, Thành tựu Max Lv.10 👑, Đổi Danh Hiệu (!title), Khóa Kênh & Kênh Thoại."""

    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        if callable(getattr(self.bot, "add_view", None)):
            self.bot.add_view(GameRolePanelView())

    async def sync_member_level_roles(self, member: discord.Member, level: int) -> Optional[discord.Role]:
        return await sync_member_level_roles(member, level, db=db_manager)

    async def sync_member_achievement_nick(
        self,
        member: discord.Member,
        level: int,
        custom_title: str = "",
        style: str = "icon",
    ) -> tuple[bool, str]:
        return await sync_member_achievement_nick(member, level, custom_title=custom_title, style=style, db=db_manager)

    async def _is_owner_only(self, ctx) -> bool:
        from core.airi_actions import is_unified_owner

        if not ctx.guild:
            await ctx.reply("🌸 Lệnh này chỉ dùng trong máy chủ Discord thôi cậu nhé!")
            return False
        if is_unified_owner(str(ctx.author.id), self.bot, ctx.guild) or ctx.author.id == ctx.guild.owner_id:
            return True
        await ctx.reply("❌ Lệnh này chỉ dành riêng cho **👑 Chủ Phòng Trà**!")
        return False

    async def _can_manage_roles(self, ctx) -> bool:
        from core.airi_actions import is_unified_owner

        if not ctx.guild:
            await ctx.reply("🌸 Lệnh này chỉ dùng trong máy chủ Discord thôi cậu nhé!")
            return False
        if (
            ctx.author.guild_permissions.manage_roles
            or is_unified_owner(str(ctx.author.id), self.bot, ctx.guild)
            or await self.bot.is_owner(ctx.author)
        ):
            return True
        await ctx.reply("❌ Cậu cần quyền **Manage Roles (Quản lý Vai trò)** hoặc là Chủ Phòng Trà để chạy lệnh này.")
        return False

    @commands.command(name="rolesetup", aliases=["setuprole", "taorole"])
    async def role_setup(self, ctx, group: str = "all"):
        """Tạo/liên kết bộ Role tinh gọn (8 Role gốc): `!rolesetup [all|staff|game|clone]`."""
        if not await self._can_manage_roles(ctx):
            return
        g = (group or "all").strip().lower()
        if g == "level":
            await ctx.reply(
                "🏅 4 mốc Level nay đã chuyển thành **Thành Tựu trên thẻ `!rank` & Web Dashboard** (không tạo 4 Discord Role thừa nữa)!\n"
                f"• Khi đạt **Lv.{MAX_LEVEL} 👑**, thành viên được tự do tạo & đổi **Role Danh Hiệu riêng** miễn phí qua **`!title <tên> [#màu]`**.\n"
                "• Muốn dọn sạch 4 Role level cũ trong Discord, Chủ Phòng Trà hãy gõ **`!rolecleanup`** nhé!"
            )
            return
        if g not in ("all", "staff", "game", "clone"):
            await ctx.reply("🏷️ Nhóm hợp lệ: `!rolesetup [all|staff|game|clone]`.")
            return

        async with ctx.typing():
            resolved, warnings = await ensure_roles_exist(ctx.guild, g, db=db_manager)

        if not resolved and warnings:
            await ctx.reply("❌ " + "\n".join(warnings))
            return

        # Tự gắn Role Chủ Phòng Trà cho duy nhất chủ server (theo User ID số)
        owner_role = resolved.get("staff_owner")
        if owner_role is not None:
            guild_owner = getattr(ctx.guild, "owner", None) or (
                ctx.guild.get_member(ctx.guild.owner_id) if getattr(ctx.guild, "owner_id", None) else None
            )
            if guild_owner is not None:
                ok_own, _ = check_bot_role_permission(ctx.guild, owner_role)
                if ok_own and owner_role not in getattr(guild_owner, "roles", []):
                    try:
                        await guild_owner.add_roles(owner_role, reason="Gắn duy nhất Chủ Phòng Trà")
                    except Exception as exc:
                        warnings.append(f"Không tự gắn được `👑 Chủ Phòng Trà`: {str(exc)[:60]}")

        role_lines = ", ".join(r.mention for r in resolved.values())
        warn_txt = ("\n\n⚠️ **Lưu ý:**\n" + "\n".join(f"• {w}" for w in warnings)) if warnings else ""
        embed = discord.Embed(
            title=f"✅ Đã Thiết Lập Role Tinh Gọn ({g.upper()})",
            description=(
                f"Đã tạo/liên kết **{len(resolved)} Role**:\n{role_lines}\n\n"
                "• **Ghi chú gọn gàng:** 4 mốc Level hiển thị dưới dạng **Thành Tựu trên `!rank` & Web** (không tạo Role thừa). "
                "Đạt **Lv.10 👑** sẽ tự mở quyền tạo/đổi Role Danh Hiệu tự do qua **`!title`**!\n"
                "• **Bước tiếp theo:** Gõ **`!setmanager @K.Rio`** để gắn Quản Lý, **`!setclone @acc_phụ`** cho Clone, "
                "**`!channelsetup`** để khóa kênh thông báo, và **`!voicesetup`** để cập nhật 3 phòng game HoYoverse + Minecraft!"
                f"{warn_txt}"
            ),
            color=0x7ED6A8,
        )
        await ctx.reply(embed=embed)

        if g in ("all", "game"):
            await ctx.send(embed=build_game_role_embed(), view=GameRolePanelView())

    @commands.command(name="setmanager", aliases=["quanly"])
    async def set_manager(self, ctx, member: Optional[discord.Member] = None):
        """[Chỉ Chủ Phòng Trà] Gắn hoặc gỡ Role `🍵 Quản Lý Phòng Trà` cho 1 tài khoản (theo User ID)."""
        if not await self._is_owner_only(ctx):
            return
        if member is None:
            await ctx.reply("🍵 Cách dùng: `!setmanager @K.Rio` (gắn hoặc gỡ quyền Quản Lý Phòng Trà).")
            return
        saved = await db_manager.get_guild_roles(str(ctx.guild.id), role_type="staff")
        role = resolve_guild_role(ctx.guild, "staff_manager", str(STAFF_ROLES["staff_manager"]["name"]), saved)
        if role is None:
            await ctx.reply("ℹ️ Chưa có Role `🍵 Quản Lý Phòng Trà`. Hãy gõ `!rolesetup staff` trước nhé!")
            return
        ok, err = check_bot_role_permission(ctx.guild, role)
        if not ok:
            await ctx.reply(f"❌ {err}")
            return
        if role in member.roles:
            await member.remove_roles(role, reason="Chủ Phòng Trà gỡ Quản Lý")
            await ctx.reply(f"✅ Đã gỡ Role {role.mention} khỏi {member.mention}.")
        else:
            await member.add_roles(role, reason="Chủ Phòng Trà bổ nhiệm Quản Lý")
            await ctx.reply(f"🍵 Đã gắn Role {role.mention} cho {member.mention}!")

    @commands.command(name="setclone", aliases=["clone"])
    async def set_clone(self, ctx, member: Optional[discord.Member] = None):
        """Gắn hoặc gỡ Role `🎭 Clone` cho tài khoản phụ."""
        if not await self._can_manage_roles(ctx):
            return
        if member is None:
            await ctx.reply("🎭 Cách dùng: `!setclone @account_phụ` (gắn hoặc gỡ Role Clone).")
            return
        saved = await db_manager.get_guild_roles(str(ctx.guild.id), role_type="clone")
        role = resolve_guild_role(ctx.guild, str(CLONE_ROLE["key"]), str(CLONE_ROLE["name"]), saved)
        if role is None:
            await ctx.reply("ℹ️ Chưa có Role `🎭 Clone`. Hãy gõ `!rolesetup clone` trước nhé!")
            return
        ok, err = check_bot_role_permission(ctx.guild, role)
        if not ok:
            await ctx.reply(f"❌ {err}")
            return
        if role in member.roles:
            await member.remove_roles(role, reason="Gỡ nhãn Clone")
            await ctx.reply(f"✅ Đã gỡ Role {role.mention} khỏi {member.mention}.")
        else:
            await member.add_roles(role, reason="Gắn nhãn Clone")
            await ctx.reply(f"🎭 Đã gắn Role {role.mention} cho {member.mention}.")

    @commands.command(name="title", aliases=["danhhieu", "doititle"])
    async def change_custom_title(self, ctx, *, raw_args: Optional[str] = None):
        """Đổi Danh Hiệu riêng: miễn phí khi đạt **Lv.10 👑**, ngược lại tốn 1 `title_ticket` hoặc **1.600 💎**."""
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            await ctx.reply("🌸 Lệnh này chỉ dùng trong máy chủ Discord thôi cậu nhé!")
            return
        if not raw_args or not raw_args.strip():
            await ctx.reply(
                f"👑 **Đổi Danh Hiệu riêng:** `!title <tên danh hiệu> [#mã_màu]`\n"
                f"• Đạt **Cấp {MAX_LEVEL} 👑**: đổi **miễn phí** không giới hạn!\n"
                f"• Dưới Cấp {MAX_LEVEL}: dùng **1 Vé Đổi Danh Hiệu** (`!buy title_ticket`) hoặc trừ thẳng **{TITLE_CHANGE_PRICE:,} 💎**."
            )
            return

        parts = raw_args.strip().split()
        hex_color = 0xFFB7C5
        if len(parts) >= 2 and _HEX_COLOR_RE.match(parts[-1]):
            hex_color = int(parts.pop().lstrip("#"), 16)
        raw_title = " ".join(parts)

        valid, title_or_err = validate_custom_title(raw_title)
        if not valid:
            await ctx.reply(f"❌ {title_or_err}")
            return
        clean_title = title_or_err

        res = await db_manager.consume_title_change_and_save(str(ctx.author.id), clean_title)
        if not res.get("success"):
            await ctx.reply(f"❌ {res.get('msg')}")
            return

        cost_labels = {
            "max_level_free": "Miễn phí (đặc quyền **Lv.10 👑**)",
            "ticket": "Đã dùng **1 Vé Đổi Danh Hiệu** 🎫",
            "primogems": f"Đã trừ **{TITLE_CHANGE_PRICE:,} 💎** (còn **{res['balance']:,} 💎**)",
        }

        role_msg = ""
        ok_perm, _ = check_bot_role_permission(ctx.guild)
        if ok_perm:
            try:
                prev_rid = str(res.get("prev_role_id") or "")
                custom_role = ctx.guild.get_role(int(prev_rid)) if prev_rid.isdigit() else None
                if custom_role is not None and check_bot_role_permission(ctx.guild, custom_role)[0]:
                    await custom_role.edit(name=clean_title, color=discord.Color(hex_color), reason="Đổi Danh Hiệu cá nhân")
                else:
                    custom_role = await ctx.guild.create_role(
                        name=clean_title,
                        color=discord.Color(hex_color),
                        hoist=False,
                        mentionable=False,
                        reason=f"Danh hiệu cá nhân của {ctx.author.name}",
                    )
                    await db_manager.update_custom_title_role_id(str(ctx.author.id), str(custom_role.id))
                if custom_role not in ctx.author.roles:
                    await ctx.author.add_roles(custom_role, reason="Gắn danh hiệu cá nhân")
                role_msg = f"\n• Role hiển thị trên Discord: {custom_role.mention}"
            except Exception as err:
                logger.warning(f"Không tạo/sửa được Role danh hiệu cho {ctx.author}: {err}")
                role_msg = "\n• *(Đã lưu lên thẻ `!rank` — cần kéo Role Ayaka cao hơn để gắn Role màu trong Discord)*"

        # Đồng bộ luôn huy hiệu nickname kế bên tên (nếu người dùng không tắt)
        nick_note = ""
        ok_nick, nick_res = await sync_member_achievement_nick(
            ctx.author,
            int(res.get("level") or 1),
            custom_title=clean_title,
            style="icon",
            db=db_manager,
        )
        if ok_nick and nick_res != "unchanged":
            nick_note = f"\n• Biệt danh Discord: `{nick_res}`"
        elif nick_res.startswith(("owner:", "hierarchy:")):
            sample = nick_res.split(":", 1)[1]
            nick_note = f"\n• *(Gợi ý tự đổi biệt danh thủ công do Role cao hơn bot: `{sample}`)*"

        await ctx.reply(
            f"✨ Chúc mừng {ctx.author.mention} đã đổi Danh Hiệu thành **`{clean_title}`**!\n"
            f"• Chi phí: {cost_labels.get(res['cost_mode'], '')}{role_msg}{nick_note}"
        )

    @commands.command(name="roleperms", aliases=["phanquyen", "setupperms"])
    async def role_perms(self, ctx):
        """[Chỉ Chủ Phòng Trà] Áp bộ phân quyền chuẩn cho @everyone, Quản Lý, 4 Role Game & Clone."""
        if not await self._is_owner_only(ctx):
            return
        async with ctx.typing():
            applied, warnings = await apply_role_permissions_matrix(ctx.guild, db=db_manager)
        if not applied and warnings:
            await ctx.reply("❌ " + "\n".join(warnings))
            return
        warn_txt = ("\n\n⚠️ **Lưu ý:**\n" + "\n".join(f"• {w}" for w in warnings)) if warnings else ""
        embed = discord.Embed(
            title="🛡️ Đã Áp Dụng Phân Quyền Chuẩn",
            description="\n".join(applied) + warn_txt,
            color=0x7ED6A8,
        )
        embed.set_footer(text="Chủ Phòng Trà vẫn giữ toàn quyền Administrator • Kênh thông báo vẫn khóa bởi !channelsetup")
        await ctx.reply(embed=embed)

    @commands.command(name="nickbadge", aliases=["huyhieu", "ganicon", "badge"])
    async def nick_badge(self, ctx, mode: str = "icon"):
        """Bật/tắt tự động gắn icon thành tựu kế bên tên Discord: `!nickbadge [icon|full|off]`."""
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            await ctx.reply("🌸 Lệnh này chỉ dùng trong máy chủ Discord thôi cậu nhé!")
            return
        m = (mode or "icon").strip().lower()
        uid = str(ctx.author.id)
        if m in ("off", "tat", "go"):
            await db_manager.set_nick_badge_enabled(uid, False)
            clean_name = strip_achievement_nick_prefix(ctx.author.display_name)
            try:
                if ctx.author.id != ctx.guild.owner_id and ctx.guild.me.guild_permissions.manage_nicknames:
                    await ctx.author.edit(nick=clean_name or None, reason="Ayaka: người dùng tắt huy hiệu nickname")
            except Exception:
                pass
            await ctx.reply("✅ Đã **tắt** tự động gắn icon thành tựu lên biệt danh của cậu.")
            return

        if m not in ("on", "bat", "icon", "full"):
            await ctx.reply("✨ Cách dùng: `!nickbadge icon` (vd: `🌱 Tanaka`), `!nickbadge full` (vd: `🌱 Tanaka • Tân Lữ Khách`), hoặc `!nickbadge off`.")
            return

        await db_manager.set_nick_badge_enabled(uid, True)
        profile = await db_manager.get_user_profile(uid) or {}
        lvl = min(MAX_LEVEL, max(1, int(profile.get("level") or 1)))
        custom_title = str(profile.get("custom_title") or "")
        style = "full" if m == "full" else "icon"
        ok, res = await sync_member_achievement_nick(ctx.author, lvl, custom_title=custom_title, style=style, db=db_manager, force=True)
        if ok:
            shown = res if res != "unchanged" else ctx.author.display_name
            await ctx.reply(f"✨ Đã gắn huy hiệu thành tựu kế bên tên: **`{shown}`**! *(Gõ `!nickbadge off` để tắt bất cứ lúc nào)*")
        elif res == "no_achievement":
            await ctx.reply(f"🌱 Cậu đang ở **Cấp {lvl}** — đạt **Cấp 2** sẽ có icon thành tựu đầu tiên gắn ngay kế tên nhé!")
        elif res.startswith(("owner:", "hierarchy:")):
            sample = res.split(":", 1)[1]
            await ctx.reply(
                f"ℹ️ Do giới hạn của Discord, bot không thể tự đổi biệt danh của **Chủ server** hoặc người có **Role cao hơn Ayaka**.\n"
                f"Cậu có thể tự đổi biệt danh 1 lần thành: **`{sample}`** nha! 👑"
            )
        else:
            await ctx.reply("⚠️ Ayaka chưa được bật quyền **Manage Nicknames** để gắn icon kế bên tên.")

    @commands.command(name="syncnicks", aliases=["gandanhhieu", "syncbadge"])
    async def sync_nicks(self, ctx, style: str = "icon"):
        """Đồng bộ icon thành tựu kế bên tên Discord cho toàn bộ thành viên: `!syncnicks [icon|full]`."""
        if not await self._can_manage_roles(ctx):
            return
        st = "full" if (style or "").strip().lower() == "full" else "icon"
        updated = 0
        manual_notes: list[str] = []
        async with ctx.typing():
            for member in list(getattr(ctx.guild, "members", None) or []):
                if getattr(member, "bot", False):
                    continue
                profile = await db_manager.get_user_profile(str(member.id)) or {}
                lvl = min(MAX_LEVEL, max(1, int(profile.get("level") or 1)))
                custom_title = str(profile.get("custom_title") or "")
                ok, res = await sync_member_achievement_nick(member, lvl, custom_title=custom_title, style=st, db=db_manager)
                if ok and res != "unchanged":
                    updated += 1
                elif res.startswith(("owner:", "hierarchy:")):
                    sample = res.split(":", 1)[1]
                    manual_notes.append(f"• **{member.display_name}** → tự đổi thành `{sample}`")
        msg = f"✅ Đã cập nhật huy hiệu thành tựu kế bên tên cho **{updated}** thành viên!"
        if manual_notes:
            msg += "\n\nℹ️ **Tài khoản Role cao hơn bot / Chủ server** (Discord khóa quyền bot sửa tên):\n" + "\n".join(manual_notes[:8])
        await ctx.reply(msg)

    @commands.command(name="channelsetup", aliases=["khoakenh", "setupkenh"])
    async def channel_setup(self, ctx):
        """Khóa #bản-tin-hiệp-hội-yashiro & #code-game chỉ bot nhắn tin được."""
        if not await self._can_manage_roles(ctx):
            return
        locked, errors = await configure_readonly_announcement_channels(ctx.guild, db=db_manager)
        lines = []
        if locked:
            lines.append("🔒 Đã khóa chế độ **chỉ bot nhắn tin** cho: " + ", ".join(locked))
        if errors:
            lines.extend(f"⚠️ {e}" for e in errors)
        await ctx.reply("\n".join(lines) or "Không có thay đổi nào.")

    @commands.command(name="rolecleanup", aliases=["donrole", "xoarolecu"])
    async def role_cleanup(self, ctx):
        """[Chỉ Chủ Phòng Trà] Xóa sạch 4 Role mốc level cũ thừa khỏi Discord."""
        if not await self._is_owner_only(ctx):
            return
        async with ctx.typing():
            deleted, errors = await cleanup_legacy_level_roles(ctx.guild, db=db_manager)
        lines = []
        if deleted:
            lines.append("🗑️ **Đã xóa các Role mốc level cũ:** " + ", ".join(f"**{name}**" for name in deleted))
        else:
            lines.append("✅ Không còn Role mốc level cũ nào cần xóa (đã dọn sạch mapping DB).")
        lines.append("✨ Server giờ chỉ giữ gọn **8 Role cốt lõi** (+ các Role Danh Hiệu cá nhân tạo qua `!title`).")
        if errors:
            lines.extend(f"⚠️ {e}" for e in errors)
        await ctx.reply("\n".join(lines))

    @commands.command(name="voicesetup", aliases=["setupvoice", "taokenhthoai"])
    async def voice_setup(self, ctx, mode: str = ""):
        """Tạo/cập nhật 2 mục kênh thoại cha + 6 phòng thoại nhỏ (3 game HoYoverse + Minecraft). Thêm `clean` để dọn phòng phụ."""
        if not await self._can_manage_roles(ctx):
            return
        clean_legacy = (mode or "").strip().lower() in ("clean", "don", "cleanup")
        async with ctx.typing():
            created, errors = await setup_voice_categories(ctx.guild, bot=self.bot, db=db_manager, clean_legacy=clean_legacy)
        lines = []
        if created:
            lines.append("🔊 **Đã cập nhật các mục kênh thoại:**\n" + "\n".join(created))
        else:
            lines.append("✅ Toàn bộ 2 mục kênh thoại cha và 6 phòng thoại nhỏ đã chuẩn sẵn rồi (không tạo trùng).")
        if not clean_legacy:
            lines.append("💡 *Nếu muốn dọn thêm **`➕ Tạo Phòng Thoại`** và **`🔇 Treo Máy (AFK)`** (khi trống), gõ **`!voicesetup clean`** nhé!*")
        if errors:
            lines.extend(f"⚠️ {e}" for e in errors)
        await ctx.reply("\n".join(lines))

    @commands.command(name="rolesort", aliases=["sapxeprole"])
    async def role_sort(self, ctx):
        """Tự động sắp thứ tự Role (4 Game > Clone) ngay dưới Ayaka."""
        if not await self._can_manage_roles(ctx):
            return
        moved, err_msg = await arrange_managed_role_positions(ctx.guild, db=db_manager)
        if err_msg:
            await ctx.reply(f"⚠️ {err_msg}")
            return
        await ctx.reply(f"✅ Đã sắp xếp **{moved} Role** theo thứ tự: **4 Game > Clone**!")

    @commands.command(name="syncallroles", aliases=["syncmembers", "dongbotatca"])
    async def sync_all_roles(self, ctx):
        """Thông báo cơ chế Thành Tựu Level mới (không gắn Role level thừa)."""
        if not await self._can_manage_roles(ctx):
            return
        await ctx.reply(
            "🏅 Các mốc Level (**Lv.2 / 5 / 8 / 10 👑**) nay tự động hiển thị dưới dạng **Thành Tựu** trên thẻ **`!rank`** và **Web Dashboard** "
            "— không còn gắn 4 Role thừa lên danh sách Discord nữa!\n"
            "• Muốn dọn 4 Role level cũ trong server, Chủ Phòng Trà gõ **`!rolecleanup`** nhé."
        )

    @commands.command(name="rolepanel", aliases=["bangrole", "chonrole"])
    async def role_panel(self, ctx):
        """Gửi bảng nút bấm chọn 4 Role Game (Nhà Lữ Hành / Nhà Khai Phá / Người Kết Nối / Minecraft)."""
        if not ctx.guild:
            await ctx.reply("🌸 Lệnh này chỉ dùng trong máy chủ Discord thôi cậu nhé!")
            return
        await ctx.send(embed=build_game_role_embed(), view=GameRolePanelView())

    @commands.command(name="rolestatus", aliases=["xemrole", "roles"])
    async def role_status(self, ctx):
        """Xem trạng thái quyền Role của Ayaka và toàn bộ Role tinh gọn trong server."""
        if not ctx.guild:
            await ctx.reply("🌸 Lệnh này chỉ dùng trong máy chủ Discord thôi cậu nhé!")
            return
        ok, msg = check_bot_role_permission(ctx.guild)
        perm_line = "✅ Đã bật `Manage Roles`" if ok else f"❌ {msg}"
        top_role = getattr(ctx.guild.me, "top_role", None)
        saved_map = await db_manager.get_guild_roles(str(ctx.guild.id))

        def _fmt(items: list[tuple[str, str]]) -> str:
            out = []
            for k, name in items:
                role = resolve_guild_role(ctx.guild, k, name, saved_map) if k in saved_map else None
                out.append(f"• {role.mention}" if role else f"• *{name} (chưa setup)*")
            return "\n".join(out)

        ach_lines = [
            f"• **Lv.{t['min_level']}** — {t['name']}"
            + (" *(mở khóa đổi `!title` tự do miễn phí!)*" if int(t["min_level"]) >= MAX_LEVEL else "")
            for t in LEVEL_ROLE_TIERS
        ]
        embed = discord.Embed(
            title=f"🏷️ Trạng Thái Role Tinh Gọn — {ctx.guild.name}",
            description=f"**Quyền bot:** {perm_line}\n**Role cao nhất của Ayaka:** {top_role.mention if top_role else 'Không rõ'}",
            color=0x8ACBEB,
        )
        embed.add_field(name="👑 Quản Trị", value=_fmt([(k, m["name"]) for k, m in STAFF_ROLES.items()]), inline=False)
        embed.add_field(
            name="🎮 Role Game (Nhận Giftcode)",
            value=_fmt([(k, m["name"]) for k, m in GAME_SELF_ROLES.items()]),
            inline=False,
        )
        embed.add_field(name="🎭 Khác", value=_fmt([(str(CLONE_ROLE["key"]), str(CLONE_ROLE["name"]))]), inline=False)
        embed.add_field(
            name="🏅 Thành Tựu Level (Hiển thị trên !rank & Web — không tạo Role)",
            value="\n".join(ach_lines),
            inline=False,
        )
        embed.set_footer(text="!rolesetup • !rolecleanup • !setmanager • !setclone • !title • !channelsetup • !voicesetup")
        await ctx.reply(embed=embed)

    @commands.command(name="myrole", aliases=["dongborole", "levelrole", "thanhtuu"])
    async def my_role(self, ctx):
        """Xem Thành Tựu Level & Danh Hiệu cá nhân hiện tại của cậu."""
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            await ctx.reply("🌸 Lệnh này chỉ dùng trong máy chủ Discord thôi cậu nhé!")
            return
        profile = await db_manager.get_user_profile(str(ctx.author.id)) or {}
        lvl = min(MAX_LEVEL, max(1, int(profile.get("level") or 1)))
        custom_title = str(profile.get("custom_title") or "").strip()
        tier = pick_level_tier_for_level(lvl)

        lines = [f"🏅 **Cấp độ của {ctx.author.display_name}:** **Lv. {lvl} / {MAX_LEVEL}**" + (" 👑" if lvl >= MAX_LEVEL else "")]
        if tier:
            lines.append(f"• **Thành tựu hiện tại (trên `!rank` & Web):** {tier['name']}")
        else:
            lines.append("• **Thành tựu:** Đạt **Lv.2** để mở mốc thành tựu đầu tiên nhé! 🌱")
        if custom_title:
            lines.append(f"• **Danh hiệu riêng (`!title`):** `{custom_title}`")
        if lvl >= MAX_LEVEL:
            lines.append("• ✨ **Đặc quyền Lv.10:** Đổi danh hiệu tự do **miễn phí** bằng `!title <tên> [#màu]`!")
        else:
            lines.append(f"• 💡 Đổi danh hiệu sớm bằng **1 Vé Đổi Danh Hiệu** (`!buy title_ticket`) hoặc **{TITLE_CHANGE_PRICE:,} 💎** qua `!title <tên> [#màu]`.")
        await ctx.reply("\n".join(lines))

    @commands.command(name="rolereset", aliases=["resetrole"])
    async def role_reset(self, ctx, group: str = "all"):
        """Gỡ liên kết Role trong DB (KHÔNG xóa Role gốc trong Discord)."""
        if not await self._can_manage_roles(ctx):
            return
        g = (group or "all").strip().lower()
        if g not in ("all", "staff", "game", "clone", "level"):
            await ctx.reply("🏷️ Nhóm hợp lệ: `!rolereset [all|staff|game|clone]`.")
            return
        rtype = None if g == "all" else g
        deleted = await db_manager.clear_guild_roles(str(ctx.guild.id), role_type=rtype)
        await ctx.reply(f"🗑️ Đã xóa **{deleted}** liên kết Role (`{g}`) khỏi DB (các Role gốc trong Discord vẫn giữ nguyên).")


async def setup(bot):
    await bot.add_cog(RoleCog(bot))
