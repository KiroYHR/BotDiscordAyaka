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
    LEVEL_ROLE_TIERS,
    STAFF_ROLES,
    arrange_managed_role_positions,
    check_bot_role_permission,
    configure_readonly_announcement_channels,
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
        self.assertEqual(pick_level_tier_for_level(99)["key"], "ach_lv10")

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
            _FakeRole(1, LEVEL_ROLE_TIERS[0]["name"], 1),
            _FakeRole(2, LEVEL_ROLE_TIERS[3]["name"], 2),
            _FakeRole(3, GAME_SELF_ROLES["game_genshin"]["name"], 8),
            _FakeRole(4, CLONE_ROLE["name"], 9),
        ]
        guild, member = _make_guild_and_member(bot_pos=20, extra_roles=roles)
        await db.set_guild_role(str(guild.id), "ach_lv2", "1", "level")
        await db.set_guild_role(str(guild.id), "ach_lv10", "2", "level")
        await db.set_guild_role(str(guild.id), "game_genshin", "3", "game")
        await db.set_guild_role(str(guild.id), "misc_clone", "4", "clone")

        captured = {}
        guild.edit_role_positions = AsyncMock(side_effect=lambda positions: captured.update(positions))
        moved, err = await arrange_managed_role_positions(guild, db=db)
        self.assertIsNone(err)
        self.assertEqual(moved, 4)
        self.assertGreater(captured[roles[1]], captured[roles[0]])  # Lv.10 > Lv.2
        self.assertGreater(captured[roles[0]], captured[roles[2]])  # Lv.2 > Game
        self.assertGreater(captured[roles[2]], captured[roles[3]])  # Game > Clone

        got2 = await sync_member_level_roles(member, 2, db=db)
        self.assertIs(got2, roles[0])
        got10 = await sync_member_level_roles(member, 10, db=db)
        self.assertIs(got10, roles[1])
        self.assertNotIn(roles[0], member.roles)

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

        # Voice categories idempotent
        created_cats = []
        created_vcs = []

        async def fake_create_cat(name, reason=None):
            c = SimpleNamespace(id=1000 + len(created_cats), name=name)
            created_cats.append(c)
            guild.categories.append(c)
            return c

        async def fake_create_vc(name, category=None, user_limit=0, reason=None):
            v = SimpleNamespace(id=2000 + len(created_vcs), name=name, category=category, category_id=category.id)
            created_vcs.append(v)
            guild.voice_channels.append(v)
            return v

        guild.create_category = AsyncMock(side_effect=fake_create_cat)
        guild.create_voice_channel = AsyncMock(side_effect=fake_create_vc)
        srv_cog = SimpleNamespace(hub_channels={})
        bot = SimpleNamespace(get_cog=lambda name: srv_cog if name == "ServerCog" else None)

        c1, e1 = await setup_voice_categories(guild, bot=bot, db=db)
        self.assertEqual(e1, [])
        self.assertEqual(len(created_cats), 2)
        self.assertEqual(len(created_vcs), 6)
        self.assertIn(str(guild.id), srv_cog.hub_channels)
        self.assertTrue(len(c1) >= 8)

        # Chạy lần 2 không tạo trùng
        c2, e2 = await setup_voice_categories(guild, bot=bot, db=db)
        self.assertEqual(e2, [])
        self.assertEqual(c2, [])
        self.assertEqual(len(created_cats), 2)
        self.assertEqual(len(created_vcs), 6)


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
            with patch("web.web_dashboard.db_manager.get_session", AsyncMock(return_value=real_session)):
                r_me_ok = await self.client.request("GET", "/api/me", cookies={"session_token": "ok"})
                me_ok = await r_me_ok.json()
                self.assertTrue(me_ok["is_owner"])
                self.assertEqual(me_ok["max_level"], 10)

                r_stat_ok = await self.client.request("GET", "/api/status", cookies={"session_token": "ok"})
                stat_ok = await r_stat_ok.json()
                self.assertTrue(stat_ok["is_owner"])
                self.assertIn("cpu_percent", stat_ok)
                self.assertIn("ram_used_mb", stat_ok)
                self.assertIn("db_connected", stat_ok)


if __name__ == "__main__":
    unittest.main()
