"""Tests for the pieces with a random suffix (random_suffix.py): the capture tool's Lua against stand-ins of the game,
the import of what it saves, the ranking on a capture made up here, and the addon's side.

    python -P tests/test_random_suffix.py

The Lua needs the `lupa` package. No stat here is the game's.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
BUILD = TESTS.parent
ADDON = BUILD.parent
sys.path.insert(0, str(BUILD))
sys.path.insert(0, str(TESTS))

import capture  # noqa: E402
import fdb  # noqa: E402
import ladders  # noqa: E402
import luaout  # noqa: E402
import phases  # noqa: E402
import random_suffix  # noqa: E402
import simulated  # noqa: E402

try:
    import lupa
except ImportError:  # pragma: no cover
    lupa = None

CLOAK, HAT, GAUNTLETS, OPAL_RING, PENDANT = 10249, 10250, 13258, 11980, 15941
TIGER, FROZEN, HEALING_BONUS, FROST = 101, 102, 103, 104
NAMES = {TIGER: "of the Tiger", FROZEN: "of Frozen Wrath", HEALING_BONUS: "of Healing", FROST: "of Frost Resistance"}

# The pieces foreverchanges.pro's level 60 pages ranked on 2026-11-30 and Easy BIS had nowhere.
MISSED = {10249, 13258, 11980, 15941, 10250, 10253, 10246, 10136, 13409, 10144, 10141, 10247, 862, 15283, 10158, 12048,
          10263, 15435, 13386, 10251, 10783, 15289, 10261, 10147, 10152, 10784, 9640, 10259, 10270, 10264, 10262, 10151,
          15267, 10154, 15258, 10145, 11934}
# Links players' characters saw in the game, from saved variables of the user's WTF: (item, bonus id, name).
SEEN = ((10249, 12751, "of the Bandit"), (10267, 12726, "of the Wolf"))

STUB = r"""
local stub = { loaded = {}, never = {}, unknown = {}, pieces = {}, chat = {}, requests = {}, reads = 0, own = {},
    stats = {}, version = "1.0.0" }
