"""Hệ thống chia Role Discord tùy chọn & fail-safe (Self-Role Game/Màu + Role Danh hiệu theo Level)."""

import logging
from typing import Any, Optional

import discord
from discord.ext import commands

from data.database import db_manager

logger = logging.getLogger("AyakaRoles")

GAME_SELF_ROLES: dict[str, dict[str, Any]] = {
    "game_genshin": {
        "name": "Genshin Impact",
        "emoji": "🌍",
        "color": 0,
        "giftcode_key": "genshin",
        "label": "Genshin",
    },
    "game_hkrpg": {
        "name": "Honkai: Star Rail",
        "emoji": "🚂",
        "color": 0,
        "giftcode_key": "hkrpg",
        "label": "HSR",
    },
    "game_nap": {
        "name": "Zenless Zone Zero",
        "emoji": "📼",
        "color": 0,
        "giftcode_key": "nap",
        "label": "ZZZ",
    },
    "game_minecraft": {
        "name": "Minecraft",
        "emoji": "⛏️",
        "color": 0,
        "giftcode_key": "",
        "label": "Minecraft",
    },
    "game_music": {
        "name": "Nghe Nhạc",
        "emoji": "🎵",
        "color": 0,
        "giftcode_key": "",
        "label": "Nghe Nhạc",
    },
}

AUTO_MEMBER_ROLE: dict[str, Any] = {
    "key": "auto_member",
    "name": "🌸 Nhà Lữ Hành",
    "color": 0,
    "role_type": "auto",
}

COLOR_SELF_ROLES: dict[str, dict[str, Any]] = {
    "color_ice": {
        "name": "❄️ Xanh Băng Ayaka",
        "emoji": "❄️",
        "color": 0x8ACBEB,
        "label": "Xanh Băng",
    },
    "color_sakura": {
        "name": "🌸 Hồng Anh Đào",
        "emoji": "🌸",
        "color": 0xFFB7C5,
        "label": "Hồng Đào",
    },
    "color_gold": {
        "name": "✨ Vàng Liyue",
        "emoji": "✨",
        "color": 0xF2C666,
        "label": "Vàng Liyue",
    },
    "color_violet": {
        "name": "⚡ Tím Inazuma",
        "emoji": "⚡",
        "color": 0xB180FF,
        "label": "Tím Lôi",
    },
    "color_emerald": {
        "name": "🍀 Xanh Thảo",
        "emoji": "🍀",
        "color": 0x52D681,
        "label": "Xanh Thảo",
    },
    "color_crimson": {
        "name": "🔥 Đỏ Pháo Hoa",
        "emoji": "🔥",
        "color": 0xF26B5B,
        "label": "Đỏ Pháo Hoa",
    },
}

LEVEL_ROLE_TIERS: tuple[dict[str, Any], ...] = (
    {"key": "lvl_5", "min_level": 5, "name": "🌱 Tân Lữ Khách", "color": 0x7ED6A8},
    {"key": "lvl_10", "min_level": 10, "name": "⚔️ Hiệp Sĩ Inazuma", "color": 0x8ACBEB},
    {"key": "lvl_20", "min_level": 20, "name": "🌸 Khách Quý Yashiro", "color": 0xFFB7C5},
    {"key": "lvl_35", "min_level": 35, "name": "❄️ Bạch Hạc Sương Hoa", "color": 0xC9B6FF},
)

GIFTCODE_TO_ROLE_KEY: dict[str, str] = {
    meta["giftcode_key"]: key
    for key, meta in GAME_SELF_ROLES.items()
    if meta.get("giftcode_key")
}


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
    """Trả về mốc danh hiệu cao nhất mà thành viên đạt được (hoặc None nếu dưới Lv.5)."""
    lvl = int(level or 1)
    best: Optional[dict[str, Any]] = None
    for tier in LEVEL_ROLE_TIERS:
        if lvl >= int(tier["min_level"]):
            best = tier
    return best


