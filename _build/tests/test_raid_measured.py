"""Phase 1 measured substitutions use an ordinal and the recorded profile's own companion."""
from dataclasses import replace
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

BUILD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BUILD))
import fdb  # noqa: E402
import ladders  # noqa: E402
import luaout  # noqa: E402
import raid_measured  # noqa: E402
import test_addon  # noqa: E402


class RaidMeasuredTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fdb.load(BUILD / "cache/ForeverDB")

    def test_paired_uncertainty_and_controls_on_different_scales(self):
        data = [[1, -8, .8, 1], [2, -10, .8, 2], [3, -18, 1, 3], [4, -30, 2, 4]]
        self.assertEqual(set(raid_measured.dps_edges(data, {1})), {(1, 3), (1, 4)})
        first = ladders.Entry(3, 300, "", None, True, False, False, False, False, False, None)
        estimated = replace(first, item_id=1, phase=1, score=12, raid_estimate=True)
        provisional = replace(first, item_id=9, phase=1, score=150, model="assumed_proc", estimated=True)
        rows = [first, provisional, estimated]
        ordered = raid_measured.ordered(rows, "a", {(1, 3), (9, 3)})
        self.assertEqual([x.item_id for x in ordered], [1, 9, 3])
        self.assertIs(ordered[1], provisional)
        self.assertEqual([x.score for x in ordered], [300, 150, 12])
        self.assertTrue(ordered[0].can_be_best and ordered[0].raid_measured and ordered[0].unscored)
        self.assertFalse(ordered[0].raid_estimate)
        self.assertIn("y", luaout.encode_entry(ordered[0]).split(":")[2])
        self.assertEqual(rows[0], first)
        at_same_score = replace(provisional, score=12, model=None)
        original = [first, at_same_score, estimated]
        kept = raid_measured.ordered(original, "a", {(1, 3), (9, 3)}, legacy_partial={9})
        self.assertIs(kept[1], at_same_score)
        projected = replace(at_same_score, model="unmeasured", estimated=True, alternative_only=True)
        hidden = replace(projected, item_id=42, model="unregistered_effect")
        restricted = raid_measured.ordered([first, hidden, projected], "a", {(42, 3), (9, 3)})
        self.assertIs(restricted[1], hidden)
        with self.assertRaisesRegex(ValueError, "Contradictory"):
            raid_measured.ordered(rows, "a", {(3, 1), (1, 3)})
        disconnected = [replace(first, item_id=i, phase=1) for i in (11, 12, 13, 14)]
        ordered = raid_measured.ordered(disconnected, "a", {(14, 11), (13, 12)})
        self.assertEqual([e.item_id for e in ordered], [14, 13, 12, 11])

    def test_portable_measurements_cover_only_generic_dps_and_keep_job_provenance(self):
        data = json.loads((BUILD / "corrections/raid_measured_dps.json").read_bytes())
        self.assertEqual((data["plan"], data["revision"], data["iterations"]),
                         (raid_measured.PLAN, raid_measured.VERIFIED_REVISION, 2000))
        self.assertEqual(len(data["profiles"]), 44)
        self.assertNotIn("SHAMAN-3-a", data["profiles"])
        self.assertNotIn("WARRIOR-3-h", data["profiles"])
        for side in "ah":
            groups = data["profiles"][f"SHAMAN-2-{side}"]["main"]
            pairs = set(raid_measured.dps_edges(groups[0]["samples"], set(data["launch"])))
            self.assertIn((278669, 278477), pairs)
            self.assertFalse(any(280206 in pair for pair in pairs))
            self.assertTrue(all(len(row) == 4 for row in groups[0]["samples"]))

    def test_build_rejects_an_incomplete_set_of_portable_results(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(raid_measured, "DIRECTORY", Path(tmp)):
            (Path(tmp) / "raid_measured_dps.json").write_text(json.dumps({
                "plan": raid_measured.PLAN, "revision": raid_measured.VERIFIED_REVISION, "profiles": {}
            }), encoding="utf-8")
            with self.assertRaisesRegex(FileNotFoundError, "raid_measured_support"):
                raid_measured.edges.__wrapped__()
            (Path(tmp) / "raid_measured_support.json").write_text(json.dumps({
                "plan": raid_measured.PLAN, "revision": raid_measured.VERIFIED_REVISION, "profiles": {}
            }), encoding="utf-8")
            with self.assertRaisesRegex(FileNotFoundError, "raid_measured_20261211"):
                raid_measured.edges.__wrapped__()

    def test_december_11_tank_trials_apply_while_restoration_keeps_stat_weights(self):
        data = json.loads((raid_measured.DIRECTORY / raid_measured.UPDATE_FILENAME).read_bytes())
        self.assertEqual((data["selection"], data["requiredJobs"], data["previouslyCompletedControls"],
                          data["reviewedNativeJobs"], data["restorationJobs"], len(data["targets"])),
                         (raid_measured.UPDATE_SELECTION, 6047, 2122, 8169, 320, 82))
        examples = [("SHAMAN", "a", 278318, 278273, "hps", (1198, 958)),
                    ("WARRIOR", "h", 278273, 278318, "dtps", (789, 1089))]
        for cls, side, winner, loser, metric, jobs in examples:
            profile = f"{cls}-3-{side}"
            edge = next(e for g in data["profiles"][profile]["head"] for e in g["edges"]
                        if (e["winner"], e["loser"]) == (winner, loser))
            self.assertEqual(tuple(edge["jobs"]), jobs)
            gap, radius = edge["difference"][metric]
            self.assertGreater(abs(gap), radius)
            ladder = ladders.full_ladder(self.db, cls, 3, "pve", "head")
            current = {e.shown(side): e for e in ladders.visible(ladder, (side, False, False, 1, False))}
            if metric == "hps":
                self.assertFalse(any(e.raid_measured for e in current.values()))
                self.assertFalse(current[winner].unscored)
            else:
                self.assertTrue(current[winner].raid_measured and current[winner].unscored)
                if loser in current:
                    self.assertLess(list(current).index(winner), list(current).index(loser))
            for item in (278258, 278960):
                if item in current:
                    self.assertFalse(current[item].raid_measured)
            self.assertNotIn(winner, {e.shown(side) for e in ladders.visible(ladder, (side, False, False, 0, False))})

    @unittest.skipIf(test_addon.lupa is None, "lupa is not installed")
    def test_holy_priest_gloves_in_pre_raid_and_phase_one(self):
        game = test_addon.Game()
        data = game.ns.Ladders.Decode("PRIEST")
        for side in "ah":
            for phase in (0, 1):
                flt = game.lua.table(side=side, phase=phase, alternatives=6)
                hands = game.ns.Ladders.Compute(data, 2, "pve", flt).hands
                # The raid gloves complete the set in Phase 1; Desert Bloom Gloves stay the best single piece.
                self.assertEqual(hands.best[1].id, 280913 if phase else 20717)
                self.assertEqual(hands.standalone and hands.standalone.id, 20717 if phase else None)
                self.assertNotIn(278413, [row.id for row in hands.alts.values()])

    def test_shaman_chopper_and_ret_partial_stay_distinct_through_phase_and_pvp_filters(self):
        for cls, spec in (("SHAMAN", 2), ("PALADIN", 3)):
            ladder = ladders.full_ladder(self.db, cls, spec, "pve", "main")
            kept = ladders.kept_ladder("main", ladder)
            for side in "ah":
                flt = (side, False, False, 1, False)
                full = ladders.visible(ladder, flt)
                candidates = {e.item_id: e for e in ladders.visible(kept, flt)}
                self.assertTrue(candidates[278669].raid_measured)
                self.assertFalse(candidates[280206].raid_measured)
                if cls == "SHAMAN":
                    self.assertLess(full.index(candidates[278669]), full.index(candidates[278477]))
                for phase in (0, 9):
                    self.assertFalse(any(e.raid_measured for e in ladders.visible(kept, (side, False, False, phase, False))))
                pvp = ladders.full_ladder(self.db, cls, spec, "pvp", "main")
                self.assertFalse(any(e.raid_measured for e in ladders.visible(pvp, flt)))

    def test_archived_fury_offhand_has_no_eligible_measured_context_after_the_rotation_audit(self):
        ladder = ladders.kept_ladder("off", ladders.full_ladder(self.db, "WARRIOR", 2, "pve", "off"))
        for side in "ah":
            flt = (side, False, False, 1, False)
            self.assertFalse(raid_measured.edges().get((f"WARRIOR-2-{side}", "off")))
            for companion in (None, 22384, 278209):
                self.assertFalse(any(e.raid_measured for e in ladders.visible(ladder, flt, companion)))

    def test_paired_raid_rows_identify_the_held_item_for_their_numeric_comparisons(self):
        slots = {s: ladders.full_ladder(self.db, "MAGE", 1, "pve", s) for s, _ in ladders.SLOTS}
        rows = ladders.visible_slots(slots, ("a", False, False, 1, False))["trinket"]
        self.assertEqual(rows[0].item_id, 18468)
        self.assertIsNone(rows[0].paired_with)
        eye = next(e for e in rows if e.item_id == 13968)
        self.assertEqual(eye.paired_with, 18468)

    @unittest.skipIf(test_addon.lupa is None, "lupa is not installed")
    def test_real_shaman_measurement_reaches_the_lua_raid_list_in_both_languages(self):
        modes = {mode: {slot: [] for slot, _ in ladders.SLOTS} for mode in ladders.MODES}
        modes["pve"]["main"] = ladders.kept_ladder("main", ladders.full_ladder(self.db, "SHAMAN", 2, "pve", "main"))
        with patch("specs.order", return_value=[2]):
            encoded = luaout.lists_file(self.db, {"SHAMAN": {2: modes}})
        block = encoded.split("SHAMAN = [==[\n", 1)[1].split("\n]==]", 1)[0]

        def inject(ns):
            ns.data.lists.SHAMAN = block

        for locale, side in (("enUS", "Alliance"), ("frFR", "Horde")):
            with self.subTest(locale=locale):
                game = test_addon.Game(locale=locale, faction=side, cls="SHAMAN", spec=("SHAMAN", 2), prepare=inject)
                ns = game.ns
                pick = ns.Ladders.For("SHAMAN", 2, "pve").main.best[1]
                self.assertEqual(pick.id, 278669)
                self.assertTrue(pick.raidMeasured)
                self.assertFalse(pick.raidEstimate)
                ns.Browser.Open()
                ns.Browser.ShowRaids()
                pieces = {e.piece.id: e.piece for raid in ns.DungeonView.view.model.runs.values()
                          for e in raid.entries.values()}
                self.assertTrue(pieces[278669].best and pieces[278669].raidMeasured)
                self.assertIn(("<classicon-shaman> Shaman", "BiS " + ns.ListName("pve")), game.lines(278669))
                ns.SetPhase(ns, 0)
                self.assertFalse(ns.Ladders.For("SHAMAN", 2, "pve").main.best[1].raidMeasured)


if __name__ == "__main__":
    unittest.main()
