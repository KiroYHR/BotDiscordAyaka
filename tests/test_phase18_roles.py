"""Unit tests cho Giai đoạn 18 (Bản Tinh Gọn): Role Phòng Trà, Max Lv.10 👑, Đổi Danh Hiệu, Khóa Kênh, Kênh Thoại & Bảo Mật Dashboard."""

import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp.test_utils import AioHTTPTestCase
import discord

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from cogs.level_cog import render_rank_card
from cogs.role_cog import (
    CLONE_ROLE,
    GAME_SELF_ROLES,
    LEGACY_LEVEL_ROLE_NAMES,
    STAFF_ROLES,
    _group_specs,
    arrange_managed_role_positions,
    check_bot_role_permission,
    cleanup_legacy_level_roles,
    configure_readonly_announcement_channels,
    ensure_roles_exist,
    pick_level_tier_for_level,
    setup_voice_categories,
    sync_member_level_roles,
    toggle_game_role,
    validate_custom_title,
)
from cogs.server_cog import ServerCog
from core import config
from data.database import AyakaDatabase
from data.shop_items import LEVEL_ACHIEVEMENTS, MAX_LEVEL, TITLE_CHANGE_PRICE, get_level_achievement
from web.web_dashboard import WebDashboard


class _FakeRole:
    def __init__(self, role_id: int, name: str, position: int):
        self.id = role_id
        self.name = name
        self.position = position
        self.mention = f"<@&{role_id}>"

    def __hash__(self):
        return hash(self.id)

    def __eq__(self, other):
        return isinstance(other, _FakeRole) and self.id == other.id


def _make_guild_and_member(manage_roles: bool = True, manage_channels: bool = True, bot_pos: int = 20, extra_roles=None):
    roles = list(extra_roles or [])
    by_id = {r.id: r for r in roles}
    bot_top = _FakeRole(9999, "Ayaka", bot_pos)
    me = SimpleNamespace(
        id=1,
        guild_permissions=SimpleNamespace(manage_roles=manage_roles, manage_channels=manage_channels),
        top_role=bot_top,
    )
    guild = SimpleNamespace(
        id=100,
        name="Phòng Trà Inazuma",
        owner_id=777,
        me=me,
        default_role=_FakeRole(100, "@everyone", 0),
        roles=roles,
        text_channels=[],
        voice_channels=[],
        categories=[],
        get_role=lambda rid: by_id.get(int(rid)),
    )
    member = SimpleNamespace(id=42, guild=guild, roles=[])

    async def add_roles(*to_add, reason=None):
        for r in to_add:
            if r not in member.roles:
                member.roles.append(r)

    async def remove_roles(*to_rem, reason=None):
        rem_ids = {r.id for r in to_rem}
        member.roles = [r for r in member.roles if r.id not in rem_ids]

    member.add_roles = AsyncMock(side_effect=add_roles)
    member.remove_roles = AsyncMock(side_effect=remove_roles)
    return guild, member


