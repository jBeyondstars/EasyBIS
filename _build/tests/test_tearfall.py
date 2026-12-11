"""Verify that the raid lists use the measured Shadow Wrath roll for the player's faction."""
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

BUILD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BUILD))

import fdb
import ladders
import luaout
import phases
import simulated


class TearfallTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fdb.load(BUILD / "cache/ForeverDB")
        cls.trial = json.loads((BUILD / "corrections/tearfall_raid.json").read_text(encoding="utf-8"))

    def test_trial_and_client_tooltip_describe_the_same_roll(self):
        item, bonus = self.trial["item"], self.trial["suffix"]
        self.assertEqual((item, bonus, self.trial["shadowDamage"]), (13409, 13062, 22))
        self.assertEqual(self.db.suffixes.adds[item][bonus], {88: 22})
        self.assertEqual(self.db.gear[item]["stats"], {54: 11})
        self.assertEqual(self.db.suffixes.names[bonus], "of Shadow Wrath")
        evidence = BUILD / "corrections" / self.trial["evidence"]
        self.assertEqual(hashlib.sha256(evidence.read_bytes()).hexdigest(), self.trial["evidenceSha256"])
        for sides in self.trial["controls"].values():
            for record in sides.values():
                self.assertEqual(record["againstTearfall"]["explicit22"], [0, 0])

    def test_each_faction_ranks_the_exact_roll_on_its_own_dps(self):
        item, bonus = self.trial["item"], self.trial["suffix"]
        self.assertEqual(set(self.trial["profiles"]), {"WARLOCK 1", "WARLOCK 2", "WARLOCK 3", "PRIEST 3"})
        for key, sides in self.trial["profiles"].items():
            token, number = key.split()
            ladder = ladders.full_ladder(self.db, token, int(number), "pve", "wrist")
            for side in ("a", "h"):
                with self.subTest(key=key, side=side):
                    gain, error, count, model = sides[side][str(item)]
                    self.assertEqual(model, "measured")
                    self.assertGreater(count, 0)
                    self.assertGreaterEqual(error, 0)
                    rows = ladders.visible(ladder, (side, False, False, phases.PRE_RAID, False))
                    entry, = [e for e in rows if e.shown(side) == item]
                    self.assertEqual(entry.score, simulated.rounded(gain))
                    self.assertEqual(entry.suffix, bonus)
                    self.assertEqual(luaout.encode_entry(entry).split(":")[6], str(bonus))
                    self.assertTrue(entry.seen and entry.random and entry.can_be_best)
                    self.assertFalse(entry.unscored)
                    self.assertEqual([e.score for e in rows], sorted((e.score for e in rows), reverse=True))
                    leader = rows[0]
                    self.assertEqual(leader.score, simulated.rounded(sides[side][str(leader.shown(side))][0]))
                    if key in ("WARLOCK 1", "PRIEST 3"):
                        self.assertEqual(leader.item_id, item)
                    else:
                        self.assertNotIn(entry, rows[:1 + ladders.MAX_ALTERNATIVES])

    def test_a_different_captured_roll_cannot_inherit_the_measurement(self):
        item = self.trial["item"]
        with patch.dict(self.db.suffixes.adds, {item: {13055: {45: 18}}}):
            ladder = ladders.full_ladder(self.db, "WARLOCK", 1, "pve", "wrist")
            for side in ("a", "h"):
                self.assertNotIn(item, [entry.shown(side) for entry in ladder.contexts[side, None]])


if __name__ == "__main__":
    unittest.main()
