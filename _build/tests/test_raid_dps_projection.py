import json
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest

BUILD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BUILD))
from raid_dps_projection import collect  # noqa: E402
from raid_measured import UPDATE_REVISION  # noqa: E402
from raid_sim_campaign import encode  # noqa: E402


class CollectOutfits(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a = list(range(1, 18))
        self.b = self.a.copy()
        self.b[4] = 100
        self.c = self.a.copy()
        self.c[2] = 200

    def row(self, ref, win, positions):
        return dict(profile="WARRIOR-2-a", reference=ref, winner=win, positions=positions)

    def report(self, name, rows, **extra):
        file = Path(self.tmp.name) / f"raid_dps_{name}.json"
        if name == "close" and "aggregateRoutes" not in extra:
            baseline = collect([file.with_name("raid_dps_focus.json")])
            extra["aggregateRoutes"] = sha256(encode(baseline["outfits"])).hexdigest()
        file.write_text(json.dumps(dict(revision=UPDATE_REVISION, plan=name, outfits=rows, **extra)))
        return file

    def test_merge_certified_positions_only_on_identical_outfit(self):
        focus = self.report("focus", [self.row(self.a, self.b, [4])])
        tier = self.report("tier_finalists", [self.row(self.a, self.b, [7])])
        result = collect([tier, focus])
        self.assertEqual(result["outfits"], [self.row(self.a, self.b, [4, 7])])
        self.assertEqual(set(result["sources"]), {focus.name, tier.name})

    def test_overlapping_winners_require_joint_comparison_on_same_suffix(self):
        focus = self.report("focus", [self.row(self.a, self.b, [4])])
        tier = self.report("tier_finalists", [self.row(self.a, self.c, [2])])
        checked = dict(profile="WARRIOR-2-a", reference=self.b)
        joint = self.report("joint", [], checkedReferences=[dict(checked, referenceSuffixes=[1] + [0] * 16)])
        with self.assertRaisesRegex(ValueError, "joint outfit comparison"):
            collect([focus, tier, joint])
        joint = self.report("joint", [], checkedReferences=[checked])
        self.assertEqual(collect([tier, focus, joint])["outfits"], [self.row(self.a, self.b, [4])])

    def test_followup_on_final_gear_retains_prior_marks(self):
        first = self.report("focus", [self.row(self.a, self.b, [4])])
        more = self.report("close", [self.row(self.b, self.b, [9]), self.row(self.b, self.b, [11])])
        self.assertEqual(collect([more, first])["outfits"],
                         [self.row(self.a, self.b, [4]), self.row(self.b, self.b, [4, 9, 11])])
        more = self.report("close", [self.row(self.b, self.c, [9])])
        with self.assertRaisesRegex(ValueError, "earlier positions need rechecking"):
            collect([more, first])
        more = self.report("close", [self.row(self.a, self.c, [4, 9])])
        with self.assertRaisesRegex(ValueError, "did not use the installed outfit"):
            collect([more, first])

    def test_confirmed_change_can_replace_a_self_route(self):
        first = self.report("focus", [self.row(self.a, self.a, [4])])
        more = self.report("close", [self.row(self.a, self.b, [4, 9])])
        self.assertEqual(collect([more, first])["outfits"], [self.row(self.a, self.b, [4, 9])])
        more = self.report("close", [self.row(self.a, self.b, [4, 9])], aggregateRoutes="unrelated")
        with self.assertRaisesRegex(ValueError, "different outfit routes"):
            collect([more, first])

    def test_neutral_report_can_start_a_new_profile_but_cannot_replace_the_wrong_gear(self):
        dry = self.report("neutral_warrior", [self.row(self.a, self.b, [4])])
        self.assertEqual(collect([dry])["outfits"], [self.row(self.a, self.b, [4])])
        prior = self.report("focus", [self.row(self.c, self.c, [2])])
        with self.assertRaisesRegex(ValueError, "did not use the installed outfit"):
            collect([dry, prior])

    def test_changed_outfit_can_explicitly_retract_a_prior_measurement(self):
        first = self.report("focus", [self.row(self.a, self.b, [4, 6])])
        changed = dict(self.row(self.b, self.c, [2]), provisional=[4, 6])
        follow = self.report("equiv_nonwar", [changed])
        self.assertIn(changed, collect([first, follow])["outfits"])
        follow = self.report("equiv_nonwar", [dict(changed, provisional=[4])])
        with self.assertRaisesRegex(ValueError, "earlier positions"):
            collect([first, follow])

    def test_followup_on_same_outfit_merges_retractions_and_new_evidence(self):
        first = self.report("focus", [dict(self.row(self.a, self.b, [2, 4]), provisional=[6, 8])])
        more = self.report("equiv_warrior", [dict(self.row(self.b, self.b, [6]), provisional=[4]),
                                            dict(self.row(self.b, self.b, []), provisional=[12])])
        self.assertIn(dict(self.row(self.b, self.b, [2, 6]), provisional=[4, 8, 12]),
                      collect([first, more])["outfits"])

    def test_shadow_neck_checks_follow_the_last_outfit_and_bind_its_equivalences(self):
        suffix = [0] * 17
        suffix[5] = 13062
        ref = self.a.copy()
        ref[1] = 18404
        ref[11] = 20682
        saved = dict(profile="PRIEST-3-a", reference=self.b, winner=ref,
                     positions=[0, 10, 11], winnerSuffixes=suffix)
        old = self.report("equiv_nonwar", [saved])
        first = self.report("focus", [dict(saved, reference=self.b, winner=self.b, positions=[],
                                         winnerSuffixes=[0] * 17)])
        routes = collect([first, old])["outfits"]
        win = ref.copy()
        win[1] = 22403
        row = dict(profile="PRIEST-3-a", reference=ref, winner=win, referenceSuffixes=suffix,
                   winnerSuffixes=suffix, positions=[0, 1, 10, 11])
        tie = dict(profile="PRIEST-3-a", reference=win, referenceSuffixes=suffix, position=11,
                   primary=20682, alternatives=[dict(id=22433, delta=-0.5, lower=-0.8, upper=-0.2, n=2000)])
        document = dict(plan="neck", revision=UPDATE_REVISION, baseRoutes=sha256(encode(routes)).hexdigest(),
                        outfits=[row], equivalences=[tie], margin=1, alpha=0.05)
        path = Path(self.tmp.name) / "raid_shadow_necks.json"
        def verify(**update):
            path.write_text(json.dumps({**document, **update}))
            return collect([path, first, old])
        projection = verify()
        self.assertIn(row, projection["outfits"])
        self.assertEqual(projection["shadowNecks"]["changedProfiles"], ["PRIEST-3-a"])
        with self.assertRaisesRegex(ValueError, "different outfit routes"):
            verify(baseRoutes="stale")
        with self.assertRaisesRegex(ValueError, "installed outfit"):
            verify(outfits=[dict(row, referenceSuffixes=[0] * 17, winnerSuffixes=[0] * 17)])
        with self.assertRaisesRegex(ValueError, "earlier positions"):
            verify(outfits=[dict(row, positions=[1, 10, 11])])
        with self.assertRaisesRegex(ValueError, "final measured outfit"):
            verify(equivalences=[dict(tie, reference=ref)])
        unchanged = verify(outfits=[dict(row, winner=ref, positions=[1])], equivalences=[])
        self.assertEqual(unchanged["shadowNecks"]["changedProfiles"], [])
        self.assertEqual(unchanged["outfits"][-1]["positions"], [0, 1, 10, 11])