function print(text) stub.chat[#stub.chat + 1] = text end
local function Lines(list)
    local lines = {}
    for index, text in ipairs(list) do lines[index] = { leftText = text } end
    return { lines = lines }
end
local function Parts(link)
    local id = tonumber(link:match("^item:(%d+)"))
    local fields = {}
    for field in (link .. ":"):gmatch("([^:]*):") do fields[#fields + 1] = field end
    return id, tonumber(fields[14]) and tonumber(fields[15]) or nil
end
C_TooltipInfo = {
    GetItemByID = function(id)
        if not stub.loaded[id] then return Lines({ "Retrieving item information" }) end
        return Lines({ "Piece " .. id, "Chest", "39 Armor" })
    end,
    GetHyperlink = function(link)
        stub.reads = stub.reads + 1
        stub.lastLink = link
        local id, bonus = Parts(link)
        local suffix = bonus and stub.pieces[id] and stub.pieces[id][bonus]
        if not suffix or stub.deaf then return Lines({ "Piece " .. id, "Chest", "39 Armor" }) end
        return Lines({ "Piece " .. id .. " " .. suffix[1], "Chest", "39 Armor", suffix[2] })
    end,
}
C_Item = {
    IsItemDataCachedByID = function(id) return stub.loaded[id] == true end,
    RequestLoadItemDataByID = function(id)
        stub.requests[#stub.requests + 1] = id
        if not stub.never[id] then stub.loaded[id] = true end
    end,
    GetItemInfo = function(id)
        if stub.loaded[id] then
            return "Piece " .. id, "link", 2, 60, 55, "Armor", "Cloth", 1, "INVTYPE_CHEST", 1, 1, 4, 1, 2
        end
    end,
    GetItemInfoInstant = function(id) if not stub.unknown[id] then return id end end,
    GetItemStats = function(link)
        local id, bonus = Parts(link)
        local suffix = bonus and stub.pieces[id] and stub.pieces[id][bonus]
        local stats = { RESISTANCE0_NAME = 39 }
        if suffix then stats[suffix[3]] = suffix[4] + (stub.lie and link:match(":1487:") and 1 or 0) end
        if link:match("^item:%d+:1:") then stats.ITEM_MOD_STAMINA_SHORT = 99 end   -- its enchant
        return stats
    end,
}
function GetInventoryItemLink(_, slot) return stub.own[slot] end
function GetBuildInfo() return stub.version, "1", "Nov 13 2026", 16001 end
function GetLocale() return "enUS" end
function InCombatLockdown() return false end
function CreateFrame()
    return { RegisterEvent = function() end, SetScript = function(_, kind, script)
        if kind == "OnEvent" then stub.event = script else stub.script = script end
    end }
end
function date() return "2026-11-30 12:30" end
SlashCmdList = {}
function stub.run(source, ids, suffixes, after)
    local ns = { ids = ids, suffixes = suffixes, suffixesAfter = after }
    assert((loadstring or load)(source, "=Capture.lua"))("EasyBIS_Capture", ns)
end
return stub
"""


def quoted(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def saved(pieces: dict, check: str = "") -> str:
    """The part of EasyBISCaptureDB about the suffixes, as the game writes it: {item id: text}."""
    rows = [f'["s{item_id}"] = {quoted(text)},' for item_id, text in pieces.items()]
    return "\n".join(["EasyBISCaptureDB = {", '["suffixes"] = {', *rows, "},", f'["suffixCheck"] = {quoted(check)},', "}"])


def piece(name="Master's Hat", base=("66 Armor",), base_stats="RESISTANCE0_NAME=66", suffixes=(), silent="",
          locale="enUS", about="2\t63\t58\tINVTYPE_HEAD\t4\t1\t2", slot="Head"):
    """One piece's text: suffixes are (bonus id, name, tooltip lines, stat table)."""
    lines = [f"1|1.60.1|71139|{locale}|2026-11-30 12:30", f"#base {about}", name, slot, *base, f"#stats {base_stats}"]
    for bonus, suffix, shown, stats in suffixes:
        lines += [f"#suffix {bonus}", f"{name} {suffix}", slot, *base, *shown, f"#stats {stats}"]
    if silent:
        lines.append(f"#silent {silent}")
    return "\n".join(lines)


ROLLS = random_suffix.Rolls({HAT: (TIGER, FROZEN, HEALING_BONUS)}, NAMES)


class RollsTest(unittest.TestCase):
    def test_loot_rolls_without_measured_stats_remain_recognizable(self):
        db = fdb.Database()
        db.suffixes = random_suffix.Dressing(adds={HAT: {HEALING_BONUS: {41: 55}}}, names=NAMES)
        self.assertIn(f'[{TIGER}]="of the Tiger",', random_suffix.names_lines(db))

    def test_the_rule_says_which_pieces_are_read(self):
        database = {"items": [
            {"id": 1, "reqLvl": 50, "quality": 2, "randomSuffixOptions": [8, 7]},
            {"id": 2, "reqLvl": 49, "quality": 2, "randomSuffixOptions": [7]},
            {"id": 3, "reqLvl": 45, "quality": 3, "randomSuffixOptions": [9]},
            {"id": 4, "reqLvl": 44, "quality": 3, "randomSuffixOptions": [9]},
            {"id": 5, "reqLvl": 60, "quality": 3},
            {"id": 6, "reqLvl": 60, "quality": 2, "randomSuffixOptions": [7, 8]}],
            "randomSuffixes": [{"id": n, "name": f"of {n}", "stats": [1, 2]} for n in (6, 7, 8, 9)]}
        rolls = random_suffix.collect_rolls(database)
        self.assertEqual(rolls.bonuses, {1: (7, 8), 3: (9,), 6: (7, 8)})
        self.assertEqual(rolls.names, {7: "of 7", 8: "of 8", 9: "of 9"})
        self.assertEqual(random_suffix.groups(rolls), [((1, 6), (7, 8)), ((3,), (9,))])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rolls.json"
            random_suffix.save_rolls(rolls, "abc", path)
            self.assertEqual(random_suffix.load_rolls(path), rolls)
            self.assertNotIn(b"\r", path.read_bytes())
        self.assertEqual(random_suffix.load_rolls(Path(folder) / "none.json"), random_suffix.Rolls())

    def test_the_kept_rolls_cover_the_comparison_and_the_links_seen(self):
        rolls = random_suffix.load_rolls()
        self.assertEqual((len(rolls.bonuses), sum(map(len, rolls.bonuses.values()))), (399, 12195))
        self.assertLessEqual(MISSED, rolls.bonuses.keys())
        for item_id, bonus, name in SEEN:
            if item_id in rolls.bonuses:
                self.assertIn(bonus, rolls.bonuses[item_id])
                self.assertEqual(rolls.names[bonus], name)
        self.assertEqual([len(rolls.bonuses[item_id]) for item_id in (CLOAK, HAT, OPAL_RING)], [41, 24, 35])
        self.assertEqual({bonus for group in rolls.bonuses.values() for bonus in group}, set(rolls.names))
        text = random_suffix.ROLLS.read_text(encoding="utf-8")
        self.assertNotIn("stats", {key for row in json.loads(text)["rolls"] for key in row}, "ids and names only")


@unittest.skipIf(lupa is None, "lupa is not installed")
class ToolTest(unittest.TestCase):
    SUFFIXES = "10 11|101 102\n12|103"

    def setUp(self):
        self.start()

    def start(self, ids="1 2 3", suffixes=SUFFIXES, after=2):
        self.lua = lupa.LuaRuntime(unpack_returned_tuples=True)
        self.stub = self.lua.execute(STUB)
        rows = {10: {101: ("of the Tiger", "+5 Agility", "ITEM_MOD_AGILITY_SHORT", 5),
                     102: ("of Frozen Wrath", "+5 Frost", "ITEM_MOD_FROST_DAMAGE_DONE_SHORT", 7)},
                11: {101: ("of the Tiger", "+4 Agility", "ITEM_MOD_AGILITY_SHORT", 4)},
                12: {103: ("of Healing", "+9 Healing", "ITEM_MOD_SPELL_HEALING_DONE_SHORT", 9)}}
        for item_id, variants in rows.items():
            self.stub.pieces[item_id] = self.lua.table_from(
                {bonus: self.lua.table_from(list(row)) for bonus, row in variants.items()})
        self.load(ids, suffixes, after)

    def load(self, ids="1 2 3", suffixes=SUFFIXES, after=2):
        self.stub.run((BUILD / "capture_addon" / "Capture.lua").read_text(encoding="utf-8"), ids, suffixes, after)

    def play(self, command="", seconds=400):
        """Types the command and lets the game run to the end of the capture; what it said."""
        said = len(list(self.stub.chat.values()))
        self.lua.globals().SlashCmdList.EASYBISCAPTURE(command)
        for _ in range(seconds * 4):
            if self.stub.script is None:
                break
            self.stub.script(None, 0.25)
        self.assertIsNone(self.stub.script, "the capture does not end")
        return [line.split("|r: ", 1)[1] for line in self.stub.chat.values()][said:]

    @property
    def db(self):
        return self.lua.globals().EasyBISCaptureDB

    def text(self):
        db = self.db
        return saved(dict(db.suffixes.items()) and {int(key[1:]): value for key, value in db.suffixes.items()},
                     db.suffixCheck or "")

    def test_a_capture_reads_the_plain_items_then_the_suffixes_then_what_the_lists_leave_out(self):
        told = self.play()
        self.assertEqual(list(self.stub.requests.values()), [1, 2, 10, 11, 12, 3])
        self.assertEqual(sorted(self.db["items"].keys()), [1, 2, 3])
        self.assertEqual(sorted(self.db.suffixes.keys()), ["s10", "s11", "s12"])
        self.assertIn("random suffixes: 4 read now on 3 pieces; 3 pieces in all, 0 not read.", told)
        self.assertIn("done: 3 items read now, 3 in all, 0 not read.", told)
        self.assertEqual(self.db.missing, "")
        self.assertEqual(self.stub.lastLink.count(":"), 14)
        pieces = random_suffix.parse(self.text())
        self.assertEqual(sorted(pieces), [10, 11, 12])
        hat = pieces[10]
        self.assertEqual((hat["game"], hat["locale"], hat["date"]), ("1.0.0.1", "enUS", "2026-11-30"))
        self.assertEqual((hat["quality"], hat["level"], hat["req"], hat["slot"], hat["class"], hat["subclass"],
                          hat["binding"]), (2, 60, 55, "INVTYPE_CHEST", 4, 1, 2))
        self.assertEqual(hat["lines"], ["Piece 10", "Chest", "39 Armor"])
        self.assertEqual(hat["suffixes"][102], (["Piece 10 of Frozen Wrath", "Chest", "39 Armor", "+5 Frost"],
                                                {"RESISTANCE0_NAME": 39, "ITEM_MOD_FROST_DAMAGE_DONE_SHORT": 7}))
        self.assertEqual(random_suffix.added(hat, 102).stats, {87: 7})
        self.assertEqual(pieces[11]["silent"], [102], "the game shows no other name for it")
        # the plain reading of the same file is what it was
        self.assertTrue(self.db.meta.startswith("1|1.0.0|1|enUS|"))

    def test_what_is_held_is_not_asked_again(self):
        self.play()
        asked, reads = len(list(self.stub.requests.values())), self.stub.reads
        self.assertEqual(self.play(), ["every item of the list is read already. /ebiscapture all starts again."])
        self.assertEqual(self.play("suffixes"), ["the random suffixes of every piece the game lists are read already."])
        self.assertEqual((len(list(self.stub.requests.values())), self.stub.reads), (asked, reads))

    def test_a_plain_capture_already_held_is_only_completed_with_the_suffixes(self):
        self.load(suffixes="")
        self.play()
        before = dict(self.db["items"].items())
        asked = len(list(self.stub.requests.values()))
        self.load()
        told = self.play()
        self.assertEqual(list(self.stub.requests.values())[asked:], [10, 11, 12])
        self.assertEqual(dict(self.db["items"].items()), before)
        self.assertIn("done: 0 items read now, 3 in all, 0 not read.", told)

    def test_the_suffixes_alone_leave_the_rest_of_the_saved_variable(self):
        self.load(suffixes="")
        self.play()
        self.db.meta, self.db.missing, self.db.absent = "1|0.9.0|7|enUS|2026-11-01 10:00", "3", "9"
        self.load()
        told = self.play("suffixes")
        self.assertEqual((self.db.meta, self.db.missing, self.db.absent), ("1|0.9.0|7|enUS|2026-11-01 10:00", "3", "9"))
        self.assertEqual(sorted(self.db["items"].keys()), [1, 2, 3])
        self.assertEqual(sorted(self.db.suffixes.keys()), ["s10", "s11", "s12"])
        self.assertEqual(told[-1], "done: type /reload to save.")

    def test_the_suffixes_alone_need_no_capture_before(self):
        told = self.play("suffixes")
        self.assertEqual(list(self.stub.requests.values()), [10, 11, 12])
        self.assertIn("random suffixes: 4 read now on 3 pieces; 3 pieces in all, 0 not read.", told)
        self.load()
        self.play()
        self.assertEqual(list(self.stub.requests.values()), [10, 11, 12, 1, 2, 3], "the plain capture goes on from it")

    def test_another_build_reads_them_again_and_all_forgets_them(self):
        self.play()
        first = self.db.suffixes["s10"]
        self.stub.version = "1.0.1"
        self.play("suffixes")
        self.assertNotEqual(self.db.suffixes["s10"], first)
        self.assertTrue(self.db.suffixes["s10"].startswith("1|1.0.1|1|enUS|"))
        # a capture in a third build that the suffixes were not read in keeps the older ones until they are
        self.stub.version = "1.0.2"
        self.stub.never[12] = True
        self.stub.loaded[12] = None
        self.play()
        self.assertTrue(self.db.suffixes["s12"].startswith("1|1.0.1|1|enUS|"))
        self.assertTrue(self.db.suffixes["s10"].startswith("1|1.0.2|1|enUS|"))
        self.play("all")
        self.assertIsNone(self.db.suffixes["s12"])

    def test_a_game_that_ignores_the_links_is_told_from_one_that_is_silent(self):
        self.stub.deaf = True
        told = self.play("suffixes")
        self.assertIn("random suffixes: 0 read now on 3 pieces; 0 pieces in all, 3 not read.", told)
        self.assertEqual(list(self.db.suffixes.keys()), [])
        self.assertRegex(self.db.suffixFailed, r"^item:1[012]::::::::::::1:10\d\nPiece 1\d\nChest\n39 Armor$")
        with self.assertRaisesRegex(ValueError, "no random suffix"):
            random_suffix.read(self.text(), ROLLS)
        self.stub.deaf = None
        self.assertIn("random suffixes: 4 read now on 3 pieces; 3 pieces in all, 0 not read.", self.play("suffixes"))

    def test_a_piece_the_game_does_not_answer_for_is_not_read(self):
        self.stub.never[11] = True
        told = self.play("suffixes")
        self.assertIn("random suffixes: 3 read now on 2 pieces; 2 pieces in all, 1 not read.", told)
        self.assertEqual(sorted(self.db.suffixes.keys()), ["s10", "s12"])

    def test_many_suffixes_are_spread_over_the_steps(self):
        bonuses = list(range(200, 500))
        self.start(suffixes="20|" + " ".join(map(str, bonuses)))
        self.stub.pieces[20] = self.lua.table_from({bonus: self.lua.table_from(
            [f"of {bonus}", "+1 Agility", "ITEM_MOD_AGILITY_SHORT", bonus]) for bonus in bonuses})
        self.stub.loaded[20] = True
        self.lua.globals().SlashCmdList.EASYBISCAPTURE("suffixes")
        steps = []
        while self.stub.script is not None and len(steps) < 50:
            before = self.stub.reads
            self.stub.script(None, 0.25)
            steps.append(self.stub.reads - before)
        self.assertLessEqual(max(steps), 120)
        self.assertEqual(sum(steps), 300)
        self.assertEqual(sorted(random_suffix.parse(self.text())[20]["suffixes"]), bonuses)

    def test_the_players_own_pieces_check_the_links(self):
        own = "|cff1eff00|Hitem:10:%s:::::::60:1487::1:1:101::::::|h[Piece 10 of the Tiger]|h|r"
        self.stub.own[5] = own % "1"                        # enchanted: the enchant is not the piece's own
        self.stub.own[6] = "|Hitem:1::::::::60:::::::::|h[Piece 1]|h"
        told = self.play("suffixes")
        self.assertIn("check: you have 1 pieces with one of these suffixes, 1 with the same stats as read here.", told)
        self.assertEqual(random_suffix.parse_check(self.text())[0][1:],
                         ("Piece 10 of the Tiger", *["ITEM_MOD_AGILITY_SHORT=5;RESISTANCE0_NAME=39"] * 2))
        self.assertEqual(random_suffix.read(self.text(), ROLLS).owned, 1)
        self.stub.lie = True
        self.db.suffixes = self.lua.table()
        told = self.play("suffixes")
        self.assertIn("check: you have 1 pieces with one of these suffixes, 0 with the same stats as read here.", told)
        with self.assertRaisesRegex(ValueError, "other stats"):
            random_suffix.read(self.text(), ROLLS)


class ToolFileTest(unittest.TestCase):
    def test_the_tools_list_names_the_suffixes_next_to_the_plain_items(self):
        db = fdb.Database()
        db.meta = {"version": "test", "build": "1.0.0.1", "cap": 60}
        db.gear = {7: {"inv": 5, "req": 55, "stats": {}, "dps": 0.0, "armor": 1.0, "wand": False}}
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.object(capture, "left_out", lambda groups: [7]), \
                    mock.patch.object(capture, "capture_ids", lambda db: {**dict.fromkeys(capture.ORDER, []),
                                                                          "pool": [5, 6], "unlisted": [7]}):
                target, counts = capture.write_tool(db, folder)
            written = (target / "Ids.lua").read_bytes()
            self.assertEqual(sorted(path.name for path in target.iterdir()),
                             ["Capture.lua", "EasyBIS_Capture.toc", "Ids.lua"])
        self.assertNotIn(b"\r", written)
        text = written.decode()
        self.assertIn("ns.ids = [==[\n5 6 7\n]==]\n", text)
        self.assertIn("ns.suffixesAfter = 2\n", text)
        self.assertEqual(counts["pool"], 2)
        rows = text.split("ns.suffixes = [==[\n")[1].split("\n]==]")[0].splitlines()
        rolls = {int(item_id): tuple(map(int, bonuses.split())) for items, bonuses in
                 (row.split("|") for row in rows) for item_id in items.split()}
        self.assertEqual(rolls, random_suffix.load_rolls().bonuses)


class ImportTest(unittest.TestCase):
    def read(self, *args, check="", **kwargs):
        return random_suffix.read(saved({HAT: piece(*args, **kwargs)}, check), ROLLS)

    def one(self, shown, stats, **kwargs):
        """What the only suffix of a piece adds."""
        text = piece(suffixes=((FROZEN, "of Frozen Wrath", shown, stats),), **kwargs)
        return random_suffix.added(random_suffix.parse(saved({HAT: text}))[HAT], FROZEN)

    def test_the_stat_table_less_the_plain_pieces_is_what_a_suffix_adds(self):
        adds = self.one(["+16 Stamina", "Equip: Increases damage done by Frost spells and effects by up to 30."],
                        "ITEM_MOD_STAMINA_SHORT=16;ITEM_MOD_FROST_DAMAGE_DONE_SHORT=30;RESISTANCE0_NAME=66")
        self.assertEqual(adds, random_suffix.Added({7: 16, 87: 30}))
        adds = self.one(["+20 Armor"], "RESISTANCE0_NAME=86")
        self.assertEqual(adds.stats, {"armor": 20})
        adds = self.one(["+12 Fire Resistance"], "RESISTANCE0_NAME=66;RESISTANCE2_NAME=12")
        self.assertEqual(adds.stats, {51: 12}, "the game's two keys of a resistance")
        adds = self.one(["Equip: +30 Attack Power."], "ITEM_MOD_ATTACK_POWER_SHORT=30;"
                        "ITEM_MOD_RANGED_ATTACK_POWER_SHORT=30;RESISTANCE0_NAME=66")
        self.assertEqual(adds.stats, {38: 30})

    def test_the_lines_say_what_the_table_does_not(self):
        adds = self.one(["+9 Intellect", "Equip: Increases damage done by Frost spells and effects by up to 30."],
                        "ITEM_MOD_INTELLECT_SHORT=9;RESISTANCE0_NAME=66")
        self.assertEqual((adds.stats, adds.from_lines), ({5: 9, 87: 30}, (87,)))
        adds = self.one(["Equip: Increases healing done by up to 55 and damage done by up to 19 "
                         "for all magical spells and effects."], "RESISTANCE0_NAME=66")
        self.assertEqual(adds.stats, {41: 55, 42: 19})
        for line, stats in (("Equip: +26 Ranged Attack Power.", {39: 26}), ("Equip: Increased Defense +11.", {12: 11}),
                            ("Equip: Restores 8 Mana per 5 sec.", {43: 8}), ("Equip: Restores 8 Health per 5 sec.", {46: 8}),
                            ("Equip: Increases healing done by spells and effects by up to 46.", {41: 46}),
                            ("+8 Spirit", {6: 8})):
            self.assertEqual(self.one([line], "RESISTANCE0_NAME=66").stats, stats, line)
        self.assertEqual(self.one(["+9 Intellect"], "RESISTANCE0_NAME=66", locale="frFR").stats, {},
                         "the lines are understood in English only")

    def test_the_same_power_written_two_ways_is_counted_once(self):
        line = ["Equip: Increases damage and healing done by magical spells and effects by up to 20."]
        both = "ITEM_MOD_SPELL_HEALING_DONE_SHORT=20;ITEM_MOD_SPELL_DAMAGE_DONE_SHORT=20;RESISTANCE0_NAME=66"
        self.assertEqual(self.one(line, both), random_suffix.Added({41: 20, 42: 20}))
        self.assertEqual(self.one(line, "ITEM_MOD_SPELL_POWER_SHORT=20;RESISTANCE0_NAME=66"), random_suffix.Added({45: 20}))

    def test_a_disagreement_and_what_is_not_understood_are_reported(self):
        result = self.read(suffixes=((TIGER, "of the Tiger", ["+9 Agility"], "ITEM_MOD_AGILITY_SHORT=8;RESISTANCE0_NAME=66"),
                                     (FROZEN, "of Frozen Wrath", ["Equip: Increases something by 30."], "RESISTANCE0_NAME=66"),
                                     (HEALING_BONUS, "of Mending", ["+1 Spirit"],
                                      "ITEM_MOD_SPIRIT_SHORT=1;ITEM_MOD_ODD=3;RESISTANCE0_NAME=66")), silent="7 8")
        self.assertEqual((result.pieces, result.suffixes, result.silent), (1, 2, 2))
        self.assertEqual(result.disagree, [(HAT, TIGER, "Master's Hat of the Tiger", 3, (8,), 9)])
        self.assertEqual(result.empty, [(HAT, FROZEN, "Master's Hat of Frozen Wrath")])
        self.assertEqual(result.renamed, [(HAT, HEALING_BONUS, "Master's Hat of Mending", "Master's Hat of Healing")])
        self.assertEqual(dict(result.unread), {"Equip: Increases something by N.": 1, "ITEM_MOD_ODD": 1})
        self.assertEqual(result.records[HAT]["suffixes"], {TIGER: {3: 8}, HEALING_BONUS: {6: 1}})
        report = "\n".join(random_suffix.report(result))
        self.assertIn("build 1.60.1.71139: 2 suffixes of 1 pieces kept; 2 the game showed nothing for", report)
        self.assertIn("checked against none", report)

    def test_the_stat_table_is_not_counted_as_a_check_when_it_says_nothing(self):
        row = "\t".join(("item:1", "A", "", ""))
        result = self.read(check=row, suffixes=((TIGER, "of the Tiger", ["+9 Agility"], ""),))
        self.assertEqual((result.owned, result.records[HAT]["suffixes"]), (0, {TIGER: {3: 9}}))

    def test_nothing_to_keep_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "no random suffix"):
            random_suffix.read("EasyBISCaptureDB = { }", ROLLS)
        with self.assertRaisesRegex(ValueError, "nothing was kept"):
            self.read(suffixes=((TIGER, "of the Tiger", [], "RESISTANCE0_NAME=66"),))
        with self.assertRaisesRegex(ValueError, "unknown suffix format"):
            random_suffix.parse(saved({HAT: "9|1|2|enUS|2026"}))

    def test_captures_add_up_in_the_file(self):
        tiger = ((TIGER, "of the Tiger", ["+9 Agility"], "ITEM_MOD_AGILITY_SHORT=9;RESISTANCE0_NAME=66"),)
        with tempfile.TemporaryDirectory() as folder:
            file, kept = Path(folder) / "EasyBIS_Capture.lua", Path(folder) / "kept.json"
            for item_id in (HAT, CLOAK):
                file.write_text(saved({item_id: piece(suffixes=tiger)}), encoding="utf-8")
                random_suffix.import_suffixes(file, kept)
            records = random_suffix.load(kept)
            self.assertNotIn(b"\r", kept.read_bytes())
        self.assertEqual(sorted(records), [CLOAK, HAT])
        self.assertEqual(records[HAT], {
            "name": "Master's Hat", "build": "1.60.1.71139", "date": "2026-11-30", "quality": 2, "req": 58,
            "slot": "INVTYPE_HEAD", "class": 4, "subclass": 1, "binding": 2, "unique": False, "stats": {"armor": 66},
            "dps": 0, "suffixes": {TIGER: {3: 9}}})
        self.assertEqual(random_suffix.load(Path(folder) / "none.json"), {})


def record(name, slot, kind, req, suffixes, quality=2, stats=None, binding=2):
    return {"name": name, "build": "1", "date": "2026-11-30", "quality": quality, "req": req, "slot": slot,
            "class": kind[0], "subclass": kind[1], "binding": binding, "unique": False, "stats": stats or {}, "dps": 0,
            "suffixes": suffixes}


SUFFIXES = {TIGER: {3: 20, 4: 20}, FROZEN: {7: 16, 87: 30}, HEALING_BONUS: {41: 55}, FROST: {52: 20}}
RECORDS = {
    HAT: record("Master's Hat", "INVTYPE_HEAD", (4, 1), 58, SUFFIXES),
    CLOAK: record("Master's Cloak", "INVTYPE_CLOAK", (4, 1), 56, SUFFIXES),
    GAUNTLETS: record("Slaghide Gauntlets", "INVTYPE_HAND", (4, 2), 56, SUFFIXES, quality=3),
    OPAL_RING: record("Opal Ring", "INVTYPE_FINGER", (4, 0), 55, SUFFIXES),
    PENDANT: record("Prismatic Pendant", "INVTYPE_NECK", (4, 0), 55, SUFFIXES, quality=3, binding=1),
}


class RankingTest(unittest.TestCase):
    """The real data with a capture made up here."""

    @classmethod
    def setUpClass(cls):
        with mock.patch.object(random_suffix, "load", lambda: {}):
            cls.plain = fdb.load(BUILD / "cache" / "ForeverDB")
        with mock.patch.object(random_suffix, "load", lambda: RECORDS), \
                mock.patch.object(random_suffix, "load_rolls", lambda: random_suffix.Rolls({}, NAMES)):
            cls.db = fdb.load(BUILD / "cache" / "ForeverDB")

    def spec(self, cls, slug):
        return next(index for index, spec in self.db.classes[cls]["specs"].items() if spec.get("slug") == slug)

    def ladder(self, cls, slug, slot, mode="pve", db=None, **kwargs):
        return ladders.full_ladder(db or self.db, cls, self.spec(cls, slug), mode, slot, **kwargs)

    def entry(self, item_id, *args, **kwargs):
        return next((entry for entry in self.ladder(*args, **kwargs) if entry.item_id == item_id), None)

    def test_nothing_changes_without_a_capture(self):
        self.assertIsNone(self.plain.suffixes)
        self.assertIsNone(fdb.Database().suffixes)
        for mode in ("pve", "pvp"):
            for entry in self.ladder("PRIEST", "holy", "head", mode, db=self.plain):
                self.assertIsNone(entry.suffix)
        self.assertNotIn("suffixes", luaout.names_file(self.plain))
        self.assertNotIn(":suffix", luaout.lists_file(self.plain, {}))

    def test_the_pieces_the_data_lacks_are_added_where_their_kind_is_worn(self):
        done = self.db.suffixes
        self.assertEqual((done.created, sorted(set(done.placed) & {OPAL_RING, PENDANT})),
                         ([OPAL_RING, PENDANT], [OPAL_RING, PENDANT]))
        self.assertEqual(self.db.gear[OPAL_RING]["inv"], 11)
        for data in self.db.classes.values():
            for pool, entries in data["pools"].items():
                self.assertEqual(sum(item_id == HAT for item_id, _ in entries), int(pool == "head" and any(
                    item_id == HAT for item_id, _ in entries)), "no piece twice")
        # a green that binds when equipped is a world drop, a rare of no known source counts last
        self.assertIn(OPAL_RING, done.world)
        self.assertIn(CLOAK, done.world)
        self.assertNotIn(PENDANT, done.world)
        self.assertEqual(self.db.items[CLOAK]["groups"], {"w"})
        self.assertEqual(self.db.items[CLOAK]["sources"][0], ["w", "0", "0", "k"])
        self.assertEqual(phases.item_phase(self.db.items[CLOAK]), phases.PRE_RAID)
        self.assertEqual(phases.item_phase(self.db.items[PENDANT]), phases.LATER)
        self.assertEqual(self.db.items[HAT]["sources"], self.plain.items[HAT]["sources"], "a known source stays")
        self.assertEqual(self.db.items[OPAL_RING]["flags"], "r")
        for item_id in (HAT, CLOAK, GAUNTLETS):
            self.assertEqual(self.db.items[item_id]["flags"], self.plain.items[item_id]["flags"],
                             "the AoE archives rely on the data's flags")

    def test_a_piece_is_ranked_with_the_suffix_its_spec_likes_best(self):
        for item_id, slot in ((HAT, "head"), (CLOAK, "back"), (OPAL_RING, "finger"), (PENDANT, "neck")):
            entry = self.entry(item_id, "PRIEST", "holy", slot)
            self.assertIsNotNone(entry, slot)
            weights = self.db.classes["PRIEST"]["specs"][self.spec("PRIEST", "holy")]["weights"]["raid"]
            worth = {bonus: sum(weights.get(stat, 0) * value for stat, value in adds.items())
                     for bonus, adds in SUFFIXES.items()}
            self.assertEqual(entry.suffix, max(worth, key=worth.get))
            self.assertAlmostEqual(entry.score, worth[entry.suffix] + weights.get("armor", 0)
                                   * self.db.gear[item_id]["armor"])
            self.assertTrue(entry.random)
            self.assertFalse(entry.estimated)
            self.assertEqual(sum(other.item_id == item_id for other in self.ladder("PRIEST", "holy", slot)), 1)
        self.assertEqual(self.entry(HAT, "PRIEST", "holy", "head").suffix, HEALING_BONUS)
        self.assertEqual(self.entry(GAUNTLETS, "DRUID", "feral", "hands").suffix, TIGER)
        # the plain pieces are in no list, but for a Master's Hat the simulator measured as it is
        self.assertIsNone(self.entry(CLOAK, "PRIEST", "holy", "back", db=self.plain))

    def test_foreverdbs_own_ranking_is_left_alone(self):
        for slot in ("head", "back"):
            before = self.ladder("PRIEST", "holy", slot, db=self.plain, rank_rewards=False)
            after = self.ladder("PRIEST", "holy", slot, rank_rewards=False)
            self.assertTrue(all(entry.suffix is None for entry in after))
            scores = {entry.item_id: entry.score for entry in before}
            self.assertEqual({entry.item_id: entry.score for entry in after if entry.item_id in scores}, scores)

    def test_a_list_ranked_by_simulation_keeps_it_an_estimate(self):
        checked = 0
        for cls, slot, item_id in (("MAGE", "head", HAT), ("ROGUE", "hands", GAUNTLETS), ("MAGE", "neck", PENDANT)):
            for spec in self.db.classes[cls]["specs"]:
                ranked = ladders.slot_ranking(self.db, cls, spec, "pve", slot)
                entries = ladders.full_ladder(self.db, cls, spec, "pve", slot)
                entry = next((entry for entry in entries if entry.item_id == item_id), None)
                if ranked is None or entry is None or entry.suffix is None:
                    continue
                checked += 1
                self.assertTrue(entry.estimated)
                self.assertFalse(entry.can_be_best)
                self.assertLessEqual(entry.score, max(ranked.floor, ranked.scores.get(item_id, 0)))
        self.assertGreater(checked, 0)

    def test_an_estimate_is_capped_at_the_floor_and_never_under_the_plain_pieces(self):
        ranked = simulated.SlotRanking({1: 20.0, 2: 3.0}, scale=0.5, floor=10.0)
        self.assertEqual(random_suffix.estimate(ranked, 9, 8), 4.0)
        self.assertEqual(random_suffix.estimate(ranked, 9, 800), 10.0)
        self.assertEqual(random_suffix.estimate(ranked, 2, 2), 3.0)

    def test_the_choice_of_a_suffix(self):
        db = fdb.Database()
        gear = {"stats": {3: 5}, "armor": 10.0}
        self.assertEqual(random_suffix.dressed(db, 1, gear, lambda worn: 0), (gear, None), "no capture")
        db.suffixes = random_suffix.Dressing(adds={1: {8: {3: 2, "armor": 5}, 7: {3: 2}, 9: {6: 4}}})
        agility = lambda worn: worn["stats"].get(3, 0)   # noqa: E731
        self.assertEqual(random_suffix.dressed(db, 1, gear, agility), ({"stats": {3: 7}, "armor": 10.0}, 7),
                         "the lowest id among equals")
        self.assertEqual(random_suffix.dressed(db, 1, gear, lambda worn: worn["armor"]),
                         ({"stats": {3: 7}, "armor": 15.0}, 8))
        self.assertEqual(random_suffix.dressed(db, 1, gear, lambda worn: -worn["armor"]), (gear, None))
        self.assertEqual(random_suffix.dressed(db, 2, gear, agility), (gear, None), "a piece without suffixes")
        self.assertEqual(gear, {"stats": {3: 5}, "armor": 10.0}, "the plain piece stays plain")

    def test_the_data_files_name_the_suffix(self):
        entry = self.entry(HAT, "PRIEST", "holy", "head")
        self.assertTrue(luaout.encode_entry(entry).startswith(f"{HAT}:"))
        self.assertTrue(luaout.encode_entry(entry).endswith(f":::{HEALING_BONUS}"))
        names = luaout.names_file(self.db)
        self.assertIn(f'[{HEALING_BONUS}]="of Healing",', names)
        self.assertIn(f"{OPAL_RING}|55|Opal Ring", names)
        self.assertIn(":rank:suffix", luaout.lists_file(self.db, {}))


@unittest.skipIf(lupa is None, "lupa is not installed")
class AddonTest(unittest.TestCase):
    """The addon with a Master's Hat of Healing at the head of the Holy Priest's list."""

    @classmethod
    def setUpClass(cls):
        import test_addon   # the game's stand-ins
        cls.test_addon = test_addon

    def game(self, **kwargs):
        def prepare(ns):
            ns.data.suffixes = ns.data.names and game_table(ns)
            text = ns.data.lists["PRIEST"]
            rows = []
            for line in text.splitlines():
                fields = line.split("\t")
                if (fields[0] in ("L", "F") and fields[3] == "head"
                        and (fields[0] == "L" or fields[4] in ("raid:a", "raid:h"))):
                    fields[-1] = f"{HAT}:99990:r::::{HEALING_BONUS} " + " ".join(
                        token for token in fields[-1].split() if not token.startswith(f"{HAT}:"))
                    line = "\t".join(fields)
                rows.append(line)
            ns.data.lists["PRIEST"] = "\n".join(rows)

        def game_table(ns):
            return self.lua_table

        # the table has to belong to the game's own Lua state
        runtime = lupa.LuaRuntime

        def make(*args, **options):
            lua = runtime(*args, **options)
            self.lua_table = lua.table_from({HEALING_BONUS: "of Healing", TIGER: "of the Tiger"})
            return lua

        with mock.patch.object(self.test_addon.lupa, "LuaRuntime", make):
            return self.test_addon.Game(cls="PRIEST", prepare=prepare, spec=("PRIEST", 2), **kwargs)

    def rows(self, game):
        state = game.lua.table_from({"class": "PRIEST", "spec": 2, "list": "pve", "slot": "head"})
        rows, _ = game.ns.Rows.Items(state, True)
        return list(rows.values())

    def test_the_row_carries_the_suffix_and_names_it(self):
        game = self.game()
        row = self.rows(game)[0]
        self.assertEqual((row.id, row.suffix, row.bis), (HAT, HEALING_BONUS, True))
        self.assertTrue(all(other.suffix is None for other in self.rows(game)[1:]))
        items = game.ns["Items"]
        self.assertEqual(items.Name(HAT, HEALING_BONUS), "Master's Hat of Healing")
        self.assertEqual(items.Name(HAT), "Master's Hat")
        self.assertEqual(items.Link(HAT, HEALING_BONUS), "[Master's Hat of Healing]")
        self.assertEqual(items.Ref(HAT, HEALING_BONUS), f"item:{HAT}::::::::::::1:{HEALING_BONUS}")
        self.assertEqual(items.Ref(HAT), HAT)

    def test_the_window_shows_the_full_name_and_says_what_to_look_for(self):
        name = "Master's Hat of Healing"
        for locale, sentence in (("enUS", f"The bonus is random. The one to look for: {name}."),
                                 ("frFR", f"Le bonus est aléatoire. Celui à chercher : {name}.")):
            game = self.game(locale=locale)
            game.ns.Browser.Open()
            window, tooltip = game.ns.Browser.window, game.lua.globals().GameTooltip
            frames = [window.rows[index] for index in range(1, len(window.rowData) + 1)]
            frame = next(frame for frame in frames if frame.data.id == HAT)
            self.assertIn(name, self.test_addon.strip_colors(frame.name.text))
            frame.data.source.percent = "20.8%"
            game.stub.run(frame, "OnEnter")
            lines = [self.test_addon.strip_colors(line[1]) for line in tooltip.lines.values()]
            self.assertIn(sentence, lines)
            self.assertIn(game.ns.L.TIP_SUFFIX_DROP, lines)
            game.stub.run(window.tabs.buttons[3], "OnClick")
            cell = next(cell for cell in game.ns.Character.view.cells.values() if cell.data.id == HAT)
            self.assertIn(name, self.test_addon.strip_colors(cell.name.text))
            self.assertEqual(cell.data.suffix, HEALING_BONUS)

    def test_the_chat_list_names_it(self):
        self.assertTrue(any("[Master's Hat of Healing]" in line for line in self.game().slash("list 2")))

    def test_localized_roll_name_or_consistent_english_fallback(self):
        game = self.game(locale="frFR")
        # A client may know the plain item's name before it knows the name of its particular roll.
        game.stub.itemNames[HAT] = "Chapeau de maître"
        self.assertEqual(game.ns["Items"].Name(HAT, HEALING_BONUS), "Master's Hat of Healing")
        game.lua.execute("""
            C_Item = { GetItemNameByID = function(ref) return "Chapeau de maître" end,
                GetItemInfo = function(ref)
                    return type(ref) == "string" and "Chapeau de maître de soins" or "Chapeau de maître"
                end }
        """)
        game.lua.execute((ADDON / "Items.lua").read_text(encoding="utf-8"), "EasyBIS", game.ns)
        self.assertEqual(game.ns["Items"].Name(HAT, HEALING_BONUS), "Chapeau de maître de soins")

    def test_a_link_says_its_suffix(self):
        items = self.game().ns["Items"]
        self.assertEqual(items.SuffixOf(items.Ref(HAT, TIGER)), TIGER)
        self.assertEqual(items.SuffixOf(f"|Hitem:{HAT}::::::::60:1487::1:2:5239:{TIGER}:1:28:5239:::::|h[x]|h"), TIGER)
        for link in (f"item:{HAT}", f"item:{HAT}::::::::60:1487::1:1:999::::::", None, "nothing"):
            self.assertIsNone(items.SuffixOf(link))

    def test_a_tooltip_says_bis_for_that_suffix_and_the_plain_piece_only(self):
        game = self.game()
        items, lines = game.ns["Items"], game.ns.Tooltip.BuildLines
        holy = lambda link=None: [line.left for line in lines(HAT, link).values() if "Priest" in line.left]   # noqa: E731
        self.assertTrue(holy())
        self.assertEqual(holy(items.Ref(HAT, HEALING_BONUS)), holy())
        self.assertEqual(holy(items.Ref(HAT, TIGER)), [])
        self.assertIn("of Healing", next(line.right for line in lines(HAT).values() if "Priest" in line.left))
        self.assertEqual(holy(f"item:{HAT}::::::::60:1487::1:1:999::::::"), holy(), "a bonus the lists do not know")

    def test_loot_tooltip_uses_the_displayed_link_when_item_data_only_supplies_an_id(self):
        game = self.game()
        items = game.ns["Items"]
        for bonus in (TIGER, HEALING_BONUS):
            tooltip = game.stub.newTooltip()
            tooltip.GetItem = lambda _, bonus=bonus: ("Master's Hat", items.Ref(HAT, bonus))
            for callback in game.stub.itemHooks.values():
                callback(tooltip, game.lua.table(id=HAT))
            self.assertEqual(any("Priest" in row[1] for row in tooltip.lines.values()), bonus == HEALING_BONUS)

    def test_dungeon_goal_matches_the_roll_in_equipment_bags_and_bank(self):
        game = self.game()
        items = game.ns["Items"]
        wrong, wanted = items.Ref(HAT, TIGER), items.Ref(HAT, HEALING_BONUS)
        state = game.lua.table_from({"class": "PRIEST", "spec": 2, "list": "pve"})
        game.lua.execute("""
            equippedRoll, carriedRoll, bankedRoll = ...
            function GetInventoryItemLink(_, slot) if slot == 1 then return equippedRoll end end
            C_Container = {
                GetContainerNumSlots = function(bag) return (bag == 0 or bag == 6) and 1 or 0 end,
                GetContainerItemLink = function(bag) if bag == 0 then return carriedRoll else return bankedRoll end end,
            }
            Enum.BagIndex = { CharacterBankTab_1 = 6, AccountBankTab_1 = 11 }
        """, wrong, wrong, wrong)
        game.stub.itemCounts[HAT] = 3
        game.stub.equipped[HAT] = True

        def goal():
            return next(cell for cell in game.ns.Dungeons.For(state).sheet.values() if cell.id == HAT)

        self.assertEqual((goal().suffix, goal().owned), (HEALING_BONUS, False))
        for count, place in enumerate(("bankedRoll", "carriedRoll", "equippedRoll"), 1):
            game.lua.globals()[place] = wanted
            self.assertTrue(goal().owned)
            self.assertTrue(game.ns.Sources.Owned(HAT, count, HEALING_BONUS))
            self.assertFalse(game.ns.Sources.Owned(HAT, count + 1, HEALING_BONUS))
        game.lua.execute("""
            Enum.BagIndex, NUM_BANKBAGSLOTS, BANK_CONTAINER = {}, 2, -1
            C_Container.GetContainerNumSlots = function(bag) if bag == 5 then error("bank closed") end return 1 end
            C_Container.GetContainerItemLink = function(bag) if bag == -1 then return bankedRoll end end
        """)
        self.assertTrue(game.ns.Sources.Owned(HAT, 2, HEALING_BONUS), "classic bank and equipment")
        game.lua.execute("""
            issecretvalue = function(value) return value == bankedRoll end
            C_Container.GetContainerItemLink = function() return bankedRoll end
        """)
        self.assertFalse(game.ns.Sources.Owned(HAT, 1, HEALING_BONUS), "inaccessible links cannot confirm a roll")

    def test_dungeon_tracks_two_selected_lists_that_want_different_rolls(self):
        game = self.game()
        state = game.lua.table_from({"class": "PRIEST", "spec": 2, "list": "pve"})
        game.lua.execute("""
            local ns, other = ...
            local original = ns.Ladders.For
            ns.Ladders.For = function(class, spec, list)
                local slots = original(class, spec, list)
                if list == "pvp" then slots.head.best[1].suffix = other end
                return slots
            end
        """, game.ns, TIGER)
        game.ns.Dungeons.ToggleList(state, "pvp")
        rolls = [cell.suffix for cell in game.ns.Dungeons.For(state).sheet.values() if cell.id == HAT]
        self.assertCountEqual(rolls, [HEALING_BONUS, TIGER])

    def test_the_auction_house_counts_that_suffix_only(self):
        source = (ADDON / "UI" / "AuctionHouse.lua").read_text(encoding="utf-8")
        self.assertIn("ns.Items.SuffixOf(link) == wanted[id].suffix", source)
        lua = lupa.LuaRuntime(unpack_returned_tuples=True)
        seen = lua.execute("""
            local ns, frame, offered = {}, {}, {}
            function CreateFrame() return { SetScript = function(_, kind, f) frame[kind] = f end,
                RegisterEvent = function() end, UnregisterEvent = function() end } end
            local rows = { { quantity = 1, buyoutAmount = 5, itemLink = "wrong" },
                           { quantity = 1, buyoutAmount = 9, itemLink = "right" } }
            C_AuctionHouse = { GetItemKeyInfo = function() return { isCommodity = false } end,
                IsThrottledMessageSystemReady = function() return true end, SendSellSearchQuery = function() end,
                HasFullItemSearchResults = function() return true end,
                GetNumItemSearchResults = function() return #rows end,
                GetItemSearchResultInfo = function(_, i) return rows[i] end }
            assert((loadstring or load)(SOURCE))("EasyBIS", ns)
            ns.AuctionScan.Start({ 7 }, function() end, function(key, price, link) offered = { price, link } end,
                function() end, WANTS)
            frame.OnUpdate(nil, 0.1)
            frame.OnEvent(nil, "ITEM_SEARCH_RESULTS_UPDATED",
                { itemID = 7, itemLevel = 0, itemSuffix = 0, battlePetSpeciesID = 0 })
            return offered
        """.replace("SOURCE", "[=====[" + (ADDON / "AuctionScan.lua").read_text(encoding="utf-8") + "]=====]")
            .replace("WANTS", 'function(_, link) return link == "right" end'))
        self.assertEqual(list(seen.values()), [9, "right"])


if __name__ == "__main__":
    unittest.main()
