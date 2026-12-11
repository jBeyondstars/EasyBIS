import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_dps_neutral_nonwar as rankings


class FixtureBench:
    def __init__(self):
        self.cache = {}

    def measure(self, name, trials, scenes, look, subset):
        self.last_scene = tuple(scenes[0])
        hashes = {}
        for key in subset[self.last_scene]:
            h = f"{key}-{look}"
            if look == 0:
                # The noisy A remains tied with B; B itself eliminates C.
                self.cache[h] = {
                    "a": [86, 114] * 4,
                    "b": [99, 101] * 4,
                    "c": [97, 99] * 4,
                }[key]
            else:
                self.cache[h] = {"a": [104, 106], "b": [99, 101], "c": [97, 99]}[
                    key
                ] * 80
            hashes[self.last_scene, key] = h
        return hashes


class NeutralDpsTest(unittest.TestCase):
    def test_release_uses_the_terminal_17_pieces_and_keeps_every_prior_certification(
        self,
    ):
        release = rankings.batch.read(rankings.EXPORT)
        prior = rankings.batch.read(rankings.close.EXPORT)
        routes = rankings.projection.add_final_checks(
            prior["inputRoutes"], prior["outfits"]
        )
        self.assertEqual(release["inputs"]["inputRoutes"], rankings.tier.digest(routes))
        for row in release["outfits"]:
            profile = row["profile"]
            rec = release["profiles"][profile]
            self.assertEqual(rec["status"], "verified")
            self.assertEqual(rankings.focus.ids(rec["reference"]), row["reference"])
            self.assertEqual(rankings.focus.ids(rec["proposed"]), row["winner"])
            self.assertEqual(len(row["winner"]), 17)
            self.assertLessEqual(set(rec["prior"]), set(row["positions"]))
            self.assertTrue(
                all(g["scenario"] == [0, 0, 0] for g in rec["checks"].values())
            )
        for note in release["hunterPrism"]["noDynamiteSurvival"].values():
            self.assertFalse(note["portable"])
            self.assertGreater(note["difference"]["lower"], 0)
            self.assertFalse(
                any("item:18588" in observed for observed in note["measuredActions"])
            )

    def test_final_winner_must_directly_retest_an_early_eliminated_rival(self):
        trials = {key: [{"id": pos + 1}] for pos, key in enumerate("abc")}
        bench = FixtureBench()
        result = rankings.duel("test", trials, bench)
        self.assertEqual(result["finalists"], ["a"])
        self.assertGreater(len(result["requests"]["c"]), 1)
        self.assertEqual(rankings.proven(result, [0]), {"a": [0]})
        self.assertEqual(bench.last_scene, (0, 0, 0))

    def test_unknown_hunter_casts_including_misses_block_a_prism_exemption(self):
        unit = {
            "actions": [
                {"id": {"spellId": 999999}, "targets": [{"casts": 1, "damage": 0}]}
            ]
        }
        with self.assertRaisesRegex(ValueError, "Unverified Hunter action"):
            rankings.prism.sources(unit, {999999: '"Test spell", DefenseType: 1,'})

    def test_player_explosive_count_and_ranged_spell_are_kept_separate_from_the_pet(
        self,
    ):
        unit = {
            "actions": [
                {"id": {"itemId": 18588}, "targets": [{"casts": 6, "damage": 1200}]},
                {"id": {"spellId": 14287}, "targets": [{"casts": 9, "damage": 2000}]},
            ],
            "pets": [
                {"actions": [{"id": {"spellId": 9999}, "targets": [{"casts": 20}]}]}
            ],
        }
        self.assertEqual(
            rankings.prism.sources(unit, {14287: '"Arcane Shot", DefenseType: 3,'}),
            {"spell:14287:ranged": 9, "item:18588": 6},
        )


if __name__ == "__main__":
    unittest.main()
