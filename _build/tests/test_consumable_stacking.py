"""Compatibility rules used when combining sustained Forever consumables."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import consumable_stacking as stacking


class StackingTest(unittest.TestCase):
    def test_only_one_flask_even_when_petrification_is_situational(self):
        self.assertEqual(stacking.groups(13506, {"category": "situational"}),
                         stacking.groups(13511, {"category": "flask"}))
        self.assertNotEqual(stacking.groups(13511, {"category": "flask"}),
                            stacking.groups(250333, {"category": "elixir"}))

    def test_crit_elixirs_keep_each_others_distinct_stat(self):
        mongoose = {"stats": {"3": 25, "32": 28}}
        grizzly = {"stats": {"4": 25, "32": 28}}
        self.assertFalse(stacking.groups(13452, mongoose) & stacking.groups(250351, grizzly))
        self.assertEqual(stacking.shared_stats(13452, mongoose) & stacking.shared_stats(250351, grizzly), {"32"})

    def test_juju_and_scroll_but_not_food_compete_for_strength(self):
        strength = {"stats": {"4": 30}}
        self.assertTrue(stacking.groups(12451, strength) & stacking.groups(10310, strength))
        self.assertEqual(stacking.shared_stats(12451, strength), {"4"})
        self.assertEqual(stacking.shared_stats(10310, strength), {"4"})
        self.assertFalse(stacking.shared_stats(8410, strength))
        self.assertFalse(stacking.shared_stats(20452, strength))

    def test_health_armor_and_spell_schools_remain_distinct(self):
        self.assertEqual(stacking.shared_stats(250329, {"stats": {"armor": 500}, "extras": {"max_health": 400}}),
                         {"max_health", "armor"})
        self.assertFalse(stacking.shared_stats(13454, {"stats": {"42": 35}})
                         & stacking.shared_stats(6373, {"stats": {"85": 10}}))

    def test_elixirs_with_two_exclusions_and_strength_juju(self):
        for item, conflicts in ((250329, (250335, 13445)), (250336, (20004, 250341)),
                                (250350, (13453, 9206)), (250328, (9187,)), (12451, (9206, 250351))):
            for other in conflicts:
                with self.subTest(item=item, other=other):
                    self.assertTrue(stacking.groups(item, {}) & stacking.groups(other, {}))
        self.assertFalse(stacking.groups(13445, {}) & stacking.groups(250335, {}))
        self.assertFalse(stacking.groups(12451, {}) & stacking.groups(13452, {}))

    def test_one_meal_rum_and_quest_buff_can_coexist(self):
        meal = {"category": "food", "text": "You will become well fed"}
        self.assertEqual(stacking.groups(249870, meal), stacking.groups(250068, meal))
        buffs = [stacking.groups(item, meal) for item in (249870, 21151, 8412, 12217)]
        self.assertEqual(len(set().union(*buffs)), 4)
        self.assertEqual(stacking.groups(8412, {}), stacking.groups(8410, {}))
        self.assertEqual(stacking.groups(287972, meal), stacking.groups(21151, {}))

    def test_same_weapon_and_unknown_or_instant_consumables(self):
        self.assertEqual(stacking.groups(12404, {}), stacking.groups(20749, {}))
        self.assertEqual(stacking.groups(3824, {}), stacking.groups(3829, {}))
        for item, category in ((13446, "healing"), (9224, "elixir"), (7676, "food"),
                               (999999, "elixir")):
            with self.subTest(item=item):
                self.assertIsNone(stacking.groups(item, {"category": category}))

    def test_one_mage_familiar_independent_of_intellect_elixirs(self):
        record = {"category": "scroll", "stats": {"5": 12}}
        for item in (275069, 277483, 277493):
            self.assertEqual(stacking.groups(item, record), {"mage-familiar"})
            self.assertFalse(stacking.shared_stats(item, record))

    def test_staff_scrolls_share_an_imbue_beside_wizard_oil(self):
        for item in (277500, 277501, 277502):
            self.assertEqual(stacking.groups(item, {}), {"mage-staff-imbue"})
            self.assertFalse(stacking.groups(item, {}) & stacking.groups(20750, {}))


if __name__ == "__main__":
    unittest.main()
