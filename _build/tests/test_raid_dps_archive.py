import json
from pathlib import Path
import sys
import unittest

BUILD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BUILD))
import fdb  # noqa: E402
import ladders  # noqa: E402
import raid_dps_archive as archive  # noqa: E402
import raid_measured as measured  # noqa: E402
from raid_role_measured import Trial, paired_interval  # noqa: E402


class ArchivedDPSComparisons(unittest.TestCase):
    def test_combat_order_must_reproduce_the_original_paired_error(self):
        baseline = Trial(0, 100, "control", {"dps": [12, 9, 20, 7]}, (), 0, ())
        trial = Trial(1, 200, "launch", {"dps": [13, 9, 21, 8]}, (), 0, ())
        delta, error = paired_interval(trial.samples["dps"], baseline.samples["dps"], 1.)
        proof = {"delta": delta, "pairedSE": error}
        archive.check_pairing(trial, baseline, proof)
        trial.samples["dps"].reverse()
        with self.assertRaisesRegex(ValueError, "combat pairing"):
            archive.check_pairing(trial, baseline, proof)

    def test_fury_ranged_evidence_remains_scoped_to_its_target_and_hunter_keeps_an_unresolved_comparison(self):
        data = json.loads((measured.DIRECTORY / measured.ARCHIVE_FILENAME).read_bytes())
        self.assertEqual((data["plan"], data["revision"], data["iterations"], data["reviewedJobs"]),
                         (measured.PLAN, measured.VERIFIED_REVISION, 2000, 12195))
        self.assertEqual(data["unusableProfiles"], sorted(measured.INACTIVE_WARRIORS))
        self.assertEqual(data["conditionalFury"]["status"], "excluded")
        for side in "ah":
            profile = f"WARRIOR-2-{side}"
            neutral, undead = data["conditionalFury"]["profiles"][profile]
            self.assertEqual((neutral["mob"], undead["mob"]), (0, 8))
            difference, radius = neutral["bowMinusKnives"]
            self.assertGreater(difference, radius)
            if side == "a":
                self.assertEqual({t["item"]: t["job"] for t in neutral["trials"]}, {278666: 7424, 278260: 7360})
                self.assertAlmostEqual(difference, .773057, places=5)
            self.assertNotIn("bowMinusKnives", undead)
            self.assertEqual(undead["unmeasuredItems"], [278666])
            self.assertTrue(all(278260 not in group["items"] for group in data["profiles"][profile].get("ranged", [])))
        for group in data["profiles"]["HUNTER-1-h"].get("ranged", []):
            self.assertFalse(any({edge["winner"], edge["loser"]} == {278666, 13023} for edge in group["edges"]))

    def test_generic_survival_bow_is_measured_for_both_sides_in_phase_one(self):
        db = fdb.load(BUILD / "cache/ForeverDB")
        rows = ladders.full_ladder(db, "HUNTER", 4, "pve", "ranged")
        for side in "ah":
            phase_one = ladders.visible(rows, (side, False, False, 1, False))
            winner = ladders.lead(phase_one)
            self.assertEqual((winner.shown(side), winner.raid_measured, winner.unscored), (278666, True, True))
            self.assertNotIn(278666, {r.shown(side) for r in ladders.visible(rows, (side, False, False, 0, False))})

    def test_newer_results_can_supersede_the_paired_archive_in_the_same_outfit_only(self):
        from collections import defaultdict
        result = defaultdict(lambda: defaultdict(set))
        profile = "WARRIOR-2-a"
        def proof(winner, loser):
            return {"profiles": {profile: {"off": [{"companion": 7, "items": [8, 9],
                                                    "edges": [{"winner": winner, "loser": loser}]}]}}}
        result[profile, "off"][6] = {(8, 9)}
        measured.add_update(result, proof(8, 9))
        measured.add_update(result, proof(9, 8))
        self.assertEqual(result[profile, "off"], {6: {(8, 9)}, 7: {(9, 8)}})

    def test_only_the_two_inactive_warrior_raid_protocols_are_quarantined(self):
        trial = {"off": [{"companion": 7, "items": [8, 9], "edges": [{"winner": 8, "loser": 9}]}]}
        profiles = {p: trial for p in (*measured.INACTIVE_WARRIORS, "WARRIOR-3-a", "ROGUE-2-h")}
        for signature in (measured.PLAN, measured.UPDATE_PLAN):
            valid = dict(measured.verified_profiles({"plan": signature, "profiles": profiles}))
            self.assertEqual(set(valid), {"WARRIOR-3-a", "ROGUE-2-h"})
        self.assertEqual(dict(measured.verified_profiles({"plan": "different", "profiles": profiles})), profiles)


if __name__ == "__main__":
    unittest.main()
