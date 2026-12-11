import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_dps_joint as joint


class FixtureBench:
    def __init__(self, values):
        self.values = values
        self.cache = {}

    def measure(self, name, trials, scenarios, look, subset):
        keys = {}
        for scene in scenarios:
            for gear in subset[scene]:
                key = (scene, gear, look)
                self.cache[key] = self.values(scene, gear, look)
                keys[scene, gear] = key
        return keys


class WarriorJointTest(unittest.TestCase):
    def test_pool_uses_matching_seed_indices_when_a_rival_reenters(self):
        bench = SimpleNamespace(cache={"a": [1, 2], "b": [7], "c": [11, 12, 13]})
        lhs, rhs = {0: "a", 2: "c"}, {0: "a", 1: "b", 2: "c"}
        common = lhs.keys() & rhs.keys()
        self.assertEqual(joint.pooled(bench, lhs, common), [1, 2, 11, 12, 13])
        self.assertEqual(joint.pooled(bench, lhs, common), joint.pooled(bench, rhs, common))

    def test_conditional_and_tied_outfits_do_not_establish_a_unique_winner(self):
        scenarios = [(0, 0, 0), (6, 7, 0), (6, 0, 0)]
        def draw(scene, gear, look):
            scores = {scenarios[0]: [18, 12], scenarios[1]: [13, 17], scenarios[2]: [20, 20]}
            value = scores[scene][int(gear)]
            return [value, value + 1, value - 1]
        rows = joint.compare("WARRIOR-2-a", {"0": [], "1": []}, scenarios, FixtureBench(draw))
        self.assertEqual({row["winner"] for row in rows[:2]}, {"0", "1"})
        self.assertEqual([row["resolved"] for row in rows], [True, True, False])

    def test_enchanted_focus_gear_is_preserved_when_tier_pieces_are_transplanted(self):
        base = [{"id": pos + 1, "enchant": 24} for pos in range(17)]
        old = [{"id": pos + 101, "randomSuffix": 54} for pos in range(17)]
        composed = joint.transplant(base, old, joint.tier.POSITIONS)
        self.assertEqual(composed[7], base[7])
        self.assertEqual(composed[4], old[4])
        composed[7]["id"] = 0
        composed[4]["randomSuffix"] = 0
        self.assertEqual(base[7]["id"], 8)
        self.assertEqual(old[4]["randomSuffix"], 54)


if __name__ == "__main__":
    unittest.main()