def _group_specs(group: str) -> list[tuple[str, str, str, int]]:
    """Trả danh sách (role_key, role_type, name, color_hex) theo thứ tự ưu tiên từ CAO → THẤP."""
    g = (group or "all").strip().lower()
    specs: list[tuple[str, str, str, int]] = []
    if g in ("all", "color"):
        for key, meta in COLOR_SELF_ROLES.items():
            specs.append((key, "color", str(meta["name"]), int(meta["color"])))
    if g in ("all", "level"):
        for tier in reversed(LEVEL_ROLE_TIERS):
            specs.append((str(tier["key"]), "level", str(tier["name"]), int(tier["color"])))
    if g in ("all", "game"):
        for key, meta in GAME_SELF_ROLES.items():
            specs.append((key, "game", str(meta["name"]), int(meta["color"])))
    if g in ("all", "auto"):
        specs.append((
            str(AUTO_MEMBER_ROLE["key"]),
            "auto",
            str(AUTO_MEMBER_ROLE["name"]),
            int(AUTO_MEMBER_ROLE["color"]),
        ))
    return specs


def is_color_hierarchy_valid(guild: Any, saved_map: dict[str, dict[str, str]]) -> bool:
    """Kiểm tra mọi Role Màu đang tồn tại đều nằm cao hơn mọi Role Level & Game để không bị đè màu."""
    color_positions: list[int] = []
    lower_positions: list[int] = []

    for key, meta in COLOR_SELF_ROLES.items():
        if key not in saved_map:
            continue
        role = resolve_guild_role(guild, key, str(meta["name"]), saved_map)
        if role is not None:
            color_positions.append(int(getattr(role, "position", 0) or 0))

    for tier in LEVEL_ROLE_TIERS:
        t_key = str(tier["key"])
        if t_key not in saved_map:
            continue
        role = resolve_guild_role(guild, t_key, str(tier["name"]), saved_map)
        if role is not None:
            lower_positions.append(int(getattr(role, "position", 0) or 0))

    for key, meta in GAME_SELF_ROLES.items():
        if key not in saved_map:
            continue
        role = resolve_guild_role(guild, key, str(meta["name"]), saved_map)
        if role is not None:
            lower_positions.append(int(getattr(role, "position", 0) or 0))

    if not color_positions or not lower_positions:
        return True
    return min(color_positions) > max(lower_positions)


async def arrange_managed_role_positions(
    guild: Any,
    db: Any = None,
) -> tuple[int, Optional[str]]:
    """Tự động xếp thứ tự Role (Màu Tên > Level 35..5 > Game > Thành Viên Mới) ngay dưới Role của Ayaka."""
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
    for rkey, _rtype, rname, _rcolor in _group_specs("all"):
        if rkey not in saved_map:
            continue
        role = resolve_guild_role(guild, rkey, rname, saved_map)
        if role is None:
            continue
        rid = int(getattr(role, "id", 0) or 0)
        if rid in seen_ids:
            continue
        rpos = int(getattr(role, "position", 0) or 0)
        if rpos >= bot_pos:
            continue
        seen_ids.add(rid)
        ordered_roles.append(role)

    if len(ordered_roles) < 2:
        return 0, None
    edit_fn = getattr(guild, "edit_role_positions", None)
    if not callable(edit_fn):
        return 0, None

    top_slot = max(len(ordered_roles), bot_pos - 1)
    if bot_pos - 1 < len(ordered_roles):
        top_slot = bot_pos - 1
    if top_slot < 1:
        return 0, "Role của Ayaka đang nằm quá thấp, chưa đủ khoảng trống bên dưới để sắp xếp."

    positions: dict[Any, int] = {}
    for idx, role in enumerate(ordered_roles):
        positions[role] = max(1, top_slot - idx)

    try:
        await edit_fn(positions=positions)
        return len(positions), None
    except Exception as exc:
        logger.warning(f"Không thể tự sắp xếp thứ tự Role tại {getattr(guild, 'name', guild)}: {exc}")
        return 0, f"Chưa tự sắp xếp thứ tự Role được: {str(exc)[:100]}"


