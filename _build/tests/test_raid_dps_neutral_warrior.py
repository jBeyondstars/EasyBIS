import sys
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_dps_neutral_warrior as warrior


class NeutralWarriorTest(unittest.TestCase):
    def test_inactive_four_piece_never_removes_an_unknown_weapon_proc(self):
        issues = {"18202": ["Spirit of Eskhandar: four-piece summon is not implemented", "Unknown rate"]}
        native = {i: {"setId": 261} for i in (18202, 2, 3, 4)}
        self.assertEqual(warrior.limits([{"id": 18202}], issues, native), {"18202": ["Unknown rate"]})
        self.assertEqual(warrior.limits([{"id": i} for i in native], issues, native), issues)

    def test_shared_armor_requires_a_single_slot_control_and_beating_all_other_outfits_without_it(self):
        gear = [{"id": i + 1} for i in range(17)]
        trials = {}
        values = {}
        for changes, damage in (({}, 100), ({2: 91}, 93), ({9: 92}, 100), ({0: 93, 4: 94}, 95)):
            trial = deepcopy(gear)
            for pos, item in changes.items():
                trial[pos] = {"id": item}
            key = warrior.joint.signature(trial)
            trials[key] = trial
            values[key] = [damage, damage + 2, damage - 1]
        proof = {"requests": {k: {0: k} for k in trials}, "critical": 4}
        confirmed, controls = warrior.shared_armor(
            gear, [0, 2, 4, 9], trials, proof, SimpleNamespace(cache=values)
        )
        self.assertEqual(confirmed, [2])
        self.assertEqual(set(controls), {"2", "9"})

    def test_published_outfits_use_the_final_measured_dry_loadout_and_only_supported_positions(self):
        data = warrior.focus.batch.read(warrior.EXPORT)
        self.assertEqual(
            {row["profile"] for row in data["outfits"]},
            {f"WARRIOR-{spec}-{side}" for spec in (1, 2) for side in "ah"},
        )
        for outfit in data["outfits"]:
            profile = data["profiles"][outfit["profile"]]
            last = profile["passes"][-1]
            gear = last["gear"]
            key = warrior.joint.signature(gear)
            self.assertEqual(warrior.focus.ids(gear), outfit["winner"])
            self.assertEqual(profile["verification"]["winner"], key)
            self.assertIn(280903, outfit["winner"])
            self.assertIn(280900, outfit["winner"])
            for pos in outfit["positions"]:
                groups = [g for g in last["groups"].values() if pos in g["positions"]]
                self.assertEqual(len(groups), 1)
                g = groups[0]
                self.assertFalse(g["blocked"])
                self.assertEqual(g["comparison"]["scenario"], [0, 0, 0])
                self.assertTrue(
                    (g["comparison"]["resolved"] and g["comparison"]["winner"] == key)
                    or "individualRings" in g
                    or "individualArmor" in g
                    or g.get("confirmation", {}).get("resolved")
                )
                if pos == 16:
                    self.assertTrue(g["confirmation"]["resolved"])


if __name__ == "__main__":
    unittest.main()
