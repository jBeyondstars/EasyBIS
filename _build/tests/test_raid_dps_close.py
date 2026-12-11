import sys
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_dps_close as close


class FinalDpsControlsTest(unittest.TestCase):
    def test_only_the_shared_ring_is_certified_when_two_pairs_tie(self):
        base = [{"id": i + 1} for i in range(17)]
        trials = {}
        values = {}
        for pair, mean in (((11, 12), 100), ((11, 50), 100), ((12, 50), 80), ((50, 60), 85)):
            pieces = deepcopy(base)
            pieces[10:12] = [{"id": i} for i in pair]
            key = close.joint.signature(pieces)
            trials[key] = pieces
            values[key] = [mean - 1, mean + 1, mean]
        scene = (0, 7, 0)
        config = dict(reference=base, positions=[10, 11], trials=trials, scenarios=[scene])
        context = dict(requests={k: {0: k} for k in trials}, critical=3, scenario=scene)
        marks, proof = close.incumbent_rings(config, [context], SimpleNamespace(cache=values))
        self.assertEqual(marks, [10])
        self.assertEqual(proof["status"], "checked")
        for key, pieces in trials.items():
            if pieces[10]["id"] == 12:
                values[key] = [103, 105, 104]
        marks, proof = close.incumbent_rings(config, [context], SimpleNamespace(cache=values))
        self.assertEqual(marks, [])
        self.assertEqual(proof["status"], "incumbentPairLost")
        with self.assertRaisesRegex(ValueError, "coverage"):
            close.incumbent_rings(config, [], SimpleNamespace(cache=values))

    def test_target_or_zone_crossing_and_intervals_that_include_zero_stay_conditional(self):
        lead = {"winner": "a", "resolved": True}
        self.assertEqual(close.agreed([lead, dict(lead)]), "a")
        self.assertIsNone(close.agreed([lead, {**lead, "winner": "b"}]))
        self.assertIsNone(close.agreed([lead, {**lead, "resolved": False}]))

    def test_single_ring_swap_can_retain_the_partner_in_the_other_measured_position(self):
        base = [{"id": i + 1} for i in range(17)]
        trials, samples = {}, {}
        for pair, value in (((11, 12), 80), ((12, 31), 100), ((32, 31), 100), ((11, 32), 80)):
            trial = deepcopy(base)
            trial[10:12] = [{"id": i} for i in pair]
            key = close.joint.signature(trial)
            trials[key] = trial
            samples[key] = [value, value + 1, value + 2]
        scene = (0, 7, 0)
        config = dict(reference=base, positions=[10, 11], trials=trials, scenarios=[scene])
        rows = [dict(requests={k: {0: k} for k in trials}, critical=3, scenario=scene)]
        observed, proven, _ = close.single_ring_swap(config, rows, SimpleNamespace(cache=samples))
        self.assertIn(close.joint.signature(observed), trials)
        self.assertEqual([p["id"] for p in observed[10:12]], [12, 31])
        self.assertEqual(proven, 11)

    def test_unchanged_hunter_cloak_and_ring_results_merge_and_retain_certified_legs(self):
        ref = [{"id": i + 1} for i in range(17)]
        name = "HUNTER-1-h"
        plan = {
            "groups": [
                dict(profile=name, slot="finger", positions=[10, 11]),
                dict(profile=name, slot="back", positions=[3]),
            ]
        }
        row = dict(reference=ref, winner=ref, priorMarks=[8])
        proof = close.release({name: {"finger": deepcopy(row), "back": deepcopy(row)}}, plan, None)
        self.assertEqual(len(proof), 1)
        self.assertEqual(proof[0]["positions"], [3, 8, 10, 11])
        self.assertEqual(proof[0]["reference"], proof[0]["winner"])

    def test_a_ring_swap_cannot_displace_unverified_tier_certifications(self):
        old = [{"id": i + 1} for i in range(17)]
        winner = deepcopy(old)
        winner[10] = {"id": 10001}
        name = "ROGUE-2-a"
        plan = {
            "groups": [dict(profile=name, slot="finger", positions=[10, 11], scenarios=[(0, 0, 0), (6, 7, 0)])]
        }

        def result(status):
            part = dict(reference=old, winner=winner, priorMarks=[0, 2, 4, 9], portable=False)
            with patch.object(close, "recheck_tier", return_value={"status": status}) as guard:
                proof = close.release({name: {"finger": part}}, plan, None)
            guard.assert_called_once_with(name, winner, [0, 2, 4, 9], plan["groups"][0]["scenarios"], None)
            return proof

        self.assertEqual(result("lostOrUnresolvedArmorControl"), [])
        checked = result("confirmed")[0]
        self.assertEqual(checked["positions"], [0, 2, 4, 9, 10, 11])
        self.assertEqual(checked["winner"][10], 10001)

    def test_live_snapshot_includes_the_final_combat_four_piece_and_haunted_humanoids(self):
        path = close.WORK / "plan.json.gz"
        if not path.is_file():
            self.skipTest("local signed close decisions unavailable")
        groups = close.source_plan(close.WORK)["groups"]
        self.assertEqual(len(groups), 9)
        for g in groups:
            if g["profile"].startswith("ROGUE-2"):
                self.assertEqual([g["reference"][i]["id"] for i in (0, 2, 4, 9)], [280877, 280876, 280879, 280878])
                self.assertEqual(set(map(tuple, g["scenarios"])), {(0, 0, 0), (0, 7, 0), (6, 0, 0), (6, 7, 0)})
                self.assertEqual(g["priorMarks"], [0, 2, 4, 9])
            if g["profile"].startswith("SHAMAN"):
                self.assertEqual(g["reference"][0]["id"], 280963)
            self.assertIn(close.joint.signature(g["reference"]), g["trials"])

    def test_portable_evidence_covers_every_outfit_stamp_and_freezes_the_input_routes(self):
        report = close.focus.batch.read(close.EXPORT)
        self.assertEqual(close.tier.digest(report["inputRoutes"]), report["aggregateRoutes"])
        self.assertEqual(len(report["inputRoutes"]), 14)
        self.assertEqual(sum(len(slots) for slots in report["groups"].values()), 9)
        for route in report["outfits"]:
            profile = route["profile"]
            proven = set()
            for slot, checks in report["groups"][profile].items():
                self.assertEqual(route["reference"], close.focus.ids(checks["reference"]))
                proven.update(checks["priorMarks"])
                if checks["portable"] and checks["winner"]:
                    self.assertEqual(route["winner"], close.focus.ids(checks["winner"]))
                    proven.update((10, 11) if slot == "finger" else (3,))
                else:
                    proven.update(checks.get("individualPositions", []))
            self.assertEqual(set(route["positions"]), proven)
        for profile in ("ROGUE-2-a", "ROGUE-2-h", "ROGUE-3-a", "ROGUE-3-h"):
            proof = report["groups"][profile]["finger"]["priorVerification"]
            self.assertEqual(proof["status"], "lostOrUnresolvedArmorControl")
            self.assertEqual({row["scenario"][2] for row in proof["closest"]}, {0, 14, 15})


if __name__ == "__main__":
    unittest.main()