async def assign_auto_member_role(
    member: Any,
    db: Any = None,
) -> Optional[Any]:
    """Tự động gắn Role 🌸 Nhà Lữ Hành khi có thành viên mới vào server (nếu đã bật auto-role)."""
    if getattr(member, "bot", False):
        return None
    guild = getattr(member, "guild", None)
    if guild is None:
        return None
    active_db = db if db is not None else db_manager
    if not hasattr(active_db, "get_guild_roles"):
        return None

    saved_map = await active_db.get_guild_roles(str(guild.id), role_type="auto")
    rkey = str(AUTO_MEMBER_ROLE["key"])
    if rkey not in saved_map:
        return None
    role = resolve_guild_role(guild, rkey, str(AUTO_MEMBER_ROLE["name"]), saved_map)
    if role is None:
        return None
    ok, _ = check_bot_role_permission(guild, role)
    if not ok:
        return None

    current_ids = {getattr(r, "id", None) for r in (getattr(member, "roles", None) or [])}
    if getattr(role, "id", None) in current_ids:
        return None
    await member.add_roles(role, reason="Ayaka Auto-Role thành viên mới")
    return role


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

    for rkey, rtype, rname, rcolor in _group_specs(group):
        role = resolve_guild_role(guild, rkey, rname, saved_map)
        if role is None:
            try:
                role = await guild.create_role(
                    name=rname,
                    color=discord.Color.default() if rcolor == 0 else discord.Color(rcolor),
                    mentionable=(rtype == "game"),
                    reason="Ayaka Role Setup (Giai đoạn 18)",
                )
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
    """Bật/tắt 1 Role nhóm game cho thành viên."""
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
        return False, f"Server chưa thiết lập Role **{meta['name']}**. Quản trị viên hãy gõ `!rolesetup game` nhé!"

    ok, err_msg = check_bot_role_permission(guild, role)
    if not ok:
        return False, err_msg

    current_roles = list(getattr(member, "roles", None) or [])
    if role in current_roles or any(getattr(r, "id", None) == getattr(role, "id", None) for r in current_roles):
        await member.remove_roles(role, reason="Ayaka Self-Role (gỡ game)")
        return True, f"Đã gỡ Role {meta['emoji']} **{role.name}** khỏi hồ sơ của cậu."
    await member.add_roles(role, reason="Ayaka Self-Role (nhận game)")
    return True, f"Đã gắn Role {meta['emoji']} **{role.name}** cho cậu rồi nha!"


async def select_color_role(
    member: Any,
    color_key: str,
    db: Any = None,
) -> tuple[bool, str]:
    """Chọn duy nhất 1 Role màu tên (tự gỡ các màu cũ trong nhóm COLOR_SELF_ROLES)."""
    guild = getattr(member, "guild", None)
    if guild is None:
        return False, "Chỉ dùng được trong máy chủ Discord."

    ok, err_msg = check_bot_role_permission(guild)
    if not ok:
        return False, err_msg

    active_db = db if db is not None else db_manager
    saved_map = await active_db.get_guild_roles(str(guild.id), role_type="color") if hasattr(active_db, "get_guild_roles") else {}
    current_roles = list(getattr(member, "roles", None) or [])
    current_ids = {getattr(r, "id", None) for r in current_roles}

    all_color_roles: dict[str, Any] = {}
    for k, meta in COLOR_SELF_ROLES.items():
        r = resolve_guild_role(guild, k, str(meta["name"]), saved_map)
        if r is not None:
            all_color_roles[k] = r

    if color_key == "clear":
        to_remove = [r for r in all_color_roles.values() if getattr(r, "id", None) in current_ids]
        if not to_remove:
            return True, "Cậu hiện chưa đeo Role màu nào cả."
        await member.remove_roles(*to_remove, reason="Ayaka Self-Role (bỏ màu)")
        return True, "🧹 Đã gỡ bỏ Role màu tên cho cậu rồi nhé!"

    meta = COLOR_SELF_ROLES.get(color_key)
    if not meta:
        return False, "Màu không hợp lệ."
    target = all_color_roles.get(color_key)
    if target is None:
        return False, f"Server chưa thiết lập Role **{meta['name']}**. Quản trị viên hãy gõ `!rolesetup color` nhé!"

    ok_t, err_t = check_bot_role_permission(guild, target)
    if not ok_t:
        return False, err_t

    if getattr(target, "id", None) in current_ids:
        await member.remove_roles(target, reason="Ayaka Self-Role (bỏ màu đang đeo)")
        return True, f"Đã gỡ màu **{target.name}** khỏi tên của cậu."

    to_remove = [
        r for k, r in all_color_roles.items()
        if k != color_key and getattr(r, "id", None) in current_ids
    ]
    if to_remove:
        await member.remove_roles(*to_remove, reason="Ayaka Self-Role (đổi màu)")
    await member.add_roles(target, reason="Ayaka Self-Role (chọn màu)")
    return True, f"🎨 Đã đổi màu tên của cậu sang **{target.name}** rồi nha!"


