import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_dps_equiv_nonwar as rankings
import raid_dps_equiv_nonwar_finalists as finalists
import raid_dps_equiv_nonwar_report as report


class Equivalence(unittest.TestCase):
    def test_ring_finalists_require_a_single_swap_and_mutual_equivalence(self):
        bench = SimpleNamespace(
            cache={"worn": [10] * 4, "a": [9.6] * 4, "b": [10.8] * 4}
        )
        requests = {k: {1: k} for k in bench.cache}
        gear = {"worn": (1, 2), "a": (1, 3), "b": (1, 4)}
        contrasts = {
            k: rankings.paired("worn", k, requests, bench, 2) for k in ("a", "b")
        }
        found, _, _, _ = finalists.classify(
            gear["worn"], gear, "worn", contrasts, requests, bench, 2
        )
        self.assertNotIn("a", found)
        gear["b"] = (5, 6)
        found, _, _, _ = finalists.classify(
            gear["worn"], gear, "worn", contrasts, requests, bench, 2
        )
        self.assertEqual(found, [])

    def test_changed_gear_only_retains_retested_positions(self):
        first = [{"id": i + 1} for i in range(17)]
        changed = [*first[:10], {"id": 999}, *first[11:]]
        result = report.transition("WARLOCK-3-h", first, changed, {0, 10}, {0, 2, 4, 9})
        self.assertEqual(result["positions"], [0, 10])
        self.assertEqual(result["provisional"], [2, 4, 9])

    def test_seed_ranges_are_counted_once(self):
        bench = SimpleNamespace(
            cache={"a": [1, 2, 3], "b": [2, 3, 4], "c": [3, 4], "d": [4, 5]}
        )
        requests = {"x": {10: "a", 12: "c"}, "y": {10: "b", 12: "d"}}
        out = rankings.paired("x", "y", requests, bench, 2)
        self.assertEqual((out["n"], out["delta"]), (4, 1))
        self.assertEqual(out["seedIntervals"], [[10, 13], [13, 14]])
        self.assertFalse(rankings.equiv.equivalence(out))

    def test_two_alternatives_must_be_close_to_each_other(self):
        bench = SimpleNamespace(
            cache={k: [v, v] for k, v in (("x", 10), ("a", 9.2), ("b", 10.8))}
        )
        requests = {k: {1: k} for k in bench.cache}
        result, again = rankings.assess("x", requests, requests, requests, bench, 2)
        self.assertEqual(result["state"], "undecided")
        self.assertEqual(again, set(requests))

    def test_changed_companion_cannot_be_a_single_slot_equivalence(self):
        bench = SimpleNamespace(
            cache={k: [v, v] for k, v in (("x", 10), ("a", 9.7), ("b", 13))}
        )
        requests = {k: {1: k} for k in bench.cache}
        result, _ = rankings.assess("x", {"x": 0, "a": 0}, requests, requests, bench, 2)
        self.assertEqual(result["state"], "superiorOutfit")
        self.assertEqual(result["superior"], ["b"])

    def test_weaker_unclassified_rival_does_not_block_known_equal_items(self):
        bench = SimpleNamespace(
            cache={"x": [10] * 4, "a": [10] * 4, "b": [8.8, 9.4] * 2}
        )
        requests = {k: {1: k} for k in bench.cache}
        result, _ = rankings.assess("x", requests, requests, requests, bench, 2)
        self.assertEqual(result["state"], "equivalent")
        self.assertEqual(result["members"], ["a"])
        self.assertEqual(result["unclassifiedInferior"][0]["rival"], "b")
