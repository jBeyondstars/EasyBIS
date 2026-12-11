import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_dps_equiv_warrior as eq


class PracticalEquivalenceTest(unittest.TestCase):
    def check(self, shifts):
        requests = {k: {101: k} for k in shifts}
        bench = SimpleNamespace(
            cache={k: [100 + x, 101 + x, 99 + x] for k, x in shifts.items()}
        )
        return eq.assess("ref", shifts, requests, bench, 4)

    def test_strict_margin_and_pairwise_membership(self):
        self.assertFalse(eq.equivalence({"lower": -1.0, "upper": 0.4}))
        self.assertFalse(eq.equivalence({"lower": 0.15, "upper": 1.0}))
        result, pending = self.check({"ref": 0, "higher": 0.7, "lower": -0.8})
        self.assertEqual(result["state"], "unresolved")
        self.assertEqual(pending, {"ref", "higher", "lower"})

    def test_every_contender_is_either_equivalent_or_outside_the_band(self):
        result, pending = self.check({"ref": 0, "near": -0.4, "also": 0.2, "far": -1.2})
        self.assertEqual(pending, set())
        self.assertEqual(result["members"], ["also", "near"])
        self.assertEqual(result["state"], "equivalent")
        self.assertTrue(eq.equivalence(result["pairwise"][0]))

    def test_no_equivalence_label_when_the_incumbent_is_beaten(self):
        result, _ = self.check({"ref": 0, "near": -0.4, "stronger": 1.2})
        self.assertEqual(result["state"], "incumbentOutperformed")
        self.assertEqual(result["superior"], ["stronger"])

    def test_overlapping_wowsims_random_seeds_count_only_once(self):
        bench = SimpleNamespace(
            cache={
                "a": [10, 20, 30, 40],
                "b": [30, 40, 50],
                "c": [9, 19, 29, 39],
                "d": [29, 39, 49],
            }
        )
        requests = {"ref": {100: "a", 102: "b"}, "rival": {100: "c", 102: "d"}}
        result = eq.comparison("ref", "rival", requests, bench, 4)
        self.assertEqual((result["n"], result["delta"]), (5, -1))
        self.assertEqual(result["seedRanges"], [[100, 104], [104, 105]])

    def test_weaker_rival_with_uncertain_margin_does_not_veto_established_pair(self):
        requests = {k: {100: k} for k in ("ref", "near", "outside")}
        bench = SimpleNamespace(
            cache={"ref": [100] * 10, "near": [100.1] * 10, "outside": [98.9, 99.1] * 5}
        )
        row, missing = eq.guarded("ref", requests, requests, bench, 4)
        self.assertEqual(
            (row["members"], row["state"], missing), (["near"], "equivalent", set())
        )
        self.assertTrue(
            all(v["upper"] < 0 for v in row["provisional"]["outside"].values())
        )

    def test_independent_extension_uses_fixed_standardized_weights(self):
        first = dict(delta=2.0, upper=4.0, n=20, seedRanges=[[100, 120]])
        fresh = dict(delta=5.0, upper=6.0, n=80, seedRanges=[[200, 280]])
        result = eq.confirm_interval(first, fresh, 2)
        self.assertAlmostEqual(result["delta"], 4)
        self.assertAlmostEqual(result["pooledDelta"], 4.4)
        self.assertEqual(result["n"], 100)
        self.assertAlmostEqual(result["upper"] - 4, 2 * 2**0.5 / 3)
        with self.assertRaises(ValueError):
            eq.confirm_interval(first, dict(fresh, seedRanges=[[110, 190]]), 2)

    def test_published_equivalences_are_for_live_estimates_and_every_pair_is_inside_the_band(
        self,
    ):
        report = eq.focus.batch.read(eq.EXPORT)
        for row in report["equivalences"]:
            pos, name = row["position"], row["profile"]
            self.assertIn(pos, report["remainingEstimates"][name])
            self.assertEqual(len(row["reference"]), 17)
            self.assertEqual(
                (row["primary"], row["primarySuffix"]),
                (row["reference"][pos], row["referenceSuffixes"][pos]),
            )
            data = report["profiles"][name][str(pos)]
            if "winnerVerification" in data:
                proof = data["winnerVerification"]
                self.assertEqual(
                    (row["primary"], proof["state"]), (proof["primary"], "winner")
                )
                self.assertEqual(
                    {a["id"] for a in row["alternatives"]},
                    set(proof["equivalentMembers"]),
                )
                members = {row["primary"], *proof["equivalentMembers"]}
                for pair in proof["finalistPairs"]:
                    if {
                        data["pieces"][pair["a"]]["id"],
                        data["pieces"][pair["b"]]["id"],
                    } <= members:
                        self.assertTrue(eq.equivalence(pair))
                continue
            self.assertEqual(data["state"], "equivalent")
            self.assertFalse(data["limits"])
            self.assertTrue(data["outsideMenu"])
            for rival in data["outsideMenu"].values():
                self.assertFalse(rival["limits"])
                self.assertTrue(
                    all(
                        v["upper"] < 0
                        for k, v in rival["against"].items()
                        if k in data["members"]
                    )
                )
            self.assertTrue(
                all(
                    eq.equivalence(interval)
                    for interval in row["alternatives"] + data["pairwise"]
                )
            )
            for k, v in data["comparisons"].items():
                if k in data["members"]:
                    self.assertTrue(eq.equivalence(v))
                elif k in data["provisional"]:
                    self.assertTrue(
                        all(p["upper"] < 0 for p in data["provisional"][k].values())
                    )
                else:
                    self.assertLess(v["upper"], -eq.MARGIN)
        self.assertTrue(
            all(not r["apply"] for r in report["supplementaryRanged"].values())
        )

    def test_winner_isolated_to_the_observed_alliance_fury_belt(self):
        report = eq.focus.batch.read(eq.EXPORT)
        (change,) = report["outfits"]
        self.assertEqual(change["profile"], "WARRIOR-2-a")
        proof = report["winterhideRecheck"]
        self.assertEqual(set(change["positions"]), {7, *proof["checked"]})
        self.assertEqual(change["reference"][7], 278303)
        self.assertEqual(change["winner"][7], 278616)
        self.assertEqual(
            set(proof["checked"]) | set(change["provisional"]),
            {2, 3, 4, 6, 9, 10, 11, 16},
        )
        self.assertFalse(set(change["positions"]) & set(change["provisional"]))
        self.assertEqual(
            [i for i in range(17) if change["reference"][i] != change["winner"][i]], [7]
        )
        self.assertEqual(change["referenceSuffixes"], change["winnerSuffixes"])
        result = report["profiles"]["WARRIOR-2-a"]["7"]
        proof = result["winnerVerification"]
        self.assertEqual((proof["state"], proof["outsideThreats"]), ("winner", []))
        self.assertEqual(set(proof["coreExclusions"].values()), {"direct"})
        self.assertTrue(all(v["upper"] < 0 for v in proof["comparisons"].values()))
        self.assertEqual(len(result["outsideMenu"]), 8)
        for pair in proof["finalistPairs"]:
            self.assertEqual(pair["n"], 1538021)


if __name__ == "__main__":
    unittest.main()
