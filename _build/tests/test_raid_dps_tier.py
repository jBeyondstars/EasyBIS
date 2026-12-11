import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_dps_tier as tier
import raid_dps_tier_context as context
import raid_dps_tier_challengers as challengers


def fixture():
    gear = [{"id": pos + 100} for pos in range(17)]
    gear[5]["randomSuffix"] = 13062
    two = tier.equip(gear, {0: {"id": 501}, 9: {"id": 502}})
    first = tier.equip(gear, {0: {"id": 501}})
    trials = {"original": gear, "two": two, "first": first}
    menus = {str(pos): [g[pos] for g in trials.values()] for pos in tier.POSITIONS}
    rec = dict(reference=gear, referenceKey="original", menus=menus, trials=trials, targets=[0, 9])
    return rec, trials


def samples(points):
    return {k: {"samples": v, "mean": sum(v) / len(v)} for k, v in points.items()}


class TierTest(unittest.TestCase):
    def test_paired_differences_resolve_an_exact_outfit_and_keep_the_suffixes(self):
        rec, trials = fixture()
        rows = samples(dict(original=[20, 40, 30], first=[23, 43, 33], two=[25, 45, 35]))
        result = tier.assess(rec, trials, rows, {})
        self.assertEqual(result["validated"], [0, 9])
        proof = tier.projection("PRIEST-3-a", rec["reference"], trials["two"], result["validated"])
        self.assertEqual(proof["referenceSuffixes"], [0]*5 + [13062] + [0]*11)
        self.assertEqual(proof["referenceSuffixes"], proof["winnerSuffixes"])

    def test_an_indecisive_changed_position_holds_back_the_entire_changed_outfit(self):
        rec, trials = fixture()
        rows = samples(dict(original=[10, 20, 30], first=[20, 30, 40], two=[21, 29, 42]))
        outcome = tier.assess(rec, trials, rows, {})
        self.assertFalse(outcome["validated"])
        self.assertFalse(outcome["alternatives"]["first"]["resolved"])

    def test_a_partial_challenger_limits_the_comparison_even_if_its_dps_is_lower(self):
        rec, trials = fixture()
        rows = samples(dict(original=[20, 30, 40], first=[10, 20, 30], two=[5, 15, 25]))
        outcome = tier.assess(rec, trials, rows, {"502": ["unaudited proc"]})
        self.assertFalse(outcome["validated"])
        self.assertIn("502", outcome["modelLimits"])

    def test_live_and_secondary_outfits_compare_the_same_armor_with_current_enchants(self):
        live_file = tier.WORK / "live/plan.json.gz"
        context_file = context.WORK / "plan.json.gz"
        if not (live_file.exists() and context_file.exists()):
            self.skipTest("local signed campaign plans unavailable")
        live, second = map(tier.batch.read, (live_file, context_file))
        focus = tier.batch.read(tier.focus.WORK / "plan.json.gz")
        self.assertTrue(second["contextOnly"])
        self.assertEqual(second["livePlan"], live["signature"])
        target_ids = {r["reference"][i]["id"] for r in live["profiles"].values() for i in r["targets"]}
        self.assertEqual(len(target_ids), 13)
        self.assertEqual(sum(len(r["targets"]) for r in live["profiles"].values()), 43)
        for name, rec in live["profiles"].items():
            self.assertEqual(rec["reference"], focus["profiles"][name])
            if not rec["referenceLimits"]:
                self.assertNotIn(name, second["profiles"])
                continue
            alt = second["profiles"][name]
            restored = deepcopy(alt["reference"])
            for idx, change in alt["replacements"].items():
                self.assertEqual(restored[int(idx)], change["new"])
                self.assertNotIn(int(idx), tier.POSITIONS)
                restored[int(idx)] = change["old"]
            self.assertEqual(restored, rec["reference"])
            self.assertFalse(alt["referenceLimits"])
            for pos in tier.POSITIONS:
                self.assertEqual(alt["reference"][pos], rec["reference"][pos])

    def test_contextual_evidence_cannot_be_exported_as_a_generic_outfit(self):
        rec, trials = fixture()
        rec.update(replacements={"15": {"old": {"id": 123}, "new": {"id": 115}}}, referenceLimits={})
        plan = dict(contextOnly=True, profiles={"P":rec}, signature="fixture", issues={}, iterations=3, seed=10)
        rows = samples(dict(original=[20, 40, 30], first=[23, 43, 33], two=[25, 45, 35]))
        for k, v in rows.items():
            v["requestSha256"] = k
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            result = tier.review(plan, path, {"P":trials}, {"P":rows}, {}, path/"export.json")
        self.assertEqual(result["outfits"], [])
        self.assertEqual(result["contexts"][0]["positions"], [0, 9])
        self.assertTrue(result["contexts"][0]["conditional"])

    def test_corrected_warrior_keeps_external_debuffs_and_checks_damage_per_spec(self):
        helper = tier.warrior
        sunder = {"castSpell": {"spellId": {"spellId": 11597}}}
        groups = [{"name": n, "actions": [{"action": deepcopy(sunder)}]} for n in helper.SUNDER_GROUPS]
        cooldown = {"action": {"groupReference": {"groupName": "Cooldowns"}}}
        priority = [cooldown] + [{"action": {"groupReference": {"groupName": v["name"]}}} for v in groups]
        unit = {"rotation": dict(groups=groups, priorityList=priority)}
        req = {"raid": {"debuffs": {"exposeArmor": True, "sunderArmor": True}, "parties": [{"players":[unit]}]}}
        original = deepcopy(req)
        helper.correct_rotation(req, "ROGUE-2-h")
        self.assertEqual(req, original)
        helper.correct_rotation(req, "WARRIOR-1-a")
        helper.correct_rotation(req, "WARRIOR-1-a")
        self.assertEqual(unit["rotation"]["priorityList"], [cooldown])
        self.assertEqual(req["raid"]["debuffs"], original["raid"]["debuffs"])
        actions = [{"id":{"spellId":21553}, "targets":[{"casts":10, "damage":2500}]}]
        native = {"raidMetrics":{"parties":[{"players":[{"actions":actions}]}]}}
        self.assertTrue(helper.active_rotation("WARRIOR-1-a", native))
        self.assertFalse(helper.active_rotation("WARRIOR-2-a", native))
        actions[0]["targets"][0]["damage"] = 0
        self.assertFalse(helper.active_rotation("WARRIOR-1-a", native))

    def test_tier_challenger_evidence_keeps_wet_and_target_dependent_sets_separate(self):
        if not challengers.EXPORT.is_file():
            self.skipTest("local Tier 1 challenger evidence unavailable")
        proof = tier.batch.read(challengers.EXPORT)
        self.assertEqual([(r["profile"], r["positions"]) for r in proof["outfits"]],
                         [("DRUID-4-a", [9]), ("DRUID-4-h", [9])])
        for row in proof["outfits"]:
            self.assertEqual(row["winner"], row["reference"])
            self.assertEqual(row["winner"][9], 278930)
        rows = proof["cohorts"]
        self.assertEqual(len({r["profile"] for r in rows}), 8)
        for side in "ah":
            cat = [r for r in rows if r["profile"] == "DRUID-4-" + side]
            self.assertEqual({(r["mob"],r["area"],r["water"]) for r in cat},
                             {(mob,area,water) for mob in (0,2) for area in (0,1) for water in (0,14,15)})
            self.assertTrue(all(r["thresholdCount"] == 16 and r["rival"] == 280996 for r in cat))
            self.assertTrue(all(not r["limits"] and r["uniqueBest"] and r["reference"] == r["best"] for r in cat))
            self.assertTrue(all(r["referenceMinusTier"] > r["halfWidth"] for r in cat))
            self.assertTrue(all(r["n"] == 8000 for r in cat if not r["water"]))
            for spec in (2,4):
                hunter = [r for r in rows if r["profile"] == f"HUNTER-{spec}-{side}"]
                self.assertEqual({r["mob"] for r in hunter}, {0,1,4})
                self.assertTrue(all(r["rival"] == 280894 and bool(r["limits"]) != bool(r["replacements"]) for r in hunter))

    def test_a_feral_focus_release_requires_every_context_on_the_same_enchanted_outfit(self):
        profile = "DRUID-4-a"
        ref = [{"id": pos + 20} for pos in range(17)]
        ref[9] = {"id":278930, "enchant":1887}
        ref[3]["randomSuffix"] = 42
        compact = tier.projection(profile, ref, ref, [9])
        pending = [{**compact, "tierCompetitor":280996}]
        rows = [dict(profile=profile, mob=mob, area=area, water=wet, slot=9, rival=280996,
                     uniqueBest=True, limits={}, replacements={}, best=deepcopy(ref), reference=deepcopy(ref),
                     thresholdCount=16, n=8000 if mob==0 or wet==0 else 2000, referenceMinusTier=3.0, halfWidth=1.5)
                for mob,area,wet in challengers.FERAL_CONTEXTS]
        def release(candidates, trials):
            return challengers.feral_outfits(candidates, {profile:ref}, trials)
        self.assertEqual(release(pending, rows), [compact])
        self.assertEqual(release([], rows), [])
        self.assertEqual(release(pending, rows[:-1]), [])
        self.assertEqual(release(pending, rows[:-1]+rows[:1]), [])
        self.assertEqual(release([pending[0], pending[0]], rows), [])
        self.assertEqual(release([{**pending[0],"tierCompetitor":280894}],rows), [])
        self.assertEqual(release([{**pending[0],"winnerSuffixes":[0]*17}],rows), [])
        first = rows[0]
        other = deepcopy(ref)
        other[9]["enchant"] = 9999
        for mismatch in ({"uniqueBest":False}, {"best":other}, {"reference":other}, {"n":16}, {"slot":2},
                         {"rival":123}, {"thresholdCount":15}, {"referenceMinusTier":1.5},
                         {"limits":{"unknown":"proc"}}, {"replacements":{"13":"changed"}}):
            with self.subTest(mismatch=mismatch):
                self.assertEqual(release(pending,[{**first,**mismatch}, *rows[1:]]), [])


if __name__ == "__main__":
    unittest.main()
