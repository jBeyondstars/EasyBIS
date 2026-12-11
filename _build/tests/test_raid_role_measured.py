import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_role_measured as roles


class RaidRoleMeasurements(unittest.TestCase):
    def tank(self, item, dtps, tps, tmi, stamina=20, deaths=0):
        samples = {"dtps": [dtps] * 8, "threat": [tps] * 8, "tmi": [tmi] * 8}
        return roles.Trial(item + 10, item, "launch", samples, (stamina, 0), deaths, ())

    def test_tank_requires_dominance_with_burst_stamina_and_death_guards(self):
        ref = self.tank(1, 200, 400, 2)
        preferable = self.tank(2, 199, 404, 2)
        self.assertEqual(roles.superior(preferable, ref, 3)["difference"]["threat"], [4, 0])
        for worse in [self.tank(2, 201, 410, 2), self.tank(2, 199, 399, 2),
                      self.tank(2, 199, 404, 3), self.tank(2, 199, 404, 2, stamina=19),
                      self.tank(2, 199, 404, 2, deaths=.01)]:
            self.assertIsNone(roles.superior(worse, ref, 3))

    def test_healing_requires_resolved_paired_advantage_in_same_context(self):
        def trial(item, samples, context, kind):
            return roles.Trial(item, item, kind, {"hps": samples}, (), 0, context)
        ref = trial(5, [400, 420, 400, 420], (0, None, 17), "control")
        higher = trial(6, [402, 422, 402, 422], ref.context, "launch")
        noisy = trial(7, [402, 410, 400, 430], ref.context, "launch")
        other = trial(8, [450] * 4, (0, None, 18), "control")
        rows = roles.comparable_pairs([ref, higher, noisy, other])
        self.assertEqual([(r["winner"], r["loser"], r["companion"]) for r in rows], [(6, 5, 17)])

    def test_same_slot_weapon_enchant_and_companion_constraints(self):
        base = [{} for _ in roles.SLOTS]
        base[10:12] = [{"id": 11}, {"id": 12}]
        base[14:16] = [{"id": 14, "enchant": 1900}, {"id": 15, "enchant": 7}]
        native = {i: {"id": i} for i in [11, 12, 14, 16, 20, 21]}
        native[15] = native[22] = {"weaponType": 7}
        def case(pos, item, extra=None, role="healer", mob=0):
            swap = {str(pos): {"id": item}, **(extra or {})}
            j = {"mob": mob, "pos": pos, "item": item, "set": swap}
            return roles.single_swap(j, base, native, role)
        self.assertIsNone(case(14, 16))
        self.assertIsNone(case(15, 22))
        self.assertIsNone(case(10, 20, {"11": {"id": 21}}))
        self.assertIsNone(case(10, 20, mob=8))
        self.assertEqual(case(10, 20), (0, None, 12))
        self.assertEqual(case(15, 22, role="tank"), (0, None, 14))

    def test_portable_export_retains_protocols_confidence_and_weapon_exclusions(self):
        with roles.OUTPUT.open(encoding="utf-8") as file:
            evidence = json.load(file)
        self.assertEqual(evidence["revision"], roles.ENGINE_REV)
        self.assertEqual(evidence["swingRelease"], roles.SWING_RELEASE)
        self.assertEqual(len(evidence["profiles"]), 16)
        self.assertEqual(evidence["iterations"], 2000)
        for profile, slots in evidence["profiles"].items():
            source = evidence["protocols"][profile]
            self.assertNotIn("main", slots)
            if source != "tank":
                self.assertNotIn("off", slots)
            for slot, edges in slots.items():
                for e in edges:
                    self.assertNotEqual(e["winner"], e["loser"])
                    self.assertEqual("companion" in e, slot in ("off", "trinket", "finger"))
                    self.assertEqual(set(e["difference"]), {"dtps", "threat", "tmi"} if source == "tank" else {"hps"})
                    self.assertTrue(all(roles.DIRECTIONS[k] * mean >= hw for k, (mean, hw) in e["difference"].items()))


if __name__ == "__main__":
    unittest.main()
