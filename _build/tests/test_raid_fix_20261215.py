"""Portable checks on the staged 14 December 2026 raid item update."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_fix_stats as fix  # noqa: E402


class RaidFix(unittest.TestCase):
    def setUp(self):
        self.rows = fix.saved()
        self.db = SimpleNamespace(
            gear={i: deepcopy(v["before"]) for i, v in self.rows.items()}
        )

    def test_hotfix_is_absolute_and_idempotent(self):
        self.assertEqual(len(self.rows), 330)
        fix.apply(self.db, self.rows)
        original = deepcopy(self.db.gear)
        fix.apply(self.db, self.rows)
        self.assertEqual(self.db.gear, original)
        self.assertEqual(self.db.gear[278217]["weapon_hit"], [198, 298, 3.7])
        self.assertEqual(self.db.gear[278217]["dps"], 67.03)
        self.assertEqual(self.db.gear[278551]["stats"][41], 184)
        self.assertEqual(self.db.gear[278551]["stats"][42], 61)
        self.assertEqual(self.db.gear[279497]["stats"][31], 8)
        self.assertNotIn(3, self.db.gear[279497]["stats"])
        self.assertNotIn(13, self.db.gear[18205]["stats"])
        self.assertEqual(self.db.gear[18205]["stats"][38], 22)
        self.assertEqual(self.db.gear[18205]["stats"][125], 27)
        self.assertEqual(self.db.gear[278504]["stats"], {128: 51, 136: 30})
        self.assertNotIn(50, self.db.gear[278258]["stats"])

    def test_healing_and_damage_are_distinct(self):
        fix.apply(self.db, self.rows)
        for i, heal, damage in [(278263, 31, 10), (280951, 33, 11), (278270, 16, 16)]:
            v = fix.plain(self.db.gear[i])
            self.assertEqual((v["4"], v["5"]), (heal, damage))
        self.assertEqual(self.db.gear[278270]["stats"][47], 5)

    def test_conflict_prevents_partial_application(self):
        self.db.gear[291869]["stats"][139] = 55
        state = deepcopy(self.db.gear)
        with self.assertRaises(ValueError):
            fix.apply(self.db, self.rows)
        self.assertEqual(state, self.db.gear)

    def test_unavailable_items_not_added(self):
        self.assertTrue(set(range(279034, 279040)).isdisjoint(self.rows))
        self.assertTrue({278408, 278487, 280208, 266151}.isdisjoint(self.rows))
        self.assertEqual(
            {i for i, v in self.rows.items() if v["before"] == v["after"]},
            {278278, 278440},
        )


if __name__ == "__main__":
    unittest.main()
