"""Verify the shipped raid-token exchange independently of the direct-drop catalogue."""
from collections import Counter
from pathlib import Path
import sys
import unittest

BUILD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BUILD), str(BUILD / "tests")]

import fdb
import ladders
import phases
import raid_tier_quests
import test_addon


class RaidTierQuestsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fdb.load(BUILD / "cache/ForeverDB")

    def test_rewards_are_class_quests_for_the_six_slots_of_a_set(self):
        rows = raid_tier_quests.read()
        self.assertEqual(len(self.db.raid_tier_rewards), 108)
        self.assertTrue(self.db.raid_tier_rewards.isdisjoint(self.db.raid_launch_items))
        sets = Counter()
        for key, row in rows["rewards"].items():
            item_id, token = int(key), row["token"]
            item = self.db.items[item_id]
            quest = rows["quests"][str(token)]
            self.assertEqual(item["sources"], [["q", raid_tier_quests.reference(token, quest), quest["name"], "60", "",
                                                "f" if quest["id"] else "c"]])
            self.assertEqual((item["groups"], phases.item_phase(item), self.db.gear[item_id]["req"]),
                             ({"q"}, 1, 60))
            self.assertEqual(phases.source_phase(item["sources"][0]), 1)
            raid = {1: "onyxia", 7: "barrow", 10: "barrow"}.get(row["inv"], "hyjal")
            self.assertEqual((phases.source_raid(item["sources"][0]), quest["raid"]), (raid, raid))
            self.assertEqual(quest["id"] is None, raid == "barrow")
            self.assertEqual(self.db.class_only[item_id], {row["owner"]})
            self.assertNotIn("set", self.db.extra.get(item_id, ()))
            self.assertIn(token, self.db.raid_launch_items)
            slot = raid_tier_quests.SLOTS[row["inv"]]
            self.assertIn((item_id, 60), self.db.classes[row["owner"]]["pools"][slot])
            sets[row["set"], slot] += 1
        self.assertEqual((len(sets), len({s for s, _ in sets}), set(sets.values())), (108, 18, {1}))
        self.assertEqual(len(rows["quests"]), 18)

    def test_estimates_and_artisan_duplicates_stay_separate(self):
        db = self.db
        for cls, spec, slot, item_id in (("DRUID", 3, "shoulder", 280976), ("SHAMAN", 3, "feet", 280945),
                                        ("MAGE", 1, "head", 280455), ("WARRIOR", 3, "chest", 280908),
                                        ("PRIEST", 1, "legs", 280915), ("PRIEST", 2, "hands", 280913)):
            with self.subTest(cls=cls):
                whole = ladders.full_ladder(db, cls, spec, "pve", slot)
                for side in ("a", "h"):
                    get = lambda phase: {e.item_id: e for e in ladders.visible(whole, (side, False, False, phase, False))}
                    self.assertNotIn(item_id, get(0))
                    healer = db.classes[cls]["specs"][spec]["role"] == "Healer"
                    self.assertEqual(get(1)[item_id].raid_estimate, not healer)
        self.assertEqual(db.items[280976]["name"], db.items[273894]["name"])
        self.assertEqual(db.items[273894]["limit"], "ArtisansTier")
        self.assertIsNone(db.items[280976]["limit"])
        rogue = ladders.full_ladder(db, "ROGUE", 1, "pve", "head")
        self.assertNotIn(280455, {e.item_id for e in rogue})

    @unittest.skipIf(test_addon.lupa is None, "lupa is not installed")
    def test_generated_addon_names_the_token_and_quest_giver(self):
        for locale in ("enUS", "frFR"):
            game = test_addon.Game(locale=locale)
            for item_id, token, quest, boss in ((280455, 279031, 98970, "Onyxia"),
                                               (280902, 279026, 99019, None),
                                               (280915, 279038, "t279038", "Sonya Darkhallow"),
                                               (280913, 279035, "t279035", "Ravus")):
                source = game.ns.Sources.Describe(item_id)
                self.assertEqual(source.category, "quest")
                self.assertEqual(game.ns.data.raidTierQuestTokens[quest], token)
                self.assertIn("Loren Ravenlock", source.detail)
                self.assertIn(game.ns.Items.Name(token), source.detail)
                self.assertEqual(game.ns.Sources.Describe(token).category, "raid")
                if boss:
                    self.assertIn(boss, source.detail)
