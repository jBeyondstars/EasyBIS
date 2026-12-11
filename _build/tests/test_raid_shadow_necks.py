from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_shadow_necks as study


class ShadowNeckTest(unittest.TestCase):
    def test_only_one_head_of_onyxia_reward_can_be_worn(self):
        ref = [{} for _ in range(17)]
        for i, k in ((1, 18404), (11, 18403), (12, 18406)):
            solo = deepcopy(ref)
            solo[i] = {"id": k}
            self.assertTrue(study.legal(solo))
        ref[1] = {"id": 18404}
        ref[11] = {"id": 18403}
        self.assertFalse(study.legal(ref))
        ref[1] = {"id": 22403}
        self.assertTrue(study.legal(ref))

    def test_the_shadow_reference_preserves_permanent_enchants_and_suffixes(self):
        ref = [{"id": i + 1, "enchant": i + 80} for i in range(17)]
        ref[5]["randomSuffix"] = 13062
        win = [p["id"] for p in ref]
        win[0] = 280924
        records = {
            "outfits": [
                dict(
                    profile="PRIEST-3-a",
                    reference=[p["id"] for p in ref],
                    winner=win,
                    winnerSuffixes=[13062 if i == 5 else 0 for i in range(17)],
                )
            ]
        }
        got = study.gear_for(
            {"profiles": {"PRIEST-3-a": {"reference": ref}}}, records, "PRIEST-3-a"
        )
        self.assertEqual(got[0], {"id": 280924, "enchant": 80})
        self.assertEqual(got[5], ref[5])
        self.assertEqual(ref[0]["id"], 1)
        self.assertEqual(got[16], ref[16])


if __name__ == "__main__":
    unittest.main()