class TestPhase18LeanRolesAndTitles(unittest.IsolatedAsyncioTestCase):
    async def test_lean_role_names_and_crud(self):
        self.assertEqual(
            [GAME_SELF_ROLES[k]["name"] for k in ("game_genshin", "game_hkrpg", "game_nap", "game_minecraft")],
            ["Nhà Lữ Hành", "Nhà Khai Phá", "Người Kết Nối", "Minecraft"],
        )
        self.assertIn("Chủ Phòng Trà", STAFF_ROLES["staff_owner"]["name"])
        self.assertIn("Quản Lý Phòng Trà", STAFF_ROLES["staff_manager"]["name"])
        self.assertIn("Clone", CLONE_ROLE["name"])

        db = AyakaDatabase()
        db.pool = None
        await db.set_guild_role("100", "game_genshin", "1001", "game")
        await db.set_guild_role("100", "misc_clone", "2001", "clone")
        self.assertEqual(len(await db.get_guild_roles("100")), 2)
        self.assertEqual(list((await db.get_guild_roles("100", "game")).keys()), ["game_genshin"])
        self.assertTrue(await db.delete_guild_role("100", "misc_clone"))
        self.assertEqual(await db.clear_guild_roles("100", "game"), 1)

    def test_check_bot_role_permission_and_hierarchy(self):
        high_role = _FakeRole(10, "Chủ Phòng Trà", 25)
        low_role = _FakeRole(11, "Nhà Lữ Hành", 5)

        no_perm_guild, _ = _make_guild_and_member(manage_roles=False, bot_pos=20, extra_roles=[low_role])
        ok, msg = check_bot_role_permission(no_perm_guild, low_role)
        self.assertFalse(ok)
        self.assertIn("Manage Roles", msg)

        guild, _ = _make_guild_and_member(manage_roles=True, bot_pos=20, extra_roles=[high_role, low_role])
        self.assertFalse(check_bot_role_permission(guild, high_role)[0])
        self.assertTrue(check_bot_role_permission(guild, low_role)[0])

    async def test_toggle_game_role_and_giftcode_ping(self):
        db = AyakaDatabase()
        db.pool = None
        r_gs = _FakeRole(501, "Nhà Lữ Hành", 5)
        code_ch = MagicMock(spec=discord.TextChannel)
        code_ch.id = 888
        code_ch.name = "code-game"
        code_ch.permissions_for = MagicMock(return_value=SimpleNamespace(send_messages=True))
        code_ch.send = AsyncMock()

        guild, member = _make_guild_and_member(extra_roles=[r_gs])
        guild.text_channels = [code_ch]
        await db.set_guild_role(str(guild.id), "game_genshin", str(r_gs.id), "game")

        ok_on, _ = await toggle_game_role(member, "game_genshin", db=db)
        self.assertTrue(ok_on)
        self.assertIn(r_gs, member.roles)
        ok_off, _ = await toggle_game_role(member, "game_genshin", db=db)
        self.assertTrue(ok_off)
        self.assertNotIn(r_gs, member.roles)

        await db.mark_giftcodes_seen("genshin", ["OLD1"])
        cog = object.__new__(ServerCog)
        cog.bot = SimpleNamespace(guilds=[guild])
        cog._http_session = None
        cog._get_http_session = AsyncMock(return_value=MagicMock())

        async def fake_fetch(_session, game_key):
            return [{"code": "OLD1", "rewards": "x"}, {"code": "NEWCODE", "rewards": "60 Primogems"}] if game_key == "genshin" else []

        with patch("cogs.server_cog.fetch_giftcodes", side_effect=fake_fetch):
            found = await cog.poll_new_giftcodes(db=db)
            self.assertIn("genshin", found)
            _, kwargs = code_ch.send.await_args
            self.assertIn("<@&501>", kwargs.get("content", ""))

    async def test_max_level_10_achievements_sort_and_rank_card_crown(self):
        self.assertEqual(MAX_LEVEL, 10)
        self.assertIsNone(get_level_achievement(1))
        self.assertEqual(pick_level_tier_for_level(2)["key"], "ach_lv2")
        self.assertEqual(pick_level_tier_for_level(5)["key"], "ach_lv5")
        self.assertEqual(pick_level_tier_for_level(8)["key"], "ach_lv8")
        self.assertEqual(pick_level_tier_for_level(10)["key"], "ach_lv10")
        self.assertEqual(pick_level_tier_for_level(10)["name"], "👑 Đỉnh Phong Phòng Trà")
        self.assertEqual(pick_level_tier_for_level(99)["key"], "ach_lv10")

        # _group_specs("all") chỉ trả 7 Role quản lý (không tạo 4 Role mốc Level thừa)
        all_specs = _group_specs("all")
        self.assertEqual(len(all_specs), 7)
        self.assertTrue(all(s["type"] != "level" for s in all_specs))

        png = render_rank_card(
            avatar_bytes=None,
            display_name="Kiro",
            username="kiro",
            rank_str="#1",
            level=10,
            exp=3000,
            exp_in_level=0,
            exp_needed=1,
            primogems=1600,
            theme_id="ayaka",
            pet_id="",
            custom_title="Kiếm Khách Bạch Hạc",
        )
        self.assertTrue(png.startswith(b"\x89PNG"))

        db = AyakaDatabase()
        db.pool = None
        roles = [
            _FakeRole(1, GAME_SELF_ROLES["game_genshin"]["name"], 5),
            _FakeRole(2, GAME_SELF_ROLES["game_hkrpg"]["name"], 6),
            _FakeRole(3, GAME_SELF_ROLES["game_nap"]["name"], 7),
            _FakeRole(4, GAME_SELF_ROLES["game_minecraft"]["name"], 8),
            _FakeRole(5, CLONE_ROLE["name"], 9),
        ]
        guild, member = _make_guild_and_member(bot_pos=20, extra_roles=roles)
        await db.set_guild_role(str(guild.id), "game_genshin", "1", "game")
        await db.set_guild_role(str(guild.id), "game_hkrpg", "2", "game")
        await db.set_guild_role(str(guild.id), "game_nap", "3", "game")
        await db.set_guild_role(str(guild.id), "game_minecraft", "4", "game")
        await db.set_guild_role(str(guild.id), "misc_clone", "5", "clone")

        captured = {}
        guild.edit_role_positions = AsyncMock(side_effect=lambda positions: captured.update(positions))
        moved, err = await arrange_managed_role_positions(guild, db=db)
        self.assertIsNone(err)
        self.assertEqual(moved, 5)
        self.assertGreater(captured[roles[0]], captured[roles[3]])  # Genshin > Minecraft
        self.assertGreater(captured[roles[3]], captured[roles[4]])  # Minecraft > Clone

        # Level milestones không gắn Role Discord nữa
        self.assertIsNone(await sync_member_level_roles(member, 10, db=db))
        self.assertEqual(member.roles, [])

    async def test_ensure_roles_and_cleanup_legacy_level_roles(self):
        db = AyakaDatabase()
        db.pool = None

        created_roles = []
        guild, _ = _make_guild_and_member(bot_pos=30)

        async def fake_create_role(**kwargs):
            r = _FakeRole(3000 + len(created_roles), kwargs["name"], 1)
            r.delete = AsyncMock()
            created_roles.append(r)
            guild.roles.append(r)
            return r

        guild.create_role = AsyncMock(side_effect=fake_create_role)
        guild.edit_role_positions = AsyncMock()
        resolved, warnings = await ensure_roles_exist(guild, "all", db=db)
        self.assertEqual(warnings, [])
        self.assertEqual(len(resolved), 7)
        self.assertTrue(all(not k.startswith("ach_") for k in resolved))

        # Thêm 4 Role level cũ + 1 Role danh hiệu cá nhân (!title)
        legacy_roles = []
        for idx, name in enumerate(LEGACY_LEVEL_ROLE_NAMES):
            lr = _FakeRole(4000 + idx, name, 2 + idx)
            lr.delete = AsyncMock()
            legacy_roles.append(lr)
            guild.roles.append(lr)
        custom_title_role = _FakeRole(5000, "Kiếm Khách Sương Hoa", 10)
        custom_title_role.delete = AsyncMock()
        guild.roles.append(custom_title_role)
        await db.set_guild_role(str(guild.id), "ach_lv10", str(legacy_roles[0].id), "level")

        deleted, errs = await cleanup_legacy_level_roles(guild, db=db)
        self.assertEqual(errs, [])
        self.assertEqual(len(deleted), 4)
        for lr in legacy_roles:
            lr.delete.assert_awaited_once()
        custom_title_role.delete.assert_not_awaited()
        self.assertEqual(await db.get_guild_roles(str(guild.id), role_type="level"), {})

    async def test_custom_title_validation_and_cost_rules(self):
        self.assertFalse(validate_custom_title("Admin Tối Cao")[0])
        self.assertFalse(validate_custom_title("Chủ Phòng Trà")[0])
        self.assertFalse(validate_custom_title("phim sex 18+")[0])
        self.assertTrue(validate_custom_title("Kiếm Khách Sương Hoa")[0])

        db = AyakaDatabase()
        db.pool = None
        # Lv.10 -> miễn phí
        db._ram_users["u_max"] = {"user_id": "u_max", "level": 10, "exp": 3000, "primogems": 0, "title_tickets": 0}
        res_free = await db.consume_title_change_and_save("u_max", "Bạch Hạc")
        self.assertTrue(res_free["success"])
        self.assertEqual(res_free["cost_mode"], "max_level_free")

        # < Lv.10 có vé -> trừ vé
        db._ram_users["u_tkt"] = {"user_id": "u_tkt", "level": 5, "exp": 500, "primogems": 100, "title_tickets": 1}
        res_tkt = await db.consume_title_change_and_save("u_tkt", "Phong Lữ")
        self.assertTrue(res_tkt["success"])
        self.assertEqual(res_tkt["cost_mode"], "ticket")
        self.assertEqual(db._ram_users["u_tkt"]["title_tickets"], 0)

        # < Lv.10 không vé nhưng đủ 1.600 💎 -> trừ 1.600 💎
        db._ram_users["u_primo"] = {"user_id": "u_primo", "level": 3, "exp": 200, "primogems": TITLE_CHANGE_PRICE + 40, "title_tickets": 0}
        res_p = await db.consume_title_change_and_save("u_primo", "Du Ca")
        self.assertTrue(res_p["success"])
        self.assertEqual(res_p["cost_mode"], "primogems")
        self.assertEqual(res_p["balance"], 40)

        # Không đủ tiền & chưa max -> từ chối
        res_fail = await db.consume_title_change_and_save("u_primo", "Thử Lại")
        self.assertFalse(res_fail["success"])

    async def test_readonly_channels_and_voice_categories_setup(self):
        db = AyakaDatabase()
        db.pool = None
        news_ch = MagicMock(spec=discord.TextChannel)
        news_ch.id = 10
        news_ch.name = "bản-tin-hiệp-hội-yashiro"
        news_ch.mention = "<#10>"
        news_ch.permissions_for = MagicMock(return_value=SimpleNamespace(send_messages=True))
        news_ch.set_permissions = AsyncMock()

        code_ch = MagicMock(spec=discord.TextChannel)
        code_ch.id = 11
        code_ch.name = "code-game"
        code_ch.mention = "<#11>"
        code_ch.permissions_for = MagicMock(return_value=SimpleNamespace(send_messages=True))
        code_ch.set_permissions = AsyncMock()

        guild, _ = _make_guild_and_member()
        guild.text_channels = [news_ch, code_ch]

        locked, errs = await configure_readonly_announcement_channels(guild, db=db)
        self.assertEqual(errs, [])
        self.assertEqual(len(locked), 2)
        for ch in (news_ch, code_ch):
            # Lần 1: default_role send_messages=False; lần cuối: guild.me send_messages=True
            first_call = ch.set_permissions.await_args_list[0]
            self.assertFalse(first_call.kwargs["overwrite"].send_messages)
            last_call = ch.set_permissions.await_args_list[-1]
            self.assertTrue(last_call.kwargs["overwrite"].send_messages)

        # Voice categories idempotent + rename Phòng Minecraft + gỡ Phòng HoYoverse + clean_legacy
        created_cats = []
        created_vcs = []

        def _make_vc(vid, name, category, members=None):
            vc = SimpleNamespace(
                id=vid,
                name=name,
                category=category,
                category_id=category.id,
                members=list(members or []),
            )

            async def _edit(**kwargs):
                if "name" in kwargs:
                    vc.name = kwargs["name"]

            async def _delete(reason=None):
                if vc in guild.voice_channels:
                    guild.voice_channels.remove(vc)

            vc.edit = AsyncMock(side_effect=_edit)
            vc.delete = AsyncMock(side_effect=_delete)
            return vc

        async def fake_create_cat(name, reason=None):
            c = SimpleNamespace(id=1000 + len(created_cats), name=name)
            created_cats.append(c)
            guild.categories.append(c)
            return c

        async def fake_create_vc(name, category=None, user_limit=0, reason=None):
            v = _make_vc(2000 + len(created_vcs), name, category)
            created_vcs.append(v)
            guild.voice_channels.append(v)
            return v

        # Kênh riêng của user ("Lẩu Bánh Kem") không bao giờ được đụng tới
        user_cat = SimpleNamespace(id=900, name="Kênh Thoại")
        lau_banh_kem = _make_vc(901, "Lẩu Bánh Kem", user_cat)
        guild.categories.append(user_cat)
        guild.voice_channels.append(lau_banh_kem)

        guild.create_category = AsyncMock(side_effect=fake_create_cat)
        guild.create_voice_channel = AsyncMock(side_effect=fake_create_vc)
        srv_cog = SimpleNamespace(hub_channels={str(guild.id): "7001"})
        bot = SimpleNamespace(get_cog=lambda name: srv_cog if name == "ServerCog" else None)

        c1, e1 = await setup_voice_categories(guild, bot=bot, db=db)
        self.assertEqual(e1, [])
        self.assertEqual(len(created_cats), 2)
        self.assertEqual(len(created_vcs), 6)
        self.assertEqual(
            [v.name for v in created_vcs],
            [
                "🎵 Phòng Nghe Nhạc",
                "🍵 Sảnh Trà Trò Chuyện",
                "🌍 Genshin Impact",
                "🚂 Honkai: Star Rail",
                "📼 Zenless Zone Zero",
                "⛏️ Minecraft",
            ],
        )
        self.assertTrue(len(c1) >= 8)

        # Chạy lần 2 không tạo trùng
        c2, e2 = await setup_voice_categories(guild, bot=bot, db=db)
        self.assertEqual(e2, [])
        self.assertEqual(c2, [])

        # Kiểm thử nâng cấp phòng cũ: đổi tên "⛏️ Phòng Minecraft", gỡ "🌍 Phòng HoYoverse" trống, giữ phòng có người, dọn clean_legacy
        music_cat = created_cats[0]
        game_cat = created_cats[1]
        # Gỡ phòng mới Minecraft để mô phỏng trạng thái server cũ chỉ có "⛏️ Phòng Minecraft"
        mc_new = next(v for v in guild.voice_channels if v.name == "⛏️ Minecraft")
        guild.voice_channels.remove(mc_new)
        old_mc = _make_vc(7002, "⛏️ Phòng Minecraft", game_cat)
        old_hoyo_empty = _make_vc(7003, "🌍 Phòng HoYoverse", game_cat)
        old_hub = _make_vc(7001, "➕ Tạo Phòng Thoại", music_cat)
        old_afk_busy = _make_vc(7004, "🔇 Treo Máy (AFK)", game_cat, members=[SimpleNamespace(id=123)])
        guild.voice_channels.extend([old_mc, old_hoyo_empty, old_hub, old_afk_busy])

        c3, e3 = await setup_voice_categories(guild, bot=bot, db=db, clean_legacy=True)
        self.assertEqual(old_mc.name, "⛏️ Minecraft")
        old_mc.edit.assert_awaited_once()
        old_hoyo_empty.delete.assert_awaited_once()
        old_hub.delete.assert_awaited_once()
        old_afk_busy.delete.assert_not_awaited()
        lau_banh_kem.delete.assert_not_awaited()
        self.assertNotIn(str(guild.id), srv_cog.hub_channels)
        self.assertTrue(any("🔇 Treo Máy (AFK)" in err for err in e3))
        self.assertTrue(any("Đổi tên" in line for line in c3))

        # Kiểm tra "🌍 Phòng HoYoverse" đang có người thì KHÔNG xóa
        old_hoyo_busy = _make_vc(7005, "🌍 Phòng HoYoverse", game_cat, members=[SimpleNamespace(id=456)])
        guild.voice_channels.append(old_hoyo_busy)
        _, e4 = await setup_voice_categories(guild, bot=bot, db=db, clean_legacy=False)
        old_hoyo_busy.delete.assert_not_awaited()
        self.assertTrue(any("🌍 Phòng HoYoverse" in err for err in e4))


