"""Unit tests cho Giai đoạn 18: Hệ thống chia Role Discord tùy chọn & fail-safe."""

import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import discord

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from cogs.role_cog import (
    AUTO_MEMBER_ROLE,
    COLOR_SELF_ROLES,
    GAME_SELF_ROLES,
    LEVEL_ROLE_TIERS,
    arrange_managed_role_positions,
    assign_auto_member_role,
    check_bot_role_permission,
    is_color_hierarchy_valid,
    pick_level_tier_for_level,
    select_color_role,
    sync_member_level_roles,
    toggle_game_role,
)
from cogs.server_cog import ServerCog
from cogs.welcome_cog import WelcomeCog
from data.database import AyakaDatabase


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


def _make_role(role_id: int, name: str, position: int):
    return _FakeRole(role_id, name, position)


def _make_guild_and_member(manage_roles: bool = True, bot_pos: int = 20, extra_roles=None):
    roles = list(extra_roles or [])
    by_id = {r.id: r for r in roles}
    bot_top = _make_role(9999, "Ayaka", bot_pos)
    me = SimpleNamespace(
        id=1,
        guild_permissions=SimpleNamespace(manage_roles=manage_roles),
        top_role=bot_top,
    )
    guild = SimpleNamespace(
        id=100,
        name="Yashiro Tea House",
        me=me,
        roles=roles,
        get_role=lambda rid: by_id.get(int(rid)),
    )
    member = SimpleNamespace(
        id=42,
        guild=guild,
        roles=[],
    )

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


