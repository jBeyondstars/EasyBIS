"""Exercise the audit through the build inputs and the lists shipped to the WoW client."""
import sys
import unittest
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BUILD), str(BUILD / "tests")]

import audited_gear
import fdb
import ladders
import situational_gear
from test_addon import Game, lupa


class EquipmentAuditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fdb.load(BUILD / "cache" / "ForeverDB")

    def test_exact_dungeon_items_are_obtainable_in_the_owners_slot(self):
        for item, (cls, slot, name) in audited_gear.DUNGEON_ITEMS.items():
            with self.subTest(item=item, cls=cls, slot=slot):
                self.assertIn(item, dict(self.db.classes[cls]["pools"][slot]))
                self.assertEqual(self.db.class_only[item], {cls})
                record = self.db.items[item]
                self.assertEqual(record["name"], name)
                self.assertEqual(record["side"], "")
                self.assertEqual(ladders.phases.item_phase(record), 0)
                if cls != "ROGUE":
                    self.assertIn("s", record["flags"])

    def test_live_turn_ins_for_both_sides_and_cross_faction_classes(self):
        for item, alliance, horde in ((226829, 84200, 84207), (226953, 84151, 84158),
                                      (226985, 84150, 97411), (227013, 97450, 84208)):
            sources = self.db.items[item]["sources"]
            self.assertEqual({q[4]: int(q[1]) for q in sources if q[0] == "q"},
                             {"a": alliance, "h": horde})
        self.assertIn("s", self.db.items[226829]["flags"])

    def test_retained_namesakes_keep_their_evidence_and_phase(self):
        for item in range(18465, 18474):
            self.assertIn("s", self.db.items[item]["flags"])
            self.assertEqual(len(self.db.class_only[item]), 1)
        for item in (20177, 20179):
            record = self.db.items[item]
            self.assertEqual((record["side"], record["sources"][0][-1]), ("h", "c"))
        for item in (21198, 21210, 22589, 22630, 22631, 22632):
            self.assertEqual(ladders.phases.item_phase(self.db.items[item]), 9)

    def test_captured_shoulder_variants_remain_class_restricted(self):
        for item, owner in ((226778, "DRUID"), (226936, "MAGE"), (226969, "PALADIN"), (227003, "SHAMAN")):
            self.assertEqual(self.db.class_only[item], {owner})
        for mode in ladders.MODES:
            rows = ladders.full_ladder(self.db, "PALADIN", 4, mode, "shoulder")
            self.assertNotIn(227003, [e.item_id for e in rows])

    def test_effect_trinkets_have_role_appropriate_options_and_sources(self):
        for cls, spec, expected in (("DRUID", 2, {19287, 19289}),
                                    ("PRIEST", 2, {268873, 19288, 19290}),
                                    ("ROGUE", 2, {19287, 19289})):
            shown = set(situational_gear.item_ids(cls, spec, "pve", "trinket"))
            self.assertTrue(expected <= shown, (cls, spec, expected - shown))
        for item in audited_gear.TRINKETS:
            self.assertTrue(self.db.items[item]["sources"])
        self.assertNotIn(19289, situational_gear.item_ids("PRIEST", 2, "pve", "trinket"))

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_catalogue_serves_exact_ids_even_outside_the_visible_alternatives(self):
        game = Game()
        expected = set(audited_gear.DUNGEON_ITEMS) | set(audited_gear.TRINKETS) | set(audited_gear.CATALOG_ADDITIONS)
        for item in expected:
            with self.subTest(item=item):
                self.assertIsNotNone(game.ns.Items.Get(item))
                self.assertEqual(game.ns.Items.Get(item).name, self.db.items[item]["name"])

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_dungeon_set_vendor_matches_the_selected_faction(self):
        for faction, vendor in (("Alliance", "Deliana"), ("Horde", "Mokvar")):
            game = Game(faction=faction)
            for item in (226773, 226825):
                source = game.ns.Sources.Describe(item)
                self.assertEqual(source.detail, "Saving the Best for Last")
                self.assertEqual(source.vendor.detail, vendor, (item, faction))

    def test_competing_thresholds_share_no_slots(self):
        base = ((1, 100), (2, 100), (3, 100), (4, 100))
        groups = ((1, ((2, 50),), ((0, 10, 90), (1, 11, 90))),
                  (2, ((2, 65),), ((1, 20, 90), (2, 21, 90))),
                  (3, ((2, 45),), ((2, 30, 95), (3, 31, 95))))
        self.assertEqual(audited_gear._outfit(base, groups), (10, 11, 30, 31))
        self.assertEqual(audited_gear._outfit(base, ((1, ((2, 5),), groups[0][2]),)), (1, 2, 3, 4))

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_healing_pairs_and_faction_filters(self):
        profiles = (
            ("PALADIN", 1, "hands", "feet", (273363, 273365), (274256, 274258)),
            ("PRIEST", 1, "shoulder", "feet", (272678, 273443), (272650, 272611)),
            ("PRIEST", 2, "shoulder", "feet", (272678, 273443), (272650, 272611)),
            ("SHAMAN", 3, "hands", "shoulder", (274220, 274222), (273358, 273360)),
            ("DRUID", 3, "shoulder", "chest", (273375, 273380), (272642, 272626)),
        )
        game = Game()
        for cls, spec, first, second, alliance, horde in profiles:
            data = game.ns.Ladders.Decode(cls)
            for side, expected in (("a", alliance), ("h", horde)):
                with self.subTest(cls=cls, spec=spec, side=side):
                    flt = game.lua.table(side=side, phase=0, alternatives=6, pvpRewards=True, rankCap=9)
                    picks = game.ns.Ladders.Compute(data, spec, "pve", flt)
                    self.assertEqual((picks[first].best[1].id, picks[second].best[1].id), expected)
                    flt.pvpRewards = False
                    picks = game.ns.Ladders.Compute(data, spec, "pve", flt)
                    for slot, item in zip((first, second), expected):
                        self.assertNotIn(item, [p.id for rows in (picks[slot].best, picks[slot].alts)
                                                for p in rows.values()])

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_observed_only_tank_bis_respects_the_faction(self):
        game = Game()
        for cls, slot, a, h in (("DRUID", "head", 272733, 14539), ("PALADIN", "feet", 272718, 274226)):
            data = game.ns.Ladders.Decode(cls)
            for side, expected in (("a", a), ("h", h)):
                flt = game.lua.table(side=side, phase=0, alternatives=6, pvpRewards=True, rankCap=9, seenOnly=True)
                self.assertEqual(game.ns.Ladders.Compute(data, 2, "pve", flt)[slot].best[1].id, expected)

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_raid_outfits_are_equipped_together_in_the_client(self):
        game = Game()
        for cls, spec, count in (("ROGUE", 1, 4), ("ROGUE", 2, 4), ("ROGUE", 3, 4), ("HUNTER", 1, 2)):
            data = game.ns.Ladders.Decode(cls)
            trials = audited_gear.raid_trials(cls, spec)
            self.assertEqual(len(trials), 4 if cls == "ROGUE" else 2)
            for trial in trials:
                with self.subTest(profile=trial["profile"], side=trial["side"], honor=trial["honor"]):
                    flt = game.lua.table(side=trial["side"], phase=0, alternatives=6,
                                         pvpRewards=trial["honor"], rankCap=9)
                    result = game.ns.Ladders.Compute(data, spec, "pve", flt)
                    ids = {result[s].best[1].id for s in audited_gear.ARMOR}
                    family = set(range(226825, 226833)) if cls == "ROGUE" else {15063, 15062}
                    self.assertGreaterEqual(len(ids & family), count)
                    self.assertEqual({s: result[s].best[1].id for s in trial["pieces"]}, trial["pieces"])
                    for slot in trial["pieces"]:
                        self.assertEqual(result[slot].best[1].bisContext, "set")
                        self.assertEqual(result[slot].standalone.bisContext, "standalone")
                        self.assertIn(result[slot].standalone.id, trial["reference"])
                    self.assertGreater(trial["gain"], 2 * trial["se"])