class TestWebDashboardOwnerSecurity(AioHTTPTestCase):
    async def get_application(self):
        guild, _ = _make_guild_and_member()
        guild.owner_id = 777
        self.bot = SimpleNamespace(
            guilds=[guild],
            owner_id=777,
            user=SimpleNamespace(name="Kamisato Ayaka"),
            latency=0.042,
            cogs={"role_cog": object()},
            users=[],
        )
        self.dash = WebDashboard(self.bot)
        return self.dash.app

    async def test_system_info_hidden_from_guests_and_impostor_kiro_username(self):
        with patch.object(config, "DISCORD_OWNER_ID", "777"):
            # 1) Chưa đăng nhập
            r_guest = await self.client.request("GET", "/api/status")
            self.assertEqual(r_guest.status, 200)
            guest_data = await r_guest.json()
            self.assertFalse(guest_data["is_owner"])
            for secret_key in ("cpu_percent", "ram_used_mb", "ram_percent", "db_connected", "cogs_count", "airi_bridge_enabled", "latency"):
                self.assertNotIn(secret_key, guest_data)

            # 2) Kẻ giả danh đặt tên "Kiro" nhưng khác Discord User ID (999999 != 777)
            fake_session = {
                "user_id": "999999",
                "discord_data": {"username": "Kiro", "global_name": "Kiro"},
            }
            with patch("web.web_dashboard.db_manager.get_session", AsyncMock(return_value=fake_session)):
                r_me_imp = await self.client.request("GET", "/api/me", cookies={"session_token": "imp"})
                me_imp = await r_me_imp.json()
                self.assertFalse(me_imp["is_owner"])

                r_stat_imp = await self.client.request("GET", "/api/status", cookies={"session_token": "imp"})
                stat_imp = await r_stat_imp.json()
                self.assertFalse(stat_imp["is_owner"])
                self.assertNotIn("cpu_percent", stat_imp)
                self.assertNotIn("ram_used_mb", stat_imp)

            # 3) Đúng tài khoản Kiro thật (User ID = 777)
            real_session = {
                "user_id": "777",
                "discord_data": {"username": "Kiro", "global_name": "Kiro"},
            }
            with patch("web.web_dashboard.db_manager.get_session", AsyncMock(return_value=real_session)), \
                    patch("web.web_dashboard.db_manager.get_user_profile", AsyncMock(return_value={"level": 10, "exp": 3000, "primogems": 0})):
                r_me_ok = await self.client.request("GET", "/api/me", cookies={"session_token": "ok"})
                me_ok = await r_me_ok.json()
                self.assertTrue(me_ok["is_owner"])
                self.assertEqual(me_ok["max_level"], 10)
                self.assertEqual(me_ok["achievement"]["name"], "👑 Đỉnh Phong Phòng Trà")

                r_stat_ok = await self.client.request("GET", "/api/status", cookies={"session_token": "ok"})
                stat_ok = await r_stat_ok.json()
                self.assertTrue(stat_ok["is_owner"])
                self.assertIn("cpu_percent", stat_ok)
                self.assertIn("ram_used_mb", stat_ok)
                self.assertIn("db_connected", stat_ok)


if __name__ == "__main__":
    unittest.main()
