"""Portable checks of the held-out Tier 1 conclusions without the simulator cache."""

import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_dps_tier_finalists as finalists  # noqa: E402


class FinalistEvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proof = json.loads(finalists.EXPORT.read_bytes())

    def test_simultaneous_intervals_keep_overlaps_and_handle_either_direction(self):
        pairs = {
            ("a", "b"): {"delta": -1, "halfWidth": 1},
            ("a", "c"): {"delta": 3, "halfWidth": 1},
            ("b", "c"): {"delta": 2, "halfWidth": 1},
        }
        self.assertEqual(finalists.winner_set("abc", pairs), ["a", "b"])
        pairs["a", "b"] = {"delta": -2, "halfWidth": 1}
        self.assertEqual(finalists.winner_set("abc", pairs), ["b"])

    def test_direct_item_is_individually_supported_when_the_whole_outfit_is_uncertain(self):
        data = self.proof
        self.assertEqual(
            data["signature"], finalists.tier.digest({k: v for k, v in data.items() if k != "signature"})
        )
        self.assertAlmostEqual(
            data["screenAlpha"] + data["holdoutAlpha"] + data["directAlpha"], data["alphaPerProfile"]
        )
        for source in data["sources"].values():
            for profile, row in source["profiles"].items():
                route = row.get("projected")
                outcomes = set()
                for mob, group in row.get("groups", {}).items():
                    pairs = {(edge["a"], edge["b"]): edge for edge in group["edges"]}
                    self.assertEqual(finalists.winner_set(group["requests"], pairs), group["survivors"])
                    outcomes.update(group["survivors"])
                if len(outcomes) <= 1 or not route:
                    continue
                with self.subTest(profile=profile):
                    changed = [i for i in range(17) if route["winner"][i] != route["reference"][i]]
                    self.assertLessEqual(len(changed), 1)
                    for i in route["positions"]:
                        self.assertTrue(all(row["gear"][key][i]["id"] == route["winner"][i] for key in outcomes))
                        direct = row["singleSwapChecks"][str(i)]
                        self.assertTrue(direct["win"])
                        self.assertEqual(direct["item"], route["winner"][i])
                        winners = {k: v["delta"] > v["halfWidth"] for k, v in direct["comparisons"].items()}
                        for mob, check in direct["independent"].items():
                            self.assertNotEqual(data["seed"], check["seed"])
                            for k, v in check["comparisons"].items():
                                self.assertGreater(v["delta"], v["halfWidth"])
                                if mob == "0":
                                    winners[k] = True
                        self.assertTrue(all(winners.values()))

    def test_humanoid_four_piece_is_confined_to_its_target(self):
        row = self.proof["sources"]["warrior"]["profiles"]["WARRIOR-1-a"]
        generic, humanoid = (row["groups"][key]["survivors"][0] for key in ("0", "6"))
        self.assertNotEqual(generic, humanoid)
        self.assertEqual(row["projected"]["positions"], [2])
        self.assertEqual(row["projected"]["winner"][2], 280903)
        for group in row["groups"].values():
            self.assertEqual(group["activation"]["spell"], 21553)
            self.assertTrue(all(value > 0 for value in group["activation"]["damage"].values()))
