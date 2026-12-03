"""What needs a raid is not listed as available before the raids: crafts by their materials, the Zul'Gurub
necklaces by their quests, and the pieces the AoE campaign measured before their raid was named."""
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent))

import aoe_combined
import fdb
import luaout
import phases


class RaidCraftsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = TESTS.parent / "cache" / "ForeverDB"
        cls.db = fdb.load(cls.data)
        cls.recipes = fdb._recipes(cls.data)

    def phase(self, item_id):
        return phases.item_phase(self.db.items[item_id])

    def test_a_piece_made_of_a_raid_material_waits_for_that_raid(self):
        """ForeverDB's own recipes say what a piece is made of: Bloodvine, a Fiery Core, an Obsidian Shard. A piece
        the game added and a recipe settles (corrections.craft) has no other source, so the craft decides."""
        checked = 0
        for item_id, made in self.recipes.items():
            item = self.db.items.get(item_id)
            if item is None or self.db.gear.get(item_id) is None:
                continue
            raids = {phases.RAID_REAGENTS[reagent] for reagent in made[0]["reagents"] if reagent in phases.RAID_REAGENTS}
            for raid in raids:
                checked += 1
                with self.subTest(item=item["name"], raid=raid):
                    if phases.RAID_LIMITS.get(item.get("limit") or "") != raid:   # Artisan's Tier: by its limit
                        self.assertEqual(phases.RAID_CRAFTS.get(item["name"]), raid)
                    self.assertGreaterEqual(self.phase(item_id), min(phases.raid_phase(raid), phases.LATER))
                    if item["groups"] == frozenset("c"):   # no other way to get it
                        self.assertEqual(self.phase(item_id), phases.raid_phase(raid))
        self.assertGreater(checked, 60)

    def test_what_malleable_essence_of_nature_makes_waits_for_the_first_raids(self):
        for item_id, name in ((279269, "Fel Cape"), (279246, "Torch of Light"), (279262, "Evergreen Shield"),
                              (279253, "Outlaw's Collar"), (279261, "Greenhammer")):
            with self.subTest(item=name):
                self.assertEqual(self.db.items[item_id]["name"], name)
                self.assertEqual(self.phase(item_id), phases.raid_phase(phases.NEW_RAID))

    def test_the_pieces_the_review_found_available_too_early(self):
        later = phases.LATER
        for item_id, name in ((19998, "Bloodvine Lens"), (19999, "Bloodvine Goggles"), (22660, "Gaea's Embrace"),
                              (22756, "Sylvan Vest"), (22759, "Bramblewood Helm"),
                              (22194, "Black Grasp of the Destroyer"), (16984, "Black Dragonscale Boots"),
                              (18168, "Force Reactive Disk")):
            with self.subTest(item=name):
                self.assertEqual(self.db.items[item_id]["name"], name)
                self.assertEqual(self.phase(item_id), later)

    def test_every_step_of_a_zul_gurub_necklace_waits_for_the_raid(self):
        for item_id, name in ((19575, "Strength of Mugamba"), (19576, "Strength of Mugamba"),
                              (19594, "The All-Seeing Eye of Zuldazar"), (19601, "Jewel of Kajaro"),
                              (19617, "Zandalarian Shadow Mastery Talisman"), (19586, "Heathen's Brand"),
                              (19588, "Hero's Brand"), (19592, "The Eye of Zuldazar"),
                              (19612, "Enchanted South Seas Kelp"), (19608, "Vision of Voodress")):
            with self.subTest(item=name):
                self.assertEqual(self.db.items[item_id]["name"], name)
                self.assertEqual(self.phase(item_id), phases.raid_phase("zg"))

    def test_the_three_brood_rings_of_two_quests_are_sourced_like_the_others(self):
        for item_id in (21200, 21205, 21210):
            with self.subTest(item=item_id):
                self.assertNotIn("u", self.db.items[item_id]["groups"])
                self.assertEqual(self.phase(item_id), phases.raid_phase("aq"))

    def test_measured_pieces_that_need_a_raid_are_not_shown_in_the_aoe_lists(self):
        for item_id in (19575, 19601, 19617, 19998, 19999, 22194):
            with self.subTest(item=item_id):
                self.assertIn(item_id, aoe_combined.ARCHIVED_ONLY_ITEMS)
                self.assertGreater(self.phase(item_id), phases.PRE_RAID)

    def test_a_piece_the_game_added_is_searched_by_name_once_it_has_a_source(self):
        names = luaout.names_file(self.db)
        for item_id, name in ((12640, "Lionheart Helm"), (22383, "Sageblade"), (22384, "Persuader"),
                              (14138, "Mooncloth Vest")):
            with self.subTest(item=name):
                self.assertTrue(self.db.items[item_id].get("added"))
                self.assertIn(f"\n{item_id}|", names)
        unsourced = [item_id for item_id, item in self.db.items.items()
                     if item.get("added") and "u" in item["groups"] and self.db.gear.get(item_id)]
        self.assertGreater(len(unsourced), 100)
        for item_id in unsourced[:50]:
            self.assertNotIn(f"\n{item_id}|", names)


if __name__ == "__main__":
    unittest.main()