class TestPhase18Roles(unittest.IsolatedAsyncioTestCase):
    async def test_database_guild_roles_crud_ram(self):
        db = AyakaDatabase()
        db.pool = None
        self.assertTrue(await db.set_guild_role("100", "game_genshin", "1001", "game"))
        self.assertTrue(await db.set_guild_role("100", "color_ice", "2001", "color"))
        self.assertTrue(await db.set_guild_role("100", "lvl_5", "3001", "level"))

        all_roles = await db.get_guild_roles("100")
        self.assertEqual(len(all_roles), 3)
        only_games = await db.get_guild_roles("100", role_type="game")
        self.assertEqual(list(only_games.keys()), ["game_genshin"])

        self.assertTrue(await db.delete_guild_role("100", "color_ice"))
        self.assertEqual(len(await db.get_guild_roles("100")), 2)
        self.assertEqual(await db.clear_guild_roles("100", role_type="level"), 1)
        self.assertEqual(list((await db.get_guild_roles("100")).keys()), ["game_genshin"])

    def test_check_bot_role_permission_and_hierarchy(self):
        high_role = _make_role(10, "Admin", position=25)
        low_role = _make_role(11, "Genshin Impact", position=5)

        no_perm_guild, _ = _make_guild_and_member(manage_roles=False, bot_pos=20, extra_roles=[low_role])
        ok, msg = check_bot_role_permission(no_perm_guild, low_role)
        self.assertFalse(ok)
        self.assertIn("Manage Roles", msg)

        guild, _ = _make_guild_and_member(manage_roles=True, bot_pos=20, extra_roles=[high_role, low_role])
        ok_high, msg_high = check_bot_role_permission(guild, high_role)
        self.assertFalse(ok_high)
        self.assertIn("cao hơn", msg_high)

        ok_low, msg_low = check_bot_role_permission(guild, low_role)
        self.assertTrue(ok_low)
        self.assertEqual(msg_low, "")

    async def test_toggle_game_and_exclusive_color_roles(self):
        db = AyakaDatabase()
        db.pool = None
        r_gs = _make_role(101, GAME_SELF_ROLES["game_genshin"]["name"], 5)
        r_ice = _make_role(201, COLOR_SELF_ROLES["color_ice"]["name"], 5)
        r_sakura = _make_role(202, COLOR_SELF_ROLES["color_sakura"]["name"], 5)
        guild, member = _make_guild_and_member(extra_roles=[r_gs, r_ice, r_sakura])

        await db.set_guild_role(str(guild.id), "game_genshin", str(r_gs.id), "game")
        await db.set_guild_role(str(guild.id), "color_ice", str(r_ice.id), "color")
        await db.set_guild_role(str(guild.id), "color_sakura", str(r_sakura.id), "color")

        ok1, msg1 = await toggle_game_role(member, "game_genshin", db=db)
        self.assertTrue(ok1)
        self.assertIn("Đã gắn", msg1)
        self.assertIn(r_gs, member.roles)

        ok2, msg2 = await toggle_game_role(member, "game_genshin", db=db)
        self.assertTrue(ok2)
        self.assertIn("Đã gỡ", msg2)
        self.assertNotIn(r_gs, member.roles)

        # Chọn màu A -> chọn màu B tự gỡ màu A -> clear gỡ sạch
        ok_a, _ = await select_color_role(member, "color_ice", db=db)
        self.assertTrue(ok_a)
        self.assertIn(r_ice, member.roles)

        ok_b, _ = await select_color_role(member, "color_sakura", db=db)
        self.assertTrue(ok_b)
        self.assertNotIn(r_ice, member.roles)
        self.assertIn(r_sakura, member.roles)

        ok_c, _ = await select_color_role(member, "clear", db=db)
        self.assertTrue(ok_c)
        self.assertEqual(member.roles, [])

    async def test_sync_member_level_roles(self):
        self.assertIsNone(pick_level_tier_for_level(4))
        self.assertEqual(pick_level_tier_for_level(5)["key"], "lvl_5")
        self.assertEqual(pick_level_tier_for_level(12)["key"], "lvl_10")

        db = AyakaDatabase()
        db.pool = None
        r5 = _make_role(305, LEVEL_ROLE_TIERS[0]["name"], 5)
        r10 = _make_role(310, LEVEL_ROLE_TIERS[1]["name"], 5)
        guild, member = _make_guild_and_member(extra_roles=[r5, r10])
        await db.set_guild_role(str(guild.id), "lvl_5", str(r5.id), "level")
        await db.set_guild_role(str(guild.id), "lvl_10", str(r10.id), "level")

        self.assertIsNone(await sync_member_level_roles(member, 4, db=db))
        self.assertEqual(member.roles, [])

        got5 = await sync_member_level_roles(member, 5, db=db)
        self.assertIs(got5, r5)
        self.assertIn(r5, member.roles)

        got10 = await sync_member_level_roles(member, 12, db=db)
        self.assertIs(got10, r10)
        self.assertNotIn(r5, member.roles)
        self.assertIn(r10, member.roles)

    async def test_giftcode_poller_mentions_role_when_configured(self):
        db = AyakaDatabase()
        db.pool = None
        await db.mark_giftcodes_seen("genshin", ["OLD1"])
        await db.mark_giftcodes_seen("hkrpg", ["HSR1"])
        await db.mark_giftcodes_seen("nap", ["ZZZ1"])

        r_gs = _make_role(501, "Genshin Impact", 5)
        code_ch = MagicMock(spec=discord.TextChannel)
        code_ch.id = 888
        code_ch.name = "code-game"
        code_ch.permissions_for = MagicMock(return_value=SimpleNamespace(send_messages=True))
        code_ch.send = AsyncMock()

        guild, _ = _make_guild_and_member(extra_roles=[r_gs])
        guild.text_channels = [code_ch]

        cog = object.__new__(ServerCog)
        cog.bot = SimpleNamespace(guilds=[guild])
        cog._http_session = None
        cog._get_http_session = AsyncMock(return_value=MagicMock())

        async def fake_fetch(_session, game_key):
            if game_key == "genshin":
                return [{"code": "OLD1", "rewards": "x"}, {"code": "NEWCODE", "rewards": "60 Primogems"}]
            return []

        with patch("cogs.server_cog.fetch_giftcodes", side_effect=fake_fetch):
            # Trường hợp 1: chưa setup role -> gửi chỉ embed (không content)
            found1 = await cog.poll_new_giftcodes(db=db)
            self.assertIn("genshin", found1)
            _, kwargs1 = code_ch.send.await_args
            self.assertNotIn("content", kwargs1)

            # Trường hợp 2: đã setup role -> gửi kèm content mention <@&501>
            await db.set_guild_role(str(guild.id), "game_genshin", str(r_gs.id), "game")
            await db.mark_giftcodes_seen("genshin", ["OLD1"])
            db._ram_seen_giftcodes["genshin"] = {"OLD1"}
            code_ch.send.reset_mock()

            found2 = await cog.poll_new_giftcodes(db=db)
            self.assertIn("genshin", found2)
            _, kwargs2 = code_ch.send.await_args
            self.assertIn("<@&501>", kwargs2.get("content", ""))
            self.assertIn("embed", kwargs2)

    async def test_arrange_positions_and_color_hierarchy_check(self):
        db = AyakaDatabase()
        db.pool = None
        r_color = _make_role(1, COLOR_SELF_ROLES["color_ice"]["name"], 2)
        r_lvl35 = _make_role(2, LEVEL_ROLE_TIERS[3]["name"], 3)
        r_lvl5 = _make_role(3, LEVEL_ROLE_TIERS[0]["name"], 4)
        r_game = _make_role(4, GAME_SELF_ROLES["game_genshin"]["name"], 9)
        r_auto = _make_role(5, AUTO_MEMBER_ROLE["name"], 1)

        guild, _ = _make_guild_and_member(bot_pos=20, extra_roles=[r_color, r_lvl35, r_lvl5, r_game, r_auto])
        await db.set_guild_role(str(guild.id), "color_ice", str(r_color.id), "color")
        await db.set_guild_role(str(guild.id), "lvl_35", str(r_lvl35.id), "level")
        await db.set_guild_role(str(guild.id), "lvl_5", str(r_lvl5.id), "level")
        await db.set_guild_role(str(guild.id), "game_genshin", str(r_game.id), "game")
        await db.set_guild_role(str(guild.id), "auto_member", str(r_auto.id), "auto")

        saved_map = await db.get_guild_roles(str(guild.id))
        self.assertFalse(is_color_hierarchy_valid(guild, saved_map))

        captured_positions = {}

        async def fake_edit_positions(positions):
            nonlocal captured_positions
            captured_positions = dict(positions)
            for role, pos in positions.items():
                role.position = pos

        guild.edit_role_positions = AsyncMock(side_effect=fake_edit_positions)
        moved, err = await arrange_managed_role_positions(guild, db=db)
        self.assertIsNone(err)
        self.assertEqual(moved, 5)
        self.assertGreater(captured_positions[r_color], captured_positions[r_lvl35])
        self.assertGreater(captured_positions[r_lvl35], captured_positions[r_lvl5])
        self.assertGreater(captured_positions[r_lvl5], captured_positions[r_game])
        self.assertGreater(captured_positions[r_game], captured_positions[r_auto])
        self.assertLess(captured_positions[r_color], guild.me.top_role.position)
        self.assertTrue(is_color_hierarchy_valid(guild, saved_map))

    async def test_assign_auto_member_role_and_welcome_hook(self):
        db = AyakaDatabase()
        db.pool = None
        r_auto = _make_role(601, AUTO_MEMBER_ROLE["name"], 2)
        guild, member = _make_guild_and_member(extra_roles=[r_auto])
        member.bot = False
        member.name = "NewTraveler"

        # Chưa setup -> None
        self.assertIsNone(await assign_auto_member_role(member, db=db))

        await db.set_guild_role(str(guild.id), "auto_member", str(r_auto.id), "auto")
        # Bot -> bỏ qua
        bot_member = SimpleNamespace(id=99, bot=True, guild=guild, roles=[], add_roles=AsyncMock())
        self.assertIsNone(await assign_auto_member_role(bot_member, db=db))
        bot_member.add_roles.assert_not_called()

        # Member thật -> nhận role
        assigned = await assign_auto_member_role(member, db=db)
        self.assertIs(assigned, r_auto)
        self.assertIn(r_auto, member.roles)

        # WelcomeCog.on_member_join gọi assign_auto_member_role và vẫn gửi thiệp chào
        welcome_cog = object.__new__(WelcomeCog)
        welcome_cog.send_welcome = AsyncMock()
        with patch("cogs.role_cog.assign_auto_member_role", new_callable=AsyncMock) as mock_auto:
            await welcome_cog.on_member_join(member)
            mock_auto.assert_awaited_once_with(member)
            welcome_cog.send_welcome.assert_awaited_once_with(member)


if __name__ == "__main__":
    unittest.main()