async def sync_member_level_roles(
    member: Any,
    level: int,
    db: Any = None,
) -> Optional[Any]:
    """Đồng bộ Role danh hiệu theo Level nếu server đã bật mapping level roles. Trả Role mới nếu vừa nhận."""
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
        await member.remove_roles(*obsolete_roles, reason="Ayaka Level Role Sync")
    if desired_role is not None and getattr(desired_role, "id", None) not in current_ids:
        await member.add_roles(desired_role, reason=f"Ayaka Level Role Sync (Lv.{level})")
        return desired_role
    return None


async def resolve_giftcode_ping_role(
    guild: Any,
    game_key: str,
    db: Any = None,
) -> Optional[Any]:
    """Tìm Role game tương ứng để tag tự động khi có Giftcode mới."""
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


def build_game_role_embed() -> discord.Embed:
    lines = [
        f"• {meta['emoji']} **{meta['name']}**"
        + (" *(tự nhận tag khi có Giftcode mới)*" if meta.get("giftcode_key") else "")
        for meta in GAME_SELF_ROLES.values()
    ]
    embed = discord.Embed(
        title="🎮 Chọn Role Nhóm Game & Sở Thích",
        description="Bấm vào nút bên dưới để **tự gắn** hoặc **gỡ** Role bất cứ lúc nào:\n\n" + "\n".join(lines),
        color=0x8ACBEB,
    )
    embed.set_footer(text="Có thể chọn nhiều Role cùng lúc • Bấm lại để gỡ")
    return embed


def build_color_role_embed() -> discord.Embed:
    lines = [f"• **{meta['name']}**" for meta in COLOR_SELF_ROLES.values()]
    embed = discord.Embed(
        title="🎨 Chọn Màu Tên Hiển Thị",
        description="Bấm vào nút màu yêu thích (mỗi lúc chỉ đeo **1 màu**, bấm lại hoặc bấm **Bỏ màu** để gỡ):\n\n" + "\n".join(lines),
        color=0xFFB7C5,
    )
    embed.set_footer(text="Màu tên hiển thị theo Role cao nhất có màu trên Discord")
    return embed


