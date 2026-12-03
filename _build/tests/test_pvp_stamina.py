"""The PvP weight of Stamina after the hotfixes of 2026-12-01 (specs.pvp_stamina): 15 health a point, 10 before."""
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent))

import fdb
import specs


class PvpStaminaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fdb.load(TESTS.parent / "cache" / "ForeverDB")

    def test_the_factor_is_the_hotfixs_health_ratio(self):
        self.assertEqual(specs.HEALTH_PER_STAMINA, (10, 15))
        self.assertEqual(specs.stamina_factor("MAGE", "frost"), 1.5)

    def test_every_spec_is_raised_by_half(self):
        stamina = self.db.specs.stamina
        listed = {(cls, number) for cls, data in self.db.classes.items() for number in data["specs"]}
        self.assertEqual(set(stamina), listed)
        for (cls, number), (before, after) in stamina.items():
            spec = self.db.classes[cls]["specs"][number]
            with self.subTest(cls=cls, spec=spec["name"]):
                self.assertEqual(before, specs.PVP_STAMINA_BEFORE[cls, spec["slug"]])
                self.assertEqual(after, round(before * 1.5, 3))
                self.assertEqual(spec["weights"]["pvp"][specs.STAMINA], after)

    def test_a_few_weights(self):
        weights = {(cls, self.db.classes[cls]["specs"][n]["slug"]): pair
                   for (cls, n), pair in self.db.specs.stamina.items()}
        self.assertEqual(weights["HUNTER", "marksmanship"], (0.75, 1.125))
        self.assertEqual(weights["PRIEST", "holy"], (1.0, 1.5))
        self.assertEqual(weights["WARLOCK", "demonology"], (1.3, 1.95))
        self.assertEqual(weights["DRUID", "feral-cat"], weights["DRUID", "feral"])

    def test_pve_weights_are_untouched_but_the_tanks(self):
        """In PvE only the three tanks' Stamina follows the hotfixes, times 1.25 (specs.tank_stamina): the author's
        choice of 2026-12-02, the full 1.5 took Defense rings and dodge cloaks off their lists."""
        published = fdb.load(TESTS.parent / "cache" / "ForeverDB", corrected=False)
        tanks = set()
        for cls, data in published.classes.items():
            for number, spec in data["specs"].items():
                for profile in ("lvl", "raid"):
                    with self.subTest(cls=cls, spec=spec["name"], profile=profile):
                        before = spec["weights"][profile].get(specs.STAMINA)
                        after = self.db.classes[cls]["specs"][number]["weights"][profile].get(specs.STAMINA)
                        if (cls, spec["slug"]) in specs.TANK_STAMINA_BEFORE and spec["role"] == specs.TANK:
                            tanks.add((cls, number, profile))
                            self.assertEqual((before, after), (1.0, 1.25))
                            self.assertEqual(self.db.specs.tank_stamina[cls, number, profile], (1.0, 1.25))
                        else:
                            self.assertEqual(after, before)
        self.assertEqual(tanks, set(self.db.specs.tank_stamina))
        self.assertEqual(len(tanks), 6, "the bear, the Protection Paladin and the Protection Warrior, two profiles")

    def test_the_cat_keeps_its_pve_stamina(self):
        cat = next(spec for spec in self.db.classes["DRUID"]["specs"].values() if spec["slug"] == "feral-cat")
        self.assertEqual(cat["weights"]["raid"].get(specs.STAMINA), specs.CAT_PVE.get(specs.STAMINA))

    def test_a_tank_weight_the_data_revised_is_kept(self):
        class Db:
            classes = {"WARRIOR": {"specs": {
                3: {"slug": "protection", "role": specs.TANK, "weights": {"lvl": {specs.STAMINA: 1.0},
                                                                         "raid": {specs.STAMINA: 1.4}}},
                1: {"slug": "arms", "role": "Melee DPS", "weights": {"raid": {specs.STAMINA: 1.0}}}}}}
        report = specs.Report()
        specs.tank_stamina(Db, report)
        specs.tank_stamina(Db, report)   # applied twice, counted once
        self.assertEqual(Db.classes["WARRIOR"]["specs"][3]["weights"], {"lvl": {specs.STAMINA: 1.25},
                                                                       "raid": {specs.STAMINA: 1.4}})
        self.assertEqual(Db.classes["WARRIOR"]["specs"][1]["weights"]["raid"][specs.STAMINA], 1.0)
        self.assertEqual(report.tank_stamina, {("WARRIOR", 3, "lvl"): (1.0, 1.25)})

    def test_mark_of_tyranny_counts_its_health_at_fifteen_a_point(self):
        """620 health for 15 s every 5 min: 41.3 points of Stamina a twentieth of the time, at the tank's weight."""
        for cls, number in (("DRUID", 2), ("PALADIN", 2), ("WARRIOR", 3)):
            weights = self.db.classes[cls]["specs"][number]["weights"]["raid"]
            self.assertAlmostEqual(specs.tank_trinket_bonuses(cls, number, weights)[13966], 620 / 15 / 20 * 1.25)

    def test_a_weight_the_data_revised_is_kept(self):
        class Db:
            classes = {"MAGE": {"specs": {1: {"slug": "arcane", "weights": {"pvp": {specs.STAMINA: 1.2}}},
                                          2: {"slug": "fire", "weights": {"pvp": {specs.STAMINA: 1.0}}}}}}
        report = specs.Report()
        specs.pvp_stamina(Db, report)
        self.assertEqual(Db.classes["MAGE"]["specs"][1]["weights"]["pvp"][specs.STAMINA], 1.2)
        self.assertEqual(Db.classes["MAGE"]["specs"][2]["weights"]["pvp"][specs.STAMINA], 1.5)
        specs.pvp_stamina(Db, report)   # applied twice, counted once
        self.assertEqual(Db.classes["MAGE"]["specs"][2]["weights"]["pvp"][specs.STAMINA], 1.5)
        self.assertEqual(set(report.stamina), {("MAGE", 2)})


if __name__ == "__main__":
    unittest.main()
