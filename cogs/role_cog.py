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
            {"name": "➕ Tạo Phòng Thoại", "is_hub": True, "user_limit": 0},
        ),
    },
    {
        "category": "🎮 PHÒNG CHƠI GAME",
        "channels": (
            {"name": "🌍 Phòng HoYoverse", "is_hub": False, "user_limit": 0},
            {"name": "⛏️ Phòng Minecraft", "is_hub": False, "user_limit": 0},
            {"name": "🔇 Treo Máy (AFK)", "is_hub": False, "user_limit": 0},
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
    if g in ("all", "level"):
        for tier in reversed(LEVEL_ROLE_TIERS):
            specs.append({
                "key": str(tier["key"]),
                "type": "level",
                "name": str(tier["name"]),
                "color": int(tier["color"]),
                "hoist": False,
                "mentionable": False,
                "admin": False,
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
        mute_members=True,
        deafen_members=True,
        move_members=True,
        kick_members=True,
        manage_nicknames=True,
        moderate_members=True,
    )


async def arrange_managed_role_positions(
    guild: Any,
    db: Any = None,
) -> tuple[int, Optional[str]]:
    """Tự động xếp thứ tự Role thành viên (Level 10→2 > 4 Game > Clone) ngay dưới Role của Ayaka."""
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
    """Đồng bộ Role thành tựu theo Level (Lv.2 / 5 / 8 / 10 👑)."""
    guild = getattr(member, "guild", None)
    if guild is None:
        return None
    active_db = db if db is not None else db_manager
    if not hasattr(active_db, "get_guild_roles"):
        return None

    saved_map = await active_db.get_guild_roles(str(guild.id), role_type="level")
    if not saved_map:
        return None

    ok, _ = check_bot_role_permission(guild)
    if not ok:
        return None

    desired_tier = pick_level_tier_for_level(level)
    current_ids = {getattr(r, "id", None) for r in (getattr(member, "roles", None) or [])}

    desired_role = None
    obsolete_roles: list[Any] = []
    for tier in LEVEL_ROLE_TIERS:
        t_key = str(tier["key"])
        role = resolve_guild_role(guild, t_key, str(tier["name"]), saved_map)
        if role is None:
            continue
        ok_r, _ = check_bot_role_permission(guild, role)
        if not ok_r:
            continue
        if desired_tier and t_key == desired_tier["key"]:
            desired_role = role
        elif getattr(role, "id", None) in current_ids:
            obsolete_roles.append(role)

    if obsolete_roles:
        await member.remove_roles(*obsolete_roles, reason="Ayaka Level Achievement Sync")
    if desired_role is not None and getattr(desired_role, "id", None) not in current_ids:
        await member.add_roles(desired_role, reason=f"Ayaka Level Achievement Sync (Lv.{level})")
        return desired_role
    return None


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
) -> tuple[list[str], list[str]]:
    """Tạo 2 mục kênh thoại cha + 6 phòng thoại nhỏ (chống tạo trùng) & nối tự động Temp Voice Hub."""
    me = getattr(guild, "me", None)
    perms = getattr(me, "guild_permissions", None) if me is not None else None
    if not getattr(perms, "manage_channels", False):
        return [], ["Ayaka cần quyền **Manage Channels (Quản lý Kênh)** để tạo các mục kênh thoại!"]

    active_db = db if db is not None else db_manager
    created: list[str] = []
    errors: list[str] = []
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
        """Tạo/liên kết bộ Role tinh gọn: `!rolesetup [all|staff|game|clone|level]`."""
        if not await self._can_manage_roles(ctx):
            return
        g = (group or "all").strip().lower()
        if g not in ("all", "staff", "game", "clone", "level"):
            await ctx.reply("🏷️ Nhóm hợp lệ: `!rolesetup [all|staff|game|clone|level]`.")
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
                "• **Bước tiếp theo:** Gõ **`!setmanager @K.Rio`** để gắn Quản Lý Phòng Trà, **`!setclone @acc_phụ`** cho Clone,\n"
                "  **`!channelsetup`** để khóa kênh thông báo chỉ bot nhắn tin, và **`!voicesetup`** để tạo mục kênh thoại!"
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

        await ctx.reply(
            f"✨ Chúc mừng {ctx.author.mention} đã đổi Danh Hiệu thành **`{clean_title}`**!\n"
            f"• Chi phí: {cost_labels.get(res['cost_mode'], '')}{role_msg}"
        )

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

    @commands.command(name="voicesetup", aliases=["setupvoice", "taokenhthoai"])
    async def voice_setup(self, ctx):
        """Tạo 2 mục kênh thoại cha + 6 phòng thoại nhỏ & nối tự động Temp Voice Hub."""
        if not await self._can_manage_roles(ctx):
            return
        async with ctx.typing():
            created, errors = await setup_voice_categories(ctx.guild, bot=self.bot, db=db_manager)
        lines = []
        if created:
            lines.append("🔊 **Đã thiết lập xong các mục kênh thoại:**\n" + "\n".join(created))
        else:
            lines.append("✅ Toàn bộ 2 mục kênh thoại cha và 6 phòng thoại nhỏ đã tồn tại sẵn (đã đồng bộ Temp Voice Hub).")
        if errors:
            lines.extend(f"⚠️ {e}" for e in errors)
        await ctx.reply("\n".join(lines))

    @commands.command(name="rolesort", aliases=["sapxeprole"])
    async def role_sort(self, ctx):
        """Tự động sắp thứ tự Role (Thành tựu Lv.10→2 > Game > Clone) ngay dưới Ayaka."""
        if not await self._can_manage_roles(ctx):
            return
        moved, err_msg = await arrange_managed_role_positions(ctx.guild, db=db_manager)
        if err_msg:
            await ctx.reply(f"⚠️ {err_msg}")
            return
        await ctx.reply(f"✅ Đã sắp xếp **{moved} Role** theo thứ tự: **Thành Tựu (Lv.10 → 2) > Game > Clone**!")

    @commands.command(name="syncallroles", aliases=["syncmembers", "dongbotatca"])
    async def sync_all_roles(self, ctx):
        """Đồng bộ Role thành tựu Level (Lv.2 / 5 / 8 / 10) cho toàn bộ thành viên hiện có."""
        if not await self._can_manage_roles(ctx):
            return
        ok, perm_msg = check_bot_role_permission(ctx.guild)
        if not ok:
            await ctx.reply(f"❌ {perm_msg}")
            return
        updated = 0
        async with ctx.typing():
            for member in list(getattr(ctx.guild, "members", None) or []):
                if getattr(member, "bot", False):
                    continue
                try:
                    stats = await db_manager.get_user_stats(str(member.id))
                    lvl = min(MAX_LEVEL, int((stats or {}).get("level") or 1))
                    if await sync_member_level_roles(member, lvl, db=db_manager) is not None:
                        updated += 1
                except Exception as err:
                    logger.warning(f"Lỗi đồng bộ Role cho {member}: {err}")
        await ctx.reply(f"✅ Đã đồng bộ xong Role thành tựu Level cho **{updated}** thành viên!")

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

        embed = discord.Embed(
            title=f"🏷️ Trạng Thái Role Tinh Gọn — {ctx.guild.name}",
            description=f"**Quyền bot:** {perm_line}\n**Role cao nhất của Ayaka:** {top_role.mention if top_role else 'Không rõ'}",
            color=0x8ACBEB,
        )
        embed.add_field(name="👑 Quản Trị", value=_fmt([(k, m["name"]) for k, m in STAFF_ROLES.items()]), inline=False)
        embed.add_field(
            name="🏅 Thành Tựu Level (Tối đa Lv.10 👑)",
            value=_fmt([(t["key"], f"{t['name']} (Lv.{t['min_level']})") for t in reversed(LEVEL_ROLE_TIERS)]),
            inline=False,
        )
        embed.add_field(
            name="🎮 Role Game (Nhận Giftcode)",
            value=_fmt([(k, m["name"]) for k, m in GAME_SELF_ROLES.items()]),
            inline=False,
        )
        embed.add_field(name="🎭 Khác", value=_fmt([(str(CLONE_ROLE["key"]), str(CLONE_ROLE["name"]))]), inline=False)
        embed.set_footer(text="!rolesetup • !setmanager • !setclone • !title • !channelsetup • !voicesetup")
        await ctx.reply(embed=embed)

    @commands.command(name="myrole", aliases=["dongborole", "levelrole"])
    async def my_role(self, ctx):
        """Tự đồng bộ Role thành tựu theo Level hiện tại của cậu."""
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            await ctx.reply("🌸 Lệnh này chỉ dùng trong máy chủ Discord thôi cậu nhé!")
            return
        stats = await db_manager.get_user_stats(str(ctx.author.id))
        lvl = min(MAX_LEVEL, int((stats or {}).get("level") or 1))
        saved = await db_manager.get_guild_roles(str(ctx.guild.id), role_type="level")
        if not saved:
            await ctx.reply("ℹ️ Server chưa bật Role thành tựu Level. Chủ Phòng Trà hãy gõ `!rolesetup level` nhé!")
            return
        new_role = await sync_member_level_roles(ctx.author, lvl, db=db_manager)
        tier = pick_level_tier_for_level(lvl)
        if new_role:
            await ctx.reply(f"🏅 Đã cập nhật thành tựu **Cấp {lvl}** của cậu thành {new_role.mention}!")
        elif tier:
            await ctx.reply(f"✅ Thành tựu **Cấp {lvl}** (**{tier['name']}**) của cậu đã đồng bộ sẵn rồi!")
        else:
            await ctx.reply(f"🌱 Cậu đang ở **Cấp {lvl}** — đạt **Cấp 2** sẽ mở thành tựu đầu tiên nhé!")

    @commands.command(name="rolereset", aliases=["resetrole"])
    async def role_reset(self, ctx, group: str = "all"):
        """Gỡ liên kết Role trong DB (KHÔNG xóa Role gốc trong Discord)."""
        if not await self._can_manage_roles(ctx):
            return
        g = (group or "all").strip().lower()
        if g not in ("all", "staff", "game", "clone", "level"):
            await ctx.reply("🏷️ Nhóm hợp lệ: `!rolereset [all|staff|game|clone|level]`.")
            return
        rtype = None if g == "all" else g
        deleted = await db_manager.clear_guild_roles(str(ctx.guild.id), role_type=rtype)
        await ctx.reply(f"🗑️ Đã xóa **{deleted}** liên kết Role (`{g}`) khỏi DB (các Role gốc trong Discord vẫn giữ nguyên).")


async def setup(bot):
    await bot.add_cog(RoleCog(bot))
