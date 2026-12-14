"""Regression checks for the live Phase 1 dungeon selector and archived trials."""

# ruff: noqa: E402
import sys
import unittest
from copy import deepcopy
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS.parent), str(TESTS)]

import aoe_phase1 as p1
import aoe_eligibility
import fdb
import luaout
import phases
from test_addon import Game, lupa


class PhaseOneCampaign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fdb.load(p1.HERE / "cache/ForeverDB")
        cls.archive, cls.used = p1.read(cls.db)
        cls.profiles = p1.profiles()

    def test_published_data(self):
        rendered, used = p1.lua_file(self.db, luaout._header, luaout._aoe_lua)
        data = p1.HERE.parent / "Data"
        self.assertEqual(rendered, (data / "AoePhase1.lua").read_text(encoding="utf-8"))
        self.assertEqual(len(self.archive), 21)
        catalog = {
            int(line.split("|")[0])
            for line in (data / "Items.lua").read_text(encoding="utf-8").splitlines()
            if line.split("|")[0].isdigit()
        }
        self.assertFalse(used - catalog)

    def test_reject_incomplete_or_inconsistent_measurements(self):
        p = self.profiles["MAGE 2"]
        for field in ("duplicate", "score", "wave", "weapons", "faction"):
            with self.subTest(field=field):
                record = deepcopy(self.archive["MAGE 2"]["sides"]["a"])
                rings = record["slots"]["finger"]["items"]
                if field == "duplicate":
                    rings.append(rings[0])
                elif field == "score":
                    rings[0]["score"] += 1
                elif field == "wave":
                    rings[0]["routePackDamage"][1] += 10
                elif field == "weapons":
                    record["priority"]["sets"].pop()
                else:
                    rings[0]["id"] = 19120
                with self.assertRaises(ValueError):
                    p1.validate(self.db, "MAGE 2", p, "a", record)

    def test_all_profiles_limits_partners_and_filters(self):
        for key, entry in self.archive.items():
            for side, data in entry["sides"].items():
                for seen, limit in ((False, 1), (False, 2), (True, 1)):
                    with self.subTest(key=key, side=side, seen=seen, limit=limit):
                        slots = p1.rankings(self.db, self.profiles[key], data, seen, limit)
                        goals = []
                        for slot, block in slots.items():
                            rows = block["items"]
                            ids = [row["id"] for row in rows]
                            self.assertEqual(len(ids), len(set(ids)))
                            self.assertLessEqual(len(ids), block["goals"] + 6)
                            goals.extend(ids[: block["goals"]])
                            if not seen:
                                self.assertTrue(ids)
                            for row in rows:
                                for i in [row["id"], row.get("partner"), row.get("pairedItem")]:
                                    if i:
                                        self.assertLessEqual(phases.item_phase(self.db.items[i]), 1)
                                        if seen:
                                            self.assertIn("s", self.db.items[i]["flags"])
                        if not seen:
                            self.assertTrue(any(phases.item_phase(self.db.items[i]) == 1 for i in goals))
                            self.assertEqual(slots["finger"]["goals"], 2)
                            self.assertEqual(slots["trinket"]["goals"], 2)
                        self.assertLessEqual(
                            sum(self.db.items[i]["limit"] == "ArtisansTier" for i in goals), limit
                        )
                        gear = []
                        for slot in p1.short.EQUIPMENT_SLOTS:
                            block = slots.get(slot.rstrip("12"), {})
                            index = int(slot.endswith("2"))
                            gear.append(
                                {"id": block["items"][index]["id"]} if index < block.get("goals", 0) else {}
                            )
                        self.assertIsNone(p1.gear_problem(gear, self.db, side, artisan_limit=limit))
                        self.assertLessEqual(len({18403, 18404, 18406}.intersection(goals)), 1)
                        for slot in ("finger", "trinket"):
                            if slots[slot]["goals"] == 2:
                                x, y = slots[slot]["items"][:2]
                                self.assertEqual((x["pairedItem"], y["pairedItem"]), (y["id"], x["id"]))
                        if slots["main"]["goals"]:
                            first = slots["main"]["items"][0]
                            off = slots.get("off", {"goals": 0})
                            if first["partner"]:
                                self.assertEqual(off["goals"], 1)
                                self.assertEqual(
                                    (off["items"][0]["id"], off["items"][0]["partner"]),
                                    (first["partner"], first["id"]),
                                )
                            else:
                                self.assertEqual(off["goals"], 0)

    def test_hybrids_and_relics_are_measured(self):
        for key, slot, iid in (
            ("WARRIOR 2", "waist", 279497),
            ("HUNTER 2", "waist", 278308),
            ("SHAMAN 2", "ranged", 278440),
            ("PALADIN 3", "ranged", 278278),
            ("WARLOCK 1", "feet", 278463),
        ):
            for data in self.archive[key]["sides"].values():
                self.assertIn(iid, [r["id"] for r in data["slots"][slot]["items"]])

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_pre_raid_candidates_retested_for_phase_one(self):
        ns = Game().ns
        for key, idx in aoe_eligibility.dungeon_specializations(self.db).items():
            for side, data in self.archive[key]["sides"].items():
                original = ns.data.aoe.lists[f"{key.split()[0]}:{idx}:{side}"]
                for slot, block in original.items():
                    if slot in ("main", "off"):
                        measured = {row[slot] for row in data["weapons"]["items"]}
                    else:
                        measured = {row["id"] for row in data["slots"][slot]["items"]}
                    old = {block[i][1] for i in range(1, len(block) + 1)}
                    self.assertFalse(old - measured, (key, side, slot, old - measured))

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_lua_phase_roundtrip_and_measured_lists(self):
        game = Game(saved="EasyBISDB={altCount=6}")
        ns = game.ns
        for side in "ah":
            ns.SetSide(ns, side)
            for phase in (0, 1, 9, 0):
                ns.SetOption(ns, "availableNow", False)
                ns.SetPhase(ns, phase)
                for key, idx in aoe_eligibility.dungeon_specializations(self.db).items():
                    cls = key.split()[0]
                    actual = ns.Rows.AoeList(cls, idx)
                    original = ns.data.aoe.lists[f"{cls}:{idx}:{side}"]
                    self.assertEqual(set(actual.keys()), set(original.keys()))
                    for slot, rows in actual.items():
                        if phase == 0:
                            self.assertEqual(
                                [rows[n][1] for n in range(1, len(rows) + 1)],
                                [original[slot][n][1] for n in range(1, len(original[slot]) + 1)],
                            )
                        else:
                            self.assertIsNotNone(rows.goals)
                            self.assertGreater(rows.shortBaseline, 0)
                            self.assertGreater(rows.routeBaseline, 0)
        self.assertIsNone(ns.Rows.AoeList("PRIEST", 1))
        self.assertIsNone(ns.Rows.AoeList("HUNTER", 3))

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_lua_filters_follow_archive_on_both_sides(self):
        game = Game(saved="EasyBISDB={altCount=6}")
        ns = game.ns
        ns.SetPhase(ns, 1)
        game.lua.execute(
            "C_QuestLog = { IsQuestFlaggedCompleted = function(q) return q == 96411 and unlock end }"
        )
        picks = game.lua.eval("""function(rows, samples)
            local result = {}
            for rank, row, goal in rows.AoePicks(samples, true) do
                result[rank] = goal and row[1] or -row[1]
            end
            return result
        end""")
        for side in "ah":
            ns.SetSide(ns, side)
            for seen, unlock in ((False, False), (False, True), (True, True), (True, False)):
                game.lua.globals().unlock = unlock
                ns.SetOption(ns, "seenOnly", seen)
                for key, idx in aoe_eligibility.dungeon_specializations(self.db).items():
                    data = self.archive[key]["sides"][side]
                    expected = p1.rankings(self.db, self.profiles[key], data, seen, 2 if unlock else 1)
                    actual = ns.Rows.AoeList(key.split()[0], idx)
                    for slot, block in expected.items():
                        shown = picks(ns.Rows, actual[slot])
                        self.assertEqual(
                            [shown[i] for i in range(1, len(shown) + 1)],
                            [
                                r["id"] * (1 if n < block["goals"] else -1)
                                for n, r in enumerate(block["items"])
                            ],
                            (side, key, slot, seen, unlock),
                        )

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_unknown_effect_in_french_tooltip(self):
        game = Game(
            cls="PALADIN",
            spec=("PALADIN", 3),
            locale="frFR",
            saved="EasyBISCharDB={aoe=true, phase=1} EasyBISDB={altCount=6, listAlts=true}",
        )
        ns = game.ns
        ns.Browser.Open()
        window = ns.Browser.window
        ns.Browser.ShowSlot("main", "aoe")
        index = next(k for k, row in window.rowData.items() if row.id == 278217)
        game.stub.run(window.rows[index], "OnEnter")
        lines = [line[1] for line in game.lua.globals().GameTooltip.lines.values()]
        self.assertTrue(any("fréquence reste inconnue" in line for line in lines))
        self.assertEqual(ns.Browser.ScoreInfo("PALADIN", 3, "aoe")[5], ns.L.AOE_PHASE_ONE)

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_tracking_and_tooltip_refresh_when_phase_changes(self):
        game = Game(cls="HUNTER", spec=("HUNTER", 2), saved="EasyBISCharDB={aoe=true} EasyBISDB={altCount=6}")
        ns = game.ns
        ns.Browser.Open()
        state = ns.Browser.state
        ns.Dungeons.ToggleList(state, "aoe")
        ns.Dungeons.ToggleList(state, "pve")
        ns.SetOption(ns, "listAlts", False)
        for phase in (1, 0, 1):
            ns.SetPhase(ns, phase)
            rows = [r for r in ns.Browser.window.rowData.values() if r.kind == "item"]
            goals = [r for r in rows if r.bis]
            ids = {r.id for r in goals}
            self.assertEqual(len([r for r in goals if r.slot == "finger"]), 2 if phase else 1)
            raids = ns.Raids.For(state)
            tracked = {r.id for r in raids.rows.values() if r.runs}
            self.assertEqual(bool(tracked), bool(phase))
            self.assertFalse(tracked - ids)
            if phase:
                target = next(i for i in tracked if phases.item_phase(self.db.items[i]) == 1)
                self.assertTrue(any("AoE/Dung" in right for _, right in game.lines(target)))
            else:
                self.assertFalse(any("AoE/Dung" in right for _, right in game.lines(target)))
            self.assertFalse({r.id for r in ns.Dungeons.For(state).rows.values()} - ids)


if __name__ == "__main__":
    unittest.main()
