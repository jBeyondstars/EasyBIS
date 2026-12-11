import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_dps_neutral_caster as caster  # noqa: E402


class CasterOutfitEvidence(unittest.TestCase):
    def test_require_direct_controls_for_all_changed_tier_slots(self):
        baseline = [{"id": i + 1} for i in range(17)]
        group = dict(slots=(0, 2, 4, 9), targets=[4], reference=baseline)
        changed = list(baseline)
        changed[0] = {"id": 101}
        self.assertEqual(caster.compared_positions(group, changed), [0, 4])
        self.assertEqual(caster.compared_positions(group, baseline), [4])

    def test_a_ring_can_be_confirmed_while_its_partner_is_tied(self):
        base = [{"id": i + 10} for i in range(17)]
        keep_one = list(base)
        keep_one[11] = {"id": 400}
        omit_both = list(base)
        omit_both[10:12] = [{"id": 400}, {"id": 401}]
        groups = dict(slots=(10, 11), label="finger")
        a = caster.joint.signature(base)
        trials = {a: base, "b": keep_one, "c": omit_both}
        bench = SimpleNamespace(cache={"a": [20, 19, 21], "b": [20, 19, 21], "c": [9, 8, 10]})
        result = dict(winner=a, critical=3, requests={a: {0: "a"}, "b": {0: "b"}, "c": {0: "c"}})
        self.assertEqual(caster.proven_positions(base, groups, trials, result, bench), [10])
