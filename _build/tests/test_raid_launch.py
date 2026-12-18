"""Verify that the first Forever raid observations reach the live catalogue."""
from pathlib import Path
import sys
import unittest

BUILD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BUILD), str(BUILD / "tests")]

import fdb
import ladders
import luaout
import phases
import raid_launch
import raid_sim_profiles
import test_addon


class RaidLaunchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fdb.load(BUILD / "cache/ForeverDB")

    def test_loot_includes_non_equipment_and_both_raid_routes(self):
        output = luaout.items_file(self.db, {})
        self.assertIn("279031|Corrupted Helm of the Warden|r|s|d^249^Onyxia^^1^w", output)
        self.assertNotIn(279031, self.db.gear)
        self.assertEqual({source[1] for source in self.db.items[279318]["sources"]}, {"2981", "3052"})
        self.assertIn("279318|Pattern: Fel Cape|", output)
        self.assertIn('[3052]="Barrow Deeps^raid^2482^Mount Hyjal"', output)

    def test_confirmed_gear_respects_its_phase_class_and_stats(self):
        self.assertEqual(phases.item_phase(self.db.items[278209]), 1)
        self.assertEqual(self.db.gear[278209]["stats"][45], 94)
        self.assertEqual(self.db.gear[278209]["weapon_hit"], [57, 107, 2.6])
        self.assertEqual(self.db.gear[278443]["stats"][32], 21)
        for item, pool, allowed in ((278207, "chest", {"PALADIN", "WARRIOR"}),
                                    (278963, "ranged", {"SHAMAN"})):
            self.assertEqual({cls for cls, data in self.db.classes.items()
                              if any(i == item for i, _ in data["pools"][pool])}, allowed)

    def test_twisted_bough_starts_at_nythus_for_three_classes(self):
        staff = 266151
        route, = raid_launch.read()["items"][str(staff)]["sources"]
        self.assertEqual((route["npcs"], raid_launch.source_origin(route["evidence"])), ([250078], "s"))
        self.assertFalse(route.get("sample") or route.get("samples"))
        self.assertIn(["d", "2981", "Nythus the Dreambound", "", "1", "s"], self.db.items[staff]["sources"])
        self.assertEqual(phases.item_phase(self.db.items[staff]), 1)
        allowed = {"PRIEST", "SHAMAN", "DRUID"}
        self.assertEqual(self.db.class_only[staff], allowed)
        gear = self.db.gear[staff]
        self.assertEqual((gear["inv"], gear["kind"], gear["weapon_hit"]), (17, "2.10", [109, 165, 3.0]))
        self.assertEqual((gear["stats"][41], gear["stats"][42]), (176, 58))
        for cls in self.db.classes:
            with self.subTest(cls=cls):
                ranking = ladders.full_ladder(self.db, cls, 1, "pve", "main")
                self.assertEqual(any(p.item_id == staff for p in ranking), cls in allowed)
        for reward in ("266152", "266153"):
            self.assertNotIn(reward, raid_launch.read()["items"])

    def test_new_native_export_retains_tooltip_omissions_and_accepts_changes(self):
        rows = raid_launch.read()["items"]
        row = rows["278209"]  # release-day native sheet omitted the fist weapon's spell power
        native = {"stats": {6: 10, 7: 11, 135: 18}, "armor": 0, "dps": 31.5}
        merged = raid_launch._gear(row, native, True)
        self.assertEqual((merged["stats"][45], merged["dps"], merged["weapon_hit"]), (94, 31.54, [57, 107, 2.6]))
        native["stats"] = {7: 18, 45: 101, 135: 18}  # Spirit removed, spell power now recorded
        native["dps"] = 35
        merged = raid_launch._gear(row, native, True)
        self.assertEqual(merged, native)
        self.assertEqual(raid_launch._gear(rows["278551"], {"stats": {6: 10, 7: 11}, "armor": 0, "dps": 0},
                                           True)["stats"], {6: 10, 7: 11, 41: 176, 42: 58})
        native = {"stats": {4: 10, 7: 32, 12: 11}, "armor": 938, "dps": 0}
        corrected = raid_launch._gear(rows["278207"], native, True)
        self.assertEqual((corrected["armor"], corrected["stats"][50]), (738, 200))
        self.assertEqual(raid_launch._gear(rows["278207"], corrected, True), corrected)

    @unittest.skipIf(test_addon.lupa is None, "lupa is not installed")
    def test_secondary_raid_routes_follow_phase_source_and_zone(self):
        game = test_addon.Game(cls="WARRIOR", spec=("WARRIOR", 1), saved="EasyBISDB={altCount=6}")
        ns = game.ns
        game.lua.eval("function(s,ns) assert(load(s))('EasyBIS',ns) end")(luaout.items_file(self.db, {}), ns)
        state = game.lua.table_from({"class": "WARRIOR", "spec": 1, "list": "pve", "slot": "waist"})

        def find(category=None, zone=None):
            state.source, state.zone = category, zone
            rows, facets = ns.Rows.Items(state)
            return next((row for row in rows.values() if row.id == 272403), None), facets

        ns.SetPhase(ns, 1)
        base, facets = find()
        self.assertEqual(base.source.detail, "Pix Xizzix")
        self.assertTrue(facets.sources.raid and facets.zones["Hyjal Summit"])
        raid, _ = find("raid", "Hyjal Summit")
        self.assertEqual((raid.source.detail, raid.source.origin, raid.primarySource.detail),
                         ("Ancient of Decay", "w", "Pix Xizzix"))
        self.assertEqual(find(zone="Hyjal Summit")[0].source.detail, "Ancient of Decay")
        self.assertIsNone(find("vendor", "Hyjal Summit")[0])
        ns.Browser.Open()
        ns.Browser.ItemTooltip(ns.Browser.window, base)
        tip = [line[1] for line in game.lua.globals().GameTooltip.lines.values()]
        self.assertTrue(any("Ancient of Decay" in line for line in tip))
        pattern = ns.Sources.Describe(279318)
        self.assertEqual({pattern.zone, pattern.alternatives[1].zone}, {"Hyjal Summit", "Barrow Deeps"})
        ns.SetPhase(ns, 0)
        self.assertIsNone(find("raid", "Hyjal Summit")[0])
        self.assertFalse(find()[1].zones["Hyjal Summit"])
        window = ns.Browser.window
        game.stub.run(window.available, "OnClick")
        # Available now caps future phases but respects a pre-raid selection.
        self.assertEqual(ns.Phase(), 0)
        ns.SetPhase(ns, 1)
        ns.Browser.ShowSource("raid", "pve")
        shown = next(r for r in window.rowData.values() if r.id == 272403)
        self.assertEqual((ns.Phase(), shown.source.detail), (1, "Ancient of Decay"))
        game.stub.run(window.available, "OnClick")
        ns.SetPhase(ns, 0)
        ns.Browser.ShowSlot("waist", "pve")
        shown = next(r for r in window.rowData.values() if r.id == 272403)
        self.assertEqual((ns.Phase(), shown.source.detail, shown.source.alternatives), (0, "Pix Xizzix", None))

    def test_existing_vendor_and_evidence_status_survive(self):
        existing = self.db.items[272403]
        self.assertEqual(phases.item_phase(existing), phases.PRE_RAID)
        self.assertEqual(existing["groups"], {"v", "r"})
        self.assertEqual(phases.shown_sources(existing)[0][:2], ["V", "227853"])
        self.assertEqual(existing["sources"][-1], ["d", "2981", "Ancient of Decay", "", "1", "w"])
        self.assertIn(["d", "2981", "Tracker Stillwind", "", "1", "w"], self.db.items[16665]["sources"])
        self.assertIn("s", self.db.items[16665]["flags"])

    def test_item_and_route_evidence(self):
        rows = raid_launch.read()["items"]
        self.assertEqual(raid_launch.read()["asOf"], "2026-12-10")
        for token in (279024, 279025, 279026):
            route, = rows[str(token)]["sources"]
            self.assertEqual((route["instance"], route["encounter"]), (2981, "The Wild King"))
            self.assertIn(raid_launch.source_origin(route["evidence"]), {"s", "w"})
        for item, npc in ((16665, 250074), (279024, 250079)):
            route, = rows[str(item)]["sources"]
            self.assertEqual(raid_launch.source_origin(route["evidence"]), "w")
            self.assertTrue(any(sample["npcId"] == npc and sample["outOf"] >= sample["count"] > 0
                                for sample in route["samples"]))
        self.assertEqual(rows["278217"]["asOf"], "2026-12-11")
        self.assertEqual(self.db.gear[278217]["weapon_hit"], [167, 251, 3.4])
        self.assertEqual(self.db.gear[278433]["stats"][38], 36)
        self.assertEqual(self.db.gear[278930]["stats"][32], 14)
        self.assertEqual((self.db.gear[278258]["armor"], self.db.gear[278258]["stats"][50]), (599, 230))
        self.assertEqual(self.db.gear[278658]["stats"][48], 44)
        self.assertEqual(self.db.game_classes[278278], {"PALADIN"})
        for keys, label in ((["wowhead-guide", "atlas"], "c"), (["flp", "atlas"], "s"),
                            (["wowhead-tooltip", "wowhead-npc"], "s"),
                            (["flp", "wowhead-counted"], "w")):
            self.assertEqual(raid_launch.source_origin(keys), label)

    def test_pre_raid_dungeon_books_and_plans_keep_their_raid_sources(self):
        for i in (12717, 17414, 17683, 22393):
            item = self.db.items[i]
            self.assertEqual(phases.item_phase(item), phases.PRE_RAID)
            self.assertEqual(item["groups"], {"d", "r"})
            listed = phases.shown_sources(item)
            self.assertEqual({s[1] for s in listed[:2]}, {"229", "329"}, i)
            self.assertTrue(all(phases.source_phase(s) == 1 for s in listed[2:]), i)
        for i in (22890, 22891):
            self.assertEqual(phases.item_phase(self.db.items[i]), 1, i)

        if test_addon.lupa:
            game = test_addon.Game()
            ns = game.ns
            game.lua.eval("function(s,ns) assert(load(s))('EasyBIS',ns) end")(luaout.items_file(self.db, {}), ns)
            ns.SetPhase(ns, 0)
            self.assertEqual(ns.Sources.Describe(12717).detail, "Plague Ghoul")
            self.assertIsNone(ns.Raids.Drops(12717))
            ns.SetPhase(ns, 1)
            self.assertEqual(ns.Raids.Drops(12717)[1].instance, 3052)

    def test_confirmed_raid_near_launch_routes_and_equipment(self):
        results = (
            (278410, "2981", "Tracker Stillwind"),
            (278538, "2981", "Anara Chillwind"),
            (278667, "3052", "Well of Sorrow"),
            (279495, "3052", "Well of Sorrow"),
            (278501, "2981", "Elder Minderel"),
            (278314, "2981", "Elder Minderel"),
            (278321, "2981", "Elder Minderel"),
            (278454, "2981", "Council of Thorns"),
            (278544, "2981", "Elder Minderel"),
        )
        for item, instance, boss in results:
            with self.subTest(item=item):
                self.assertIn(["d", instance, boss, "", "1", "w"], self.db.items[item]["sources"])
                self.assertEqual(phases.item_phase(self.db.items[item]), 1)
        self.assertEqual(self.db.gear[279495]["stats"][88], 54)
        self.assertEqual(self.db.gear[278667]["weapon_hit"], [96, 180, 1.8])
        self.assertEqual(self.db.gear[278454]["stats"][45], 94)
        self.assertEqual(self.db.gear[278454]["weapon_hit"], [37, 70, 1.7])
        for item in (279312, 279313, 279319):
            for instance in ("2981", "3052"):
                self.assertIn(["d", instance, "Trash", "", "1", "w"], self.db.items[item]["sources"])

    def test_equipment_reaches_phase_one_rankings_without_entering_pre_raid(self):
        waists = ladders.full_ladder(self.db, "PALADIN", 4, "pvp", "waist")
        for phase, expected in ((phases.PRE_RAID, 272405), (1, 278393)):
            flt = ("a", False, False, phase, False, None)
            visible = [e.item_id for e in waists if e.passes(flt)]
            self.assertEqual(visible[0], expected)
            for raid_waist in (278240, 278393):
                self.assertEqual(raid_waist in visible, phase == 1)

    def test_december_16_counts_prison_loot_and_current_gear(self):
        rows = raid_launch.read()["items"]
        for token in (279025, 279026):
            route, = rows[str(token)]["sources"]
            self.assertEqual(raid_launch.source_origin(route["evidence"]), "w")
            self.assertTrue(any(sample["npcId"] == 250079 and sample["count"] > 0
                                for sample in route["samples"]))
        for item in (278913, 278946, 278988):
            route, = rows[str(item)]["sources"]
            self.assertEqual((route["instance"], route["encounter"], route["npcs"]),
                             (3052, "Umbrinoth", [259913]))
            self.assertIn("player-report", route["evidence"])
            self.assertEqual(phases.item_phase(self.db.items[item]), 1)
        self.assertEqual(self.db.gear[280208]["stats"][45], 18)
        self.assertEqual(self.db.gear[278223]["stats"][41], 184)
        self.assertEqual(self.db.game_classes[278460], {"DRUID"})

    def test_wild_god_trinkets_share_one_equipped_slot(self):
        favorites = (278487, 291869)
        gear = [{} for _ in range(17)]
        for item in favorites:
            self.assertEqual(self.db.items[item]["limit"], "721")
            gear[12] = {"id": item}
            self.assertIsNone(raid_sim_profiles.gear_problem(gear, self.db, "a"))
        gear[12:14] = [{"id": item} for item in favorites]
        self.assertEqual(raid_sim_profiles.gear_problem(gear, self.db, "a"), "unique-equipped category: 721")

    def test_prison_loot_from_npcs_and_reward_chests(self):
        rows = raid_launch.read()["items"]
        for item, boss, chest in ((269027, "Sonya Darkhallow", 651023),
                                  (279037, "Sonya Darkhallow", 651023),
                                  (278671, "Del'lynar Songwood", 665113),
                                  (278507, "Nythus the Dreambound", 673725)):
            route = next(source for source in rows[str(item)]["sources"] if source["encounter"] == boss)
            self.assertEqual(raid_launch.source_origin(route["evidence"]), "w")
            self.assertTrue(any(sample["objectId"] == chest and 0 < sample["count"] <= sample["outOf"]
                                for sample in route["chestSamples"]))
        for item in (279034, 279035, 279036):
            route, = rows[str(item)]["sources"]
            self.assertEqual(route["npcs"], [259905])
            self.assertEqual(raid_launch.source_origin(route["evidence"]), "w")
        route, = rows["278441"]["sources"]
        self.assertEqual(route["encounter"], "Nythus the Dreambound")
        self.assertEqual(route["chestSamples"][0]["objectId"], 673725)
        self.assertEqual(self.db.gear[269027]["stats"][7], -11)
        self.assertEqual(self.db.gear[278671]["stats"][45], 98)
        self.assertEqual((self.db.gear[278924]["armor"], self.db.gear[278924]["stats"][50]), (134, 60))
        self.assertEqual(self.db.gear[278985]["stats"][6], -10)

    def test_all_encounters_with_drops_and_equipment_are_distinct(self):
        rows = raid_launch.read()["items"]
        encounters = {(s["instance"], s["encounter"]) for row in rows.values() for s in row["sources"]
                      if s["encounter"] != "Trash"}
        self.assertTrue({(2981, "The Wild King"), (2981, "Council of Thorns"),
                         (3052, "Well of Sorrow"), (249, "Onyxia")} <= encounters)
        self.assertNotIn((2981, "Elder Sendariel"), encounters)
        self.assertTrue(all(source["evidence"] for row in rows.values() for source in row["sources"]))
        for number, row in rows.items():
            routes = [(s["instance"], s["encounter"]) for s in row["sources"]]
            self.assertEqual(len(routes), len(set(routes)), number)
            self.assertEqual(int(number) in self.db.gear, row["category"] == "gear", number)


if __name__ == "__main__":
    unittest.main()