class GameRolePanelView(discord.ui.View):
    """Bảng nút Persistent cho phép thành viên tự bật/tắt Role Game."""

    def __init__(self):
        super().__init__(timeout=None)
        for idx, (key, meta) in enumerate(GAME_SELF_ROLES.items()):
            btn = discord.ui.Button(
                label=str(meta["label"]),
                emoji=str(meta["emoji"]),
                style=discord.ButtonStyle.primary if idx < 3 else discord.ButtonStyle.secondary,
                custom_id=f"ayaka:role:game:{key}",
                row=0 if idx < 3 else 1,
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


class ColorRolePanelView(discord.ui.View):
    """Bảng nút Persistent chọn duy nhất 1 màu tên hiển thị."""

    def __init__(self):
        super().__init__(timeout=None)
        for idx, (key, meta) in enumerate(COLOR_SELF_ROLES.items()):
            btn = discord.ui.Button(
                label=str(meta["label"]),
                emoji=str(meta["emoji"]),
                style=discord.ButtonStyle.secondary,
                custom_id=f"ayaka:role:color:{key}",
                row=0 if idx < 3 else 1,
            )
            btn.callback = self._make_callback(key)
            self.add_item(btn)

        clear_btn = discord.ui.Button(
            label="Bỏ màu",
            emoji="🧹",
            style=discord.ButtonStyle.danger,
            custom_id="ayaka:role:color:clear",
            row=2,
        )
        clear_btn.callback = self._make_callback("clear")
        self.add_item(clear_btn)

    @staticmethod
    def _make_callback(color_key: str):
        async def callback(interaction: discord.Interaction):
            if not isinstance(interaction.user, discord.Member):
                await interaction.response.send_message("Chỉ dùng được trong máy chủ Discord thôi cậu nhé!", ephemeral=True)
                return
            _, msg = await select_color_role(interaction.user, color_key)
            await interaction.response.send_message(msg, ephemeral=True)

        return callback


class RoleCog(commands.Cog):
    """Quản lý hệ thống Self-Role (Game / Màu tên) và Role Danh hiệu theo Level."""

    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        if callable(getattr(self.bot, "add_view", None)):
            self.bot.add_view(GameRolePanelView())
            self.bot.add_view(ColorRolePanelView())

    async def sync_member_level_roles(self, member: discord.Member, level: int) -> Optional[discord.Role]:
        return await sync_member_level_roles(member, level, db=db_manager)

    async def _can_manage_roles(self, ctx) -> bool:
        if not ctx.guild:
            await ctx.reply("🌸 Lệnh này chỉ dùng trong máy chủ Discord thôi cậu nhé!")
            return False
        if ctx.author.guild_permissions.manage_roles or await self.bot.is_owner(ctx.author):
            return True
        await ctx.reply("❌ Cậu cần quyền **Manage Roles (Quản lý Vai trò)** hoặc là chủ bot để chạy lệnh này.")
        return False

    @commands.command(name="rolesetup", aliases=["setuprole", "taorole"])
    async def role_setup(self, ctx, group: str = "all"):
        """Tự động tạo/gắn Role theo nhóm: `!rolesetup [all|game|color|level|auto]`."""
        if not await self._can_manage_roles(ctx):
            return
        g = (group or "all").strip().lower()
        if g not in ("all", "game", "color", "level", "auto"):
            await ctx.reply("🏷️ Nhóm hợp lệ: `!rolesetup all`, `game`, `color`, `level` hoặc `auto`.")
            return

        async with ctx.typing():
            resolved, warnings = await ensure_roles_exist(ctx.guild, g, db=db_manager)

        if not resolved and warnings:
            await ctx.reply("❌ " + "\n".join(warnings))
            return

        role_lines = ", ".join(r.mention for r in resolved.values())
        warn_txt = ("\n\n⚠️ **Lưu ý:**\n" + "\n".join(f"• {w}" for w in warnings)) if warnings else ""
        embed = discord.Embed(
            title=f"✅ Đã Thiết Lập Role ({g.upper()})",
            description=(
                f"Đã tạo/liên kết **{len(resolved)} Role** và tự xếp thứ tự **Màu Tên > Level > Game > Thành Viên**:\n{role_lines}\n\n"
                "💡 *Gõ **`!syncallroles`** để gắn `🌸 Nhà Lữ Hành` & đồng bộ Role Level cho toàn bộ thành viên hiện có!*"
                f"{warn_txt}"
            ),
            color=0x7ED6A8,
        )
        await ctx.reply(embed=embed)

        if g in ("all", "game"):
            await ctx.send(embed=build_game_role_embed(), view=GameRolePanelView())
        if g in ("all", "color"):
            await ctx.send(embed=build_color_role_embed(), view=ColorRolePanelView())

    @commands.command(name="rolesort", aliases=["sapxeprole"])
    async def role_sort(self, ctx):
        """Tự động sắp xếp thứ tự Role (Màu Tên > Level > Game > Thành Viên) ngay dưới Ayaka."""
        if not await self._can_manage_roles(ctx):
            return
        moved, err_msg = await arrange_managed_role_positions(ctx.guild, db=db_manager)
        if err_msg:
            await ctx.reply(f"⚠️ {err_msg}")
            return
        await ctx.reply(f"✅ Đã tự động sắp xếp **{moved} Role** theo thứ tự chống đè màu: **Màu Tên > Level (35→5) > Game > Thành Viên Mới**!")

    @commands.command(name="syncallroles", aliases=["syncmembers", "dongbotatca"])
    async def sync_all_roles(self, ctx):
        """Gắn Auto-Role 🌸 Nhà Lữ Hành & đồng bộ Role Level cho tất cả thành viên hiện tại."""
        if not await self._can_manage_roles(ctx):
            return
        ok, perm_msg = check_bot_role_permission(ctx.guild)
        if not ok:
            await ctx.reply(f"❌ {perm_msg}")
            return
        saved = await db_manager.get_guild_roles(str(ctx.guild.id))
        if not saved:
            await ctx.reply("ℹ️ Server chưa cấu hình Role nào. Hãy gõ `!rolesetup all` trước nhé!")
            return

        auto_added = 0
        level_updated = 0
        async with ctx.typing():
            for member in list(getattr(ctx.guild, "members", None) or []):
                if getattr(member, "bot", False):
                    continue
                try:
                    got_auto = await assign_auto_member_role(member, db=db_manager)
                    if got_auto is not None:
                        auto_added += 1
                    stats = await db_manager.get_user_stats(str(member.id))
                    lvl = int((stats or {}).get("level") or 1)
                    got_lvl = await sync_member_level_roles(member, lvl, db=db_manager)
                    if got_lvl is not None:
                        level_updated += 1
                except Exception as err:
                    logger.warning(f"Lỗi đồng bộ Role cho {member}: {err}")

        await ctx.reply(
            f"✅ Đã đồng bộ xong Role cho toàn bộ thành viên!\n"
            f"• Auto-Role (`{AUTO_MEMBER_ROLE['name']}`): **+{auto_added}** thành viên\n"
            f"• Role Danh hiệu Level: **+{level_updated}** thành viên được cập nhật"
        )

    @commands.command(name="rolepanel", aliases=["bangrole", "chonrole"])
    async def role_panel(self, ctx, group: str = "all"):
        """Gửi lại bảng nút bấm tự chọn Role Game / Role Màu vào kênh hiện tại."""
        if not ctx.guild:
            await ctx.reply("🌸 Lệnh này chỉ dùng trong máy chủ Discord thôi cậu nhé!")
            return
        g = (group or "all").strip().lower()
        if g not in ("all", "game", "color"):
            await ctx.reply("🏷️ Dùng: `!rolepanel [all|game|color]`.")
            return
        if g in ("all", "game"):
            await ctx.send(embed=build_game_role_embed(), view=GameRolePanelView())
        if g in ("all", "color"):
            await ctx.send(embed=build_color_role_embed(), view=ColorRolePanelView())

    @commands.command(name="rolestatus", aliases=["xemrole", "roles"])
    async def role_status(self, ctx):
        """Kiểm tra trạng thái quyền Role của Ayaka và các Role đang liên kết."""
        if not ctx.guild:
            await ctx.reply("🌸 Lệnh này chỉ dùng trong máy chủ Discord thôi cậu nhé!")
            return
        ok, msg = check_bot_role_permission(ctx.guild)
        perm_line = "✅ Đã bật `Manage Roles`" if ok else f"❌ {msg}"
        top_role = getattr(ctx.guild.me, "top_role", None)
        saved_map = await db_manager.get_guild_roles(str(ctx.guild.id))
        order_ok = is_color_hierarchy_valid(ctx.guild, saved_map)
        order_line = "✅ Chuẩn (Màu nằm trên Level & Game)" if order_ok else "⚠️ Chưa chuẩn — gõ `!rolesort` để tự xếp lại"

        def _fmt_group(items: list[tuple[str, str]]) -> str:
            out = []
            for k, name in items:
                role = resolve_guild_role(ctx.guild, k, name, saved_map) if k in saved_map else None
                out.append(f"• {role.mention}" if role else f"• *{name} (chưa setup)*")
            return "\n".join(out)

        embed = discord.Embed(
            title=f"🏷️ Trạng Thái Hệ Thống Role — {ctx.guild.name}",
            description=(
                f"**Quyền bot:** {perm_line}\n"
                f"**Role cao nhất của Ayaka:** {top_role.mention if top_role else 'Không rõ'}\n"
                f"**Thứ tự chống đè màu:** {order_line}"
            ),
            color=0x8ACBEB,
        )
        embed.add_field(
            name="🎨 Role Màu Tên (Ưu tiên cao nhất)",
            value=_fmt_group([(k, m["name"]) for k, m in COLOR_SELF_ROLES.items()]),
            inline=False,
        )
        embed.add_field(
            name="🏅 Role Danh Hiệu Theo Level",
            value=_fmt_group([(t["key"], f"{t['name']} (Lv.{t['min_level']}+)") for t in LEVEL_ROLE_TIERS]),
            inline=False,
        )
        embed.add_field(
            name="🎮 Role Game (tag Giftcode tự động)",
            value=_fmt_group([(k, m["name"]) for k, m in GAME_SELF_ROLES.items()]),
            inline=False,
        )
        embed.add_field(
            name="🌸 Auto-Role Thành Viên Mới",
            value=_fmt_group([(str(AUTO_MEMBER_ROLE["key"]), str(AUTO_MEMBER_ROLE["name"]))]),
            inline=False,
        )
        embed.set_footer(text="!rolesetup [all|game|color|level|auto] • !rolesort • !syncallroles • !myrole")
        await ctx.reply(embed=embed)

    @commands.command(name="myrole", aliases=["dongborole", "levelrole"])
    async def my_role(self, ctx):
        """Tự đồng bộ Role danh hiệu theo Level hiện tại của cậu."""
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            await ctx.reply("🌸 Lệnh này chỉ dùng trong máy chủ Discord thôi cậu nhé!")
            return
        stats = await db_manager.get_user_stats(str(ctx.author.id))
        lvl = int((stats or {}).get("level") or 1)
        saved = await db_manager.get_guild_roles(str(ctx.guild.id), role_type="level")
        if not saved:
            await ctx.reply("ℹ️ Server chưa bật Role danh hiệu theo Level. Quản trị viên có thể gõ `!rolesetup level` nhé!")
            return
        new_role = await sync_member_level_roles(ctx.author, lvl, db=db_manager)
        tier = pick_level_tier_for_level(lvl)
        if new_role:
            await ctx.reply(f"🏅 Đã cập nhật danh hiệu **Cấp {lvl}** của cậu thành {new_role.mention}!")
        elif tier:
            await ctx.reply(f"✅ Danh hiệu **Cấp {lvl}** (**{tier['name']}**) của cậu đã đồng bộ sẵn rồi!")
        else:
            await ctx.reply(f"🌱 Cậu đang ở **Cấp {lvl}** — đạt **Cấp 5** sẽ nhận danh hiệu đầu tiên nhé!")

    @commands.command(name="rolereset", aliases=["resetrole"])
    async def role_reset(self, ctx, group: str = "all"):
        """Gỡ liên kết Role trong DB (KHÔNG xóa Role trong Discord): `!rolereset [all|game|color|level|auto]`."""
        if not await self._can_manage_roles(ctx):
            return
        g = (group or "all").strip().lower()
        if g not in ("all", "game", "color", "level", "auto"):
            await ctx.reply("🏷️ Nhóm hợp lệ: `!rolereset [all|game|color|level|auto]`.")
            return
        rtype = None if g == "all" else g
        deleted = await db_manager.clear_guild_roles(str(ctx.guild.id), role_type=rtype)
        await ctx.reply(f"🗑️ Đã xóa **{deleted}** liên kết Role (`{g}`) khỏi cơ sở dữ liệu (các Role gốc trong Discord vẫn giữ nguyên).")


async def setup(bot):
    await bot.add_cog(RoleCog(bot))
