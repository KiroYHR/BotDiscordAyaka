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
    apply_role_permissions_matrix,
    arrange_managed_role_positions,
    check_bot_role_permission,
    cleanup_legacy_level_roles,
    configure_readonly_announcement_channels,
    ensure_roles_exist,
    format_member_achievement_nick,
    pick_level_tier_for_level,
    setup_voice_categories,
    strip_achievement_nick_prefix,
    sync_member_achievement_nick,
    sync_member_level_roles,
    toggle_game_role,
    validate_custom_title,
)
from cogs.server_cog import ServerCog
from cogs.sys_cog import NEW_YEAR_2027_AMOUNT, NEW_YEAR_2027_EVENT_KEY, SysCog, VN_TZ
from core import config
from core.airi_actions import control_discord_music
from core.airi_bridge import clean_text_for_tts
from core.llm_client import _clean_llm_text, generate_ayaka_ai_reply
from data.database import AyakaDatabase, SESSION_TTL_SECONDS, is_session_expired
import datetime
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


class TestPhase19SecurityPermissionsAndBadges(AioHTTPTestCase):
    async def get_application(self):
        self.news_ch = MagicMock(spec=discord.TextChannel)
        self.news_ch.id = 555
        self.news_ch.name = "bản-tin-hiệp-hội-yashiro"
        self.news_ch.permissions_for = MagicMock(return_value=SimpleNamespace(send_messages=True, view_channel=True))

        self.secret_ch = MagicMock(spec=discord.TextChannel)
        self.secret_ch.id = 556
        self.secret_ch.name = "bot_test"
        self.secret_ch.permissions_for = MagicMock(side_effect=lambda who: SimpleNamespace(
            send_messages=True,
            view_channel=getattr(who, "id", None) in (1, 777),
        ))

        self.regular_member = SimpleNamespace(
            id=111,
            guild_permissions=SimpleNamespace(administrator=False, manage_guild=False, manage_channels=False),
        )
        self.manager_member = SimpleNamespace(
            id=222,
            guild_permissions=SimpleNamespace(administrator=False, manage_guild=False, manage_channels=True),
        )
        members = {111: self.regular_member, 222: self.manager_member}

        self.guild, _ = _make_guild_and_member(bot_pos=25)
        self.guild.owner_id = 777
        self.guild.text_channels = [self.news_ch, self.secret_ch]
        self.guild.get_member = lambda uid: members.get(int(uid))
        self.guild.get_channel = lambda cid: self.news_ch if int(cid) == 555 else (self.secret_ch if int(cid) == 556 else None)

        self.bot = SimpleNamespace(
            guilds=[self.guild],
            get_guild=lambda gid: self.guild if int(gid) == self.guild.id else None,
            get_cog=lambda _: None,
            get_user=lambda uid: SimpleNamespace(name="tanaka", display_name="Tanaka", display_avatar=SimpleNamespace(url="https://x/a.png")),
            owner_id=777,
            user=SimpleNamespace(name="Kamisato Ayaka"),
            latency=0.04,
            cogs={},
            users=[],
        )
        self.dash = WebDashboard(self.bot)
        return self.dash.app

    async def test_session_expiry_headers_oauth_state_and_privacy(self):
        # 1) Session TTL helper
        self.assertTrue(is_session_expired(None, now_ts=1000))
        self.assertTrue(is_session_expired(0, now_ts=1000))
        self.assertFalse(is_session_expired(1000, now_ts=1000 + 60))
        self.assertTrue(is_session_expired(1000, now_ts=1000 + SESSION_TTL_SECONDS + 1))

        # 2) Security headers + HSTS on HTTPS
        r_idx = await self.client.request("GET", "/", headers={"X-Forwarded-Proto": "https"})
        self.assertEqual(r_idx.status, 200)
        self.assertEqual(r_idx.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(r_idx.headers.get("X-Frame-Options"), "DENY")
        self.assertIn("max-age=31536000", r_idx.headers.get("Strict-Transport-Security", ""))

        # 3) OAuth2 login sets state + oauth_state cookie; callback rejects bad state
        with patch.object(config, "DISCORD_CLIENT_ID", "123456"):
            r_login = await self.client.request("GET", "/login", allow_redirects=False)
            self.assertEqual(r_login.status, 302)
            self.assertIn("state=", r_login.headers.get("Location", ""))
            self.assertIn("oauth_state", r_login.cookies)

        r_bad_cb = await self.client.request("GET", "/callback?code=abc&state=wrong", cookies={"oauth_state": "good"})
        self.assertEqual(r_bad_cb.status, 400)

        # 4) Guest blocked from /api/channels, /api/schedules, /api/schedules/system; /api/music & /api/leaderboard sanitized
        for ep in ("/api/channels", "/api/schedules", "/api/schedules/system"):
            r_ep = await self.client.request("GET", ep)
            self.assertEqual(r_ep.status, 401, f"{ep} must return 401 for guest")

        r_music = await self.client.request("GET", "/api/music")
        music_data = await r_music.json()
        self.assertEqual(music_data["primary_guild_id"], "")
        self.assertEqual(music_data["history"], [])

        with patch("web.web_dashboard.db_manager.get_top_users", AsyncMock(return_value=[{"user_id": "111", "exp": 500, "level": 4}])):
            r_lb = await self.client.request("GET", "/api/leaderboard")
            lb_data = await r_lb.json()
            self.assertNotIn("id", lb_data[0])

        # 5) Regular member sees only viewable channels (hides #bot_test) & gets 403 on POST /api/schedules
        reg_sess = {"user_id": "111", "discord_data": {"username": "member"}}
        with patch.object(config, "DISCORD_OWNER_ID", "777"), \
                patch("web.web_dashboard.db_manager.get_session", AsyncMock(return_value=reg_sess)):
            r_ch = await self.client.request("GET", "/api/channels", cookies={"session_token": "r"})
            ch_list = await r_ch.json()
            self.assertEqual([c["channel_name"] for c in ch_list], ["#bản-tin-hiệp-hội-yashiro"])

            r_post_reg = await self.client.request(
                "POST",
                "/api/schedules",
                cookies={"session_token": "r"},
                json={"guild_id": str(self.guild.id), "channel_id": "555", "time_str": "08:00", "prompt": "Hello"},
            )
            self.assertEqual(r_post_reg.status, 403)

        # 6) Manager can POST valid schedule, blocked from guardrail/too-long prompt
        mgr_sess = {"user_id": "222", "discord_data": {"username": "k.Rio"}}
        with patch.object(config, "DISCORD_OWNER_ID", "777"), \
                patch("web.web_dashboard.db_manager.get_session", AsyncMock(return_value=mgr_sess)), \
                patch("web.web_dashboard.db_manager.get_schedules", AsyncMock(return_value=[])), \
                patch("web.web_dashboard.db_manager.add_schedule", AsyncMock(return_value=(True, "ok"))):
            r_long = await self.client.request(
                "POST",
                "/api/schedules",
                cookies={"session_token": "m"},
                json={"guild_id": str(self.guild.id), "channel_id": "555", "time_str": "08:00", "prompt": "a" * 501},
            )
            self.assertEqual(r_long.status, 400)

            r_bad = await self.client.request(
                "POST",
                "/api/schedules",
                cookies={"session_token": "m"},
                json={"guild_id": str(self.guild.id), "channel_id": "555", "time_str": "08:00", "prompt": "phim sex 18+"},
            )
            self.assertEqual(r_bad.status, 400)

            r_ok = await self.client.request(
                "POST",
                "/api/schedules",
                cookies={"session_token": "m"},
                json={"guild_id": str(self.guild.id), "channel_id": "555", "time_str": "08:00", "prompt": "Chào buổi sáng"},
            )
            self.assertEqual(r_ok.status, 200)
            self.assertTrue((await r_ok.json())["success"])

    async def test_role_permissions_matrix_and_nickname_badges(self):
        db = AyakaDatabase()
        db.pool = None

        r_mgr = _FakeRole(10, STAFF_ROLES["staff_manager"]["name"], 15)
        r_gs = _FakeRole(11, GAME_SELF_ROLES["game_genshin"]["name"], 8)
        r_clone = _FakeRole(12, CLONE_ROLE["name"], 5)
        for r in (r_mgr, r_gs, r_clone):
            r.edit = AsyncMock()

        ev_role = _FakeRole(100, "@everyone", 0)
        ev_role.edit = AsyncMock()

        chat_ch = SimpleNamespace(id=1, name="chat", set_permissions=AsyncMock())
        test_ch = SimpleNamespace(id=2, name="bot_test", set_permissions=AsyncMock())
        gs_vc = SimpleNamespace(id=3, name="🌍 Genshin Impact", set_permissions=AsyncMock())
        bot_vc = SimpleNamespace(id=4, name="bot test", set_permissions=AsyncMock())

        guild, _ = _make_guild_and_member(manage_roles=True, manage_channels=True, bot_pos=20, extra_roles=[r_mgr, r_gs, r_clone])
        guild.default_role = ev_role
        guild.me.guild_permissions.manage_nicknames = True
        guild.text_channels = [chat_ch, test_ch]
        guild.voice_channels = [gs_vc, bot_vc]

        await db.set_guild_role(str(guild.id), "staff_manager", "10", "staff")
        await db.set_guild_role(str(guild.id), "game_genshin", "11", "game")
        await db.set_guild_role(str(guild.id), "misc_clone", "12", "clone")

        applied, warns = await apply_role_permissions_matrix(guild, db=db)
        self.assertEqual(warns, [])
        self.assertEqual(len(applied), 4)
        ev_role.edit.assert_awaited_once()
        self.assertFalse(ev_role.edit.await_args.kwargs["permissions"].mention_everyone)
        r_mgr.edit.assert_awaited_once()
        self.assertFalse(r_mgr.edit.await_args.kwargs["permissions"].administrator)
        self.assertTrue(r_mgr.edit.await_args.kwargs["permissions"].manage_messages)
        r_gs.edit.assert_awaited_once()
        self.assertTrue(r_gs.edit.await_args.kwargs["mentionable"])
        gs_vc.set_permissions.assert_awaited()
        chat_ch.set_permissions.assert_awaited_once()
        test_ch.set_permissions.assert_not_awaited()
        bot_vc.set_permissions.assert_not_awaited()

        # Nickname achievement helpers (idempotency + 32-char limit + owner/opt-out)
        self.assertEqual(strip_achievement_nick_prefix("🌱 👑 Tanaka • Tân Lữ Khách"), "Tanaka")
        self.assertEqual(format_member_achievement_nick("🌱 Tanaka", 5, style="icon"), "⚔️ Tanaka")
        self.assertEqual(format_member_achievement_nick("Tanaka", 2, style="full"), "🌱 Tanaka • Tân Lữ Khách")
        long_nick = format_member_achievement_nick("Tên Siêu Dài Của Một Nhà Lữ Hành Rất Chăm Chỉ", 10, style="full")
        self.assertLessEqual(len(long_nick), 32)

        mem_ok = SimpleNamespace(
            id=55,
            name="tanaka",
            display_name="Tanaka",
            nick=None,
            guild=guild,
            top_role=_FakeRole(11, "Nhà Lữ Hành", 5),
            edit=AsyncMock(),
        )
        ok, new_nick = await sync_member_achievement_nick(mem_ok, 5, style="icon", db=db)
        self.assertTrue(ok)
        self.assertEqual(new_nick, "⚔️ Tanaka")
        mem_ok.edit.assert_awaited_once()

        # Opt-out respected
        await db.set_nick_badge_enabled("55", False)
        ok_off, reason_off = await sync_member_achievement_nick(mem_ok, 8, style="icon", db=db)
        self.assertFalse(ok_off)
        self.assertEqual(reason_off, "disabled")

        # Owner returns manual sample
        mem_owner = SimpleNamespace(
            id=777,
            name="kiro",
            display_name="Kiro",
            nick=None,
            guild=guild,
            top_role=_FakeRole(99, "Chủ Phòng Trà", 50),
            edit=AsyncMock(),
        )
        ok_own, res_own = await sync_member_achievement_nick(mem_owner, 10, style="icon", db=db, force=True)
        self.assertFalse(ok_own)
        self.assertEqual(res_own, "owner:👑 Kiro")

    async def test_new_year_2027_auto_drop_idempotent_and_grant_bulk(self):
        db = AyakaDatabase()
        db.pool = None
        db._ram_users["db_old"] = {"user_id": "db_old", "level": 2, "exp": 100, "primogems": 500}

        guild, _ = _make_guild_and_member()
        guild.members = [
            SimpleNamespace(id=777, bot=False),
            SimpleNamespace(id=111, bot=False),
            SimpleNamespace(id=999, bot=True),
        ]
        bot = SimpleNamespace(
            user=SimpleNamespace(id=999, name="Kamisato Ayaka"),
            guilds=[guild],
        )
        cog = object.__new__(SysCog)
        cog.bot = bot
        cog._new_year_2027_done = False
        cog._new_year_lock = None
        cog._send_guild_news_embed = AsyncMock(return_value=[{"guild": guild.name, "channel": "#news", "ok": True, "error": ""}])

        # 1) Trước giao thừa -> không phát gì cả
        before = datetime.datetime(2026, 12, 31, 23, 59, 59, tzinfo=VN_TZ)
        self.assertIsNone(await cog._check_and_run_new_year_2027(now=before, db=db))
        self.assertEqual(db._ram_users["db_old"]["primogems"], 500)
        cog._send_guild_news_embed.assert_not_awaited()

        # 2) Đúng 00:00 01/01/2027 -> phát 16.000 cho mọi thành viên thật + user DB, bỏ qua bot
        midnight = datetime.datetime(2027, 1, 1, 0, 0, 0, tzinfo=VN_TZ)
        res = await cog._check_and_run_new_year_2027(now=midnight, db=db)
        self.assertTrue(res["distributed"])
        self.assertEqual(res["recipient_count"], 3)  # 777, 111, db_old (loại bot 999)
        self.assertEqual(db._ram_users["777"]["primogems"], NEW_YEAR_2027_AMOUNT)
        self.assertEqual(db._ram_users["111"]["primogems"], NEW_YEAR_2027_AMOUNT)
        self.assertEqual(db._ram_users["db_old"]["primogems"], 500 + NEW_YEAR_2027_AMOUNT)
        self.assertNotIn("999", db._ram_users)
        cog._send_guild_news_embed.assert_awaited_once()
        sent_embed = cog._send_guild_news_embed.await_args.args[0]
        self.assertIn("Chúc Mừng Năm Mới 2027", sent_embed.title)
        self.assertIn("Chúc Mừng Năm Mới 2027", sent_embed.description)
        combined_text = f"{sent_embed.title} {sent_embed.description} {sent_embed.footer.text or ''}".lower()
        for forbidden in ("chinese", "lunar", "lì xì", "li xi", "tết"):
            self.assertNotIn(forbidden, combined_text)
        status = await db.get_event_reward_status(NEW_YEAR_2027_EVENT_KEY)
        self.assertEqual(status["recipient_count"], 3)

        # 3) Giả lập restart bot lúc 00:05 -> không phát lại lần 2
        cog_restart = object.__new__(SysCog)
        cog_restart.bot = bot
        cog_restart._new_year_2027_done = False
        cog_restart._new_year_lock = None
        cog_restart._send_guild_news_embed = AsyncMock()
        after = datetime.datetime(2027, 1, 1, 0, 5, 0, tzinfo=VN_TZ)
        res2 = await cog_restart._check_and_run_new_year_2027(now=after, db=db)
        self.assertTrue(res2["already_done"])
        self.assertEqual(db._ram_users["777"]["primogems"], NEW_YEAR_2027_AMOUNT)
        cog_restart._send_guild_news_embed.assert_not_awaited()

        # 4) grant_primogems_bulk cộng dồn chuẩn
        cnt = await db.grant_primogems_bulk(["777", "111", "777"], 1000)
        self.assertEqual(cnt, 2)
        self.assertEqual(db._ram_users["777"]["primogems"], NEW_YEAR_2027_AMOUNT + 1000)
        self.assertEqual(db._ram_users["111"]["primogems"], NEW_YEAR_2027_AMOUNT + 1000)

    async def test_remote_music_panel_routes_to_active_voice_channel(self):
        news_ch = SimpleNamespace(
            id=10,
            name="bản-tin-hiệp-hội-yashiro",
            send=AsyncMock(),
            permissions_for=lambda _: SimpleNamespace(send_messages=True, view_channel=True),
        )
        chat_ch = SimpleNamespace(
            id=11,
            name="chat",
            send=AsyncMock(),
            permissions_for=lambda _: SimpleNamespace(send_messages=True, view_channel=True),
        )
        fake_vc = SimpleNamespace(is_playing=lambda: False, is_paused=lambda: False, move_to=AsyncMock())
        mc_voice_ch = SimpleNamespace(
            id=20,
            name="⛏️ Minecraft",
            send=AsyncMock(),
            connect=AsyncMock(return_value=fake_vc),
            permissions_for=lambda _: SimpleNamespace(send_messages=True, view_channel=True),
        )
        locked_voice_ch = SimpleNamespace(
            id=21,
            name="🔇 Treo Máy",
            send=AsyncMock(),
            connect=AsyncMock(return_value=fake_vc),
            permissions_for=lambda _: SimpleNamespace(send_messages=False, view_channel=True),
        )

        guild, owner = _make_guild_and_member()
        guild.voice_client = None
        guild.text_channels = [news_ch, chat_ch]
        guild.get_channel = lambda cid: news_ch if int(cid) == 10 else (chat_ch if int(cid) == 11 else None)
        owner.mention = "<@777>"
        owner.voice = SimpleNamespace(channel=mc_voice_ch)

        music_cog = SimpleNamespace(
            last_text_channel={guild.id: news_ch},
            is_playing={},
            get_queue=lambda gid: [],
            extract_info=AsyncMock(return_value={"title": "Sweden - C418"}),
            is_playlist_url=lambda q: False,
            _async_play_next=AsyncMock(),
            update_player_message=AsyncMock(),
        )
        bot = SimpleNamespace(
            guilds=[guild],
            get_cog=lambda name: music_cog if name == "MusicCog" else None,
            loop=SimpleNamespace(create_task=lambda coro: coro.close()),
        )
        owner_ctx = {
            "guild": guild,
            "owner_id": "777",
            "owner_member": owner,
            "owner_name": "Kiro",
            "default_channel_id": 10,
        }

        # 1) Voice channel cho phép chat -> gửi bảng điều khiển vào thẳng "⛏️ Minecraft"
        ok, _ = await control_discord_music("play", "Sweden C418", bot, owner_ctx)
        self.assertTrue(ok)
        self.assertIs(music_cog.last_text_channel[guild.id], mc_voice_ch)

        # 2) Voice channel khóa chat -> fallback sang #chat (tuyệt đối không gửi vào #bản-tin-hiệp-hội-yashiro)
        owner.voice = SimpleNamespace(channel=locked_voice_ch)
        music_cog.last_text_channel[guild.id] = news_ch
        ok2, _ = await control_discord_music("play", "Sweden C418", bot, owner_ctx)
        self.assertTrue(ok2)
        self.assertIs(music_cog.last_text_channel[guild.id], chat_ch)

    async def test_strip_leaked_llm_control_tags_and_speaker_prefix(self):
        self.assertEqual(
            _clean_llm_text('<|ACT {"emotion":"friendly"}|>Ayaka: Xin lỗi cậu...'),
            "Xin lỗi cậu...",
        )
        self.assertEqual(
            _clean_llm_text("<think>hmm</think><|EMOTE_HAPPY|> Kamisato Ayaka: Chào cậu! 🌸"),
            "Chào cậu! 🌸",
        )
        self.assertEqual(
            clean_text_for_tts('<|ACT {"emotion":"friendly"}|>Xin chào cậu!'),
            "Xin chào cậu!",
        )

        captured = {}

        async def fake_groq(messages):
            captured["messages"] = messages
            return "Chào cậu nha! 🌸"

        with patch.object(config, "GROQ_API_KEY", "test-key"), \
                patch("core.llm_client.call_groq", AsyncMock(side_effect=fake_groq)):
            reply = await generate_ayaka_ai_reply(
                user_text="Chào tiếp",
                history=[
                    {"role": "user", "content": "Chào"},
                    {"role": "assistant", "content": '<|ACT {"emotion":"friendly"}|>Ayaka: Chào cậu!'},
                ],
                server_context_text="",
            )
        self.assertEqual(reply, "Chào cậu nha! 🌸")
        assistant_hist = [m["content"] for m in captured["messages"] if m["role"] == "assistant"]
        self.assertEqual(assistant_hist, ["Chào cậu!"])


if __name__ == "__main__":
    unittest.main()
