import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_dps_equiv_warrior_destiny as destiny

eq = destiny.eq


class DestinyChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = eq.focus.batch.read(destiny.EXPORT)

    def test_exact_changed_outfits_and_all_inherited_ranks_accounted_for(self):
        for row in self.report["outfits"]:
            name = row["profile"]
            original = row["reference"]
            winner = row["winner"]
            self.assertEqual(
                [i for i in range(17) if original[i] != winner[i]], [14, 16]
            )
            self.assertEqual(winner[14:], [647, 0, 278666])
            self.assertEqual(row["referenceSuffixes"], row["winnerSuffixes"])
            inherited = eq.previous_confirmations(
                name, original, row["referenceSuffixes"]
            )
            self.assertEqual(
                set(row["positions"]) | set(row["provisional"]), inherited | {5, 14, 16}
            )
            self.assertFalse(set(row["positions"]) & set(row["provisional"]))
            self.assertEqual(
                set(self.report["profiles"][name]["armor"]["checked"]), inherited
            )

    def test_wrist_members_and_guards_apply_to_the_new_gear(self):
        routes = {r["profile"]: r["winner"] for r in self.report["outfits"]}
        self.assertEqual(set(routes), set(destiny.NAMES))
        for row in self.report["equivalences"]:
            name = row["profile"]
            self.assertEqual(row["reference"], routes[name])
            self.assertEqual(row["position"], 5)
            self.assertEqual(row["primary"], row["reference"][5])
            self.assertEqual([a["id"] for a in row["alternatives"]], [13400])
            self.assertTrue(all(eq.equivalence(a) for a in row["alternatives"]))
            evidence = self.report["profiles"][name]["wrist"]
            self.assertEqual(evidence["checked"], 13)
            self.assertTrue(
                all(eq.equivalence(a) for a in evidence["members"].values())
            )
            for guard in evidence["outside"].values():
                self.assertEqual(set(guard), {"278549", "13400"})
                self.assertTrue(all(v["upper"] < 0 for v in guard.values()))
            self.assertEqual(
                evidence["unresolvedMargin"], [278435] if name.endswith("-h") else []
            )

    def test_worst_observed_weapon_rates_on_the_exact_outfit(self):
        for row in self.report["outfits"]:
            data = self.report["profiles"][row["profile"]]["weapon"]
            self.assertTrue(data["certified"])
            self.assertLess(data["maxUnavailableBaseDps"], 32)
            guard = data["procGuards"]
            self.assertEqual(guard["ppm"], 0.96)
            self.assertEqual(eq.focus.ids(guard["reference"]), row["winner"])
            self.assertEqual(
                {k: v["ppm"] for k, v in guard["rows"].items()},
                {"278217": 2.367, "280206": 1.98},
            )
            self.assertTrue(all(v["lower"] > 0 for v in guard["rows"].values()))


if __name__ == "__main__":
    unittest.main()
