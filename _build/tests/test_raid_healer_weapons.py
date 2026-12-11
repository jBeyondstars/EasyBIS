import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BUILD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BUILD), str(BUILD / "tests")]

import fdb
import ladders
import specs
from test_addon import Game, lupa


HEALERS = (("DRUID", 3), ("PALADIN", 1), ("PRIEST", 1), ("PRIEST", 2), ("SHAMAN", 3))


class EnchantedWeaponScores(unittest.TestCase):
    def test_unquantified_shield_proc_keeps_the_available_crit_enchant_in_the_comparison(self):
        db = fdb.load(BUILD / "cache/ForeverDB")
        for cls, spec in (("PALADIN", 1), ("SHAMAN", 3)):
            enchants = db.enchants[cls][spec, "raid"]["shield"]
            self.assertEqual(enchants[0][0], "i273592")
            raw = ladders._ranked_ladder(db, cls, spec, "pve", "off", None, True, {})
            shield = next(e for e in raw if db.gear[e.item_id]["inv"] == ladders.INV_SHIELD)
            future = next(e for e in ladders.full_ladder(db, cls, spec, "pve", "off") if e.item_id == shield.item_id)
            crit = specs.enchant_stats(db.enchant_info["s1220623"][1])
            weights = db.classes[cls]["specs"][spec]["weights"]["raid"]
            self.assertAlmostEqual(future.score - shield.score, sum(weights.get(k, 0) * v for k, v in crit.items()))

    def test_staff_gets_the_enchant_only_if_it_is_available(self):
        db = fdb.load(BUILD / "cache/ForeverDB")
        key = ("PRIEST", 2)
        db_enchants = db.enchants[key[0]][key[1], "raid"]
        rows = ladders.full_ladder(db, *key, "pve", "main").raid
        before = next(e for e in rows if e.item_id == 278664)
        with patch.dict(db_enchants, {"w2h": []}):
            rows = ladders.full_ladder(db, *key, "pve", "main").raid
            after = next(e for e in rows if e.item_id == before.item_id)
        self.assertTrue(before.mighty_healing)
        self.assertFalse(after.mighty_healing)
        self.assertAlmostEqual(before.score - after.score, 100)

    def test_phase_one_scores_both_halves_of_the_set(self):
        db = fdb.load(BUILD / "cache/ForeverDB")
        for cls, spec in HEALERS:
            two = 18717 if cls == "PALADIN" else 278664
            for slot, item, enchant_slot in (("main", two, "w2h"), ("main", 2243, "w1h"), ("off", 22319, "held")):
                with self.subTest(cls=cls, spec=spec, slot=slot, item=item):
                    weights = db.classes[cls]["specs"][spec]["weights"]["raid"]
                    enchants = db.enchants[cls][spec, "raid"][enchant_slot]
                    # The +55 one-handed healing enchant is a later raid recipe.
                    spell = next(key for key, _ in enchants if key != "s22750")
                    bonus = sum(weights.get(stat, 0) * amount for stat, amount in specs.enchant_stats(db.enchant_info[spell][1]).items())
                    raw = ladders._ranked_ladder(db, cls, spec, "pve", slot, None, True, {})
                    original = next(row for row in raw if row.item_id == item)
                    rows = ladders.full_ladder(db, cls, spec, "pve", slot)
                    active = next(row for row in rows.raid if row.item_id == item)
                    self.assertAlmostEqual(active.score, original.score + bonus)
                    self.assertEqual(active.mighty_healing, enchant_slot == "w2h")

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_phase_one_weapons_and_enchant_note_in_both_languages(self):
        for locale in ("enUS", "frFR"):
            g = Game(locale=locale)
            ns = g.ns
            ns.SetPhase(ns, 1)
            for side in "ah":
                ns.SetSide(ns, side)
                for cls, spec in HEALERS:
                    with self.subTest(locale=locale, side=side, cls=cls, spec=spec):
                        state = g.lua.table_from({"class": cls, "spec": spec, "list": "pve", "slot": "main"})
                        picks = ns.Ladders.For(cls, spec, "pve")
                        self.assertTrue(picks.twoHand)
                        self.assertIsNone(picks.off.best[1])
                        self.assertEqual(picks.main.best[1].id, 18717 if cls == "PALADIN" else 278664)
                        rows, _ = ns.Rows.Items(state, True)
                        for row in rows.values():
                            if row.id:
                                if row.healingChoice == "regen":
                                    self.assertEqual(row.id, 278551 if cls == "PRIEST" else 22315)
                                    self.assertIn("Insight", row.enchantNote)
                                elif cls == "PRIEST" and row.id == 13360:
                                    self.assertIn("Insight", row.enchantNote)
                                elif not row.other:
                                    self.assertIn("+100", row.enchantNote)
                                else:
                                    self.assertIsNone(row.enchantNote)

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_staff_keeps_its_note_if_the_one_hand_pair_wins(self):
        def inject(ns):
            ns.data.lists.PRIEST = (
                "S\t2\tHoly\tHealer\tany\nL\t2\tpve\tmain\t2243:2200 812:2300:tH\n"
                "L\t2\tpve\toff\t22319:1000")
        g = Game(prepare=inject)
        state = g.lua.table_from({"class": "PRIEST", "spec": 2, "list": "pve", "slot": "main"})
        rows, _ = g.ns.Rows.Items(state, True)
        by_item = {r.id: r for r in rows.values() if r.id}
        self.assertTrue(by_item[2243].bis)
        self.assertIsNone(by_item[2243].enchantNote)
        self.assertTrue(by_item[812].other)
        self.assertIn("+100", by_item[812].enchantNote)
