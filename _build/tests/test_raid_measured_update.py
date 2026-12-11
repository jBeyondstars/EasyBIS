import gzip
import hashlib
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

BUILD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BUILD))
import raid_measured
import raid_measured_update as update
import raid_role_measured as roles


class RaidMeasurementUpdateTests(unittest.TestCase):
    def test_historical_comparisons_survive_except_for_a_contradictory_new_result(self):
        merged = defaultdict(lambda: defaultdict(set))
        old = merged["profile", "finger"]
        old[30].update({(11, 12), (12, 13), (13, 14), (41, 42)})
        old[31].add((11, 12))
        group = {"items": [11, 12, 13], "companion": 30, "edges": [{"winner": 13, "loser": 12}]}
        raid_measured.add_update(merged, {"profiles": {"profile": {"finger": [group]}}})
        self.assertEqual(old[30], {(11, 12), (13, 12), (13, 14), (41, 42)})
        self.assertEqual(old[31], {(11, 12)})
        group["edges"] = [{"winner": 11, "loser": 99}]
        with self.assertRaisesRegex(ValueError, "Invalid measured comparison"):
            raid_measured.add_update(merged, {"profiles": {"profile": {"finger": [group]}}})

    def test_inconclusive_retest_preserves_previous_edges_and_cycles_are_resolved_without_ties(self):
        merged = defaultdict(lambda: defaultdict(set))
        proof = merged["profile", "head"][None]
        old = {(1, 2), (2, 3), (3, 5), (1, 4), (6, 2)}
        proof.update(old)
        group = {"items": [1, 2, 3], "edges": []}
        data = {"profiles": {"profile": {"head": [group]}}}
        raid_measured.add_update(merged, data)
        self.assertEqual(proof, old)
        group["edges"].append({"winner": 3, "loser": 1})
        raid_measured.add_update(merged, data)
        self.assertEqual(proof, {(3, 1), (3, 5), (1, 4), (6, 2)})
        group["edges"].append({"winner": 1, "loser": 3})
        with self.assertRaisesRegex(ValueError, "Contradictory new comparisons"):
            raid_measured.add_update(merged, data)

    def test_only_matched_trials_with_a_new_target_can_yield_a_rank(self):
        def trial(item, dps, context, kind):
            return roles.Trial(item + 10, item, kind, {"dps": [dps] * 8}, (), 0, context)

        rows = [trial(1, 200, (10, 4, None, 50), "launch"), trial(2, 210, (10, 4, None, 50), "control"),
                trial(3, 800, (10, 5, None, 50), "control"), trial(4, 800, (11, 4, None, 50), "control"),
                trial(5, 800, (10, 4, None, 51), "launch"), trial(6, 800, (10, 4, None, 51), "control")]
        groups = update.comparisons(rows, {1, 5})
        self.assertEqual([(g["companion"], g["items"]) for g in groups], [(50, [1, 2]), (51, [5, 6])])
        self.assertEqual([(e["winner"], e["loser"]) for g in groups for e in g["edges"]], [(2, 1)])
        self.assertEqual(groups[0]["edges"][0]["jobs"], [12, 11])
        self.assertNotIn("hps", groups[0]["edges"][0]["difference"])
        self.assertFalse(update.comparisons(rows, {99}))

    def test_ambiguous_contexts_cannot_bridge_two_outfits(self):
        rows = [roles.Trial(i, i, "launch", {"dps": [float(i)] * 8}, (), 0, ctx)
                for ctx, ids in (((10, 4, None, 50), (1, 2)), ((11, 4, None, 50), (2, 3))) for i in ids]
        self.assertFalse(update.comparisons(rows, {1, 3}))

    def test_only_dps_can_compare_a_two_hand_main_with_an_empty_offhand(self):
        base = [{} for _ in roles.SLOTS]
        base[14] = {"id": 4, "enchant": 1}
        job = {"item": 5, "mob": 0, "pos": 14, "set": {"14": {"id": 5, "enchant": 1}}}
        native = {5: {"id": 5, "handType": 4}}
        self.assertEqual(roles.single_swap(job, base, native, "dps"), (1, None, None))
        self.assertIsNone(roles.single_swap(job, base, native, "healer"))
        base[15] = {"id": 7}
        self.assertIsNone(roles.single_swap(job, base, native, "dps"))

    def test_swing_reference_requires_the_weapon_enchant_and_active_healing_control(self):
        gear = [{} for _ in roles.SLOTS]
        gear[14] = {"id": 812, "enchant": 8212}
        applied = [{"slot": "main_hand", "id": "easybis_8212"}]
        row = {"profile": "DRUID-3-a", "request": {"gear": [i.get("id", 0) for i in gear], "enchants": applied},
               "nativeEquipment": gear, "weaponEnchant": {"native": 8212, "applied": applied, "issues": []},
               "issues": [], "healBySpell": {"healingTouch": 150.0}, "model": {"activeSpells": ["healingTouch"]},
               "samples": [150.0, 149.0], "controlPlus100Healing": {
                   "before": {"hps": 145.0, "healingPower": 25}, "after": {"hps": 150.0, "healingPower": 125}}}
        with patch.object(update, "load", return_value=row):
            self.assertIs(update.swing_reference(Path("."), "DRUID-3-a", gear, 2), row)
            row["request"]["enchants"] = []
            with self.assertRaisesRegex(ValueError, "Invalid Restoration reference"):
                update.swing_reference(Path("."), "DRUID-3-a", gear, 2)
            row["request"]["enchants"] = applied
            row["controlPlus100Healing"]["after"]["hps"] = 145.0
            with self.assertRaisesRegex(ValueError, "Inactive Restoration"):
                update.swing_reference(Path("."), "DRUID-3-a", gear, 2)

    def test_signed_inputs_require_matching_complete_audit_rows(self):
        j = {"id": 0, "profile": "MAGE-1-a", "kind": "launch", "pos": 4, "item": 19, "mob": 0, "set": {}}
        jobs = [j, {**j, "id": 1, "item": 20, "kind": "control"}, {**j, "id": 2, "item": 21, "kind": "control"}]
        p = {"revision": update.UPDATE_REVISION, "engineSha256": update.UPDATE_CLI, "nativeSha256": update.UPDATE_DB,
             "iterations": 2000, "jobs": jobs, "targets": [19], "direct": [19, 20]}
        p["signature"] = hashlib.sha256(update.encode(p)).hexdigest()
        selection = {"parentPlan": p["signature"], "targets": [19], "jobs": [0], "extraCompleted": [1]}
        selection["signature"] = update.signed_digest(selection)
        r = {"job": 0, "profile": j["profile"], "kind": "launch", "slotIndex": 4, "item": 19, "mob": 0,
             "appliedGearChanges": {}}
        other = {**r, "job": 1, "kind": "control", "item": 20}
        ev = {"plan": p["signature"], "engine": update.UPDATE_CLI, "iterations": 2000, "checkedJobs": 2, "rows": [r, other]}
        with patch.multiple(update, UPDATE_PLAN=p["signature"], UPDATE_SELECTION=selection["signature"]):
            self.assertEqual(update.verify_inputs(p, selection, ev), {0: r, 1: other})
            for value in (dict(ev, checkedJobs=1, rows=[r]), dict(ev, plan="different"),
                          dict(ev, checkedJobs=3, rows=[r, other, {**other, "job": 2, "item": 21}]),
                          dict(ev, rows=[other, {**r, "appliedGearChanges": {"4": {"id": 20}}}])):
                with self.assertRaises(ValueError):
                    update.verify_inputs(p, selection, value)
            with self.assertRaises(ValueError):
                update.verify_inputs(p, {**selection, "jobs": [0, 2]}, ev)
            tampered = deepcopy(p)
            tampered["jobs"][0]["mob"] = 2
            with self.assertRaises(ValueError):
                update.verify_inputs(tampered, selection, ev)

    def test_export_replays_signed_requests_and_pairs_a_hydrated_item_with_fresh_controls(self):
        profile = "MAGE-1-a"
        base = [{"id": 10}] + [{} for _ in roles.SLOTS[1:]]
        details = {"role": "dps", "petRequired": False, "healSpell": None, "survivalRanged": False,
                   "request": {"raid": {"parties": [{"players": [{"equipment": {"items": base}}]}]}}}
        jobs = [{"id": i, "profile": profile, "kind": kind, "pos": pos, "item": item, "mob": 0,
                 "issues": [], "set": {} if pos == -1 else {str(pos): {"id": item}}}
                for i, (kind, pos, item) in enumerate([("baseline", -1, 0), ("launch", 0, 11), ("control", 0, 12)])]
        records = {i: {"id": i, "type": 1, "scalingOptions": {"0": {"stats": {}}}} for i in (10, 11, 12)}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "db.json"
            db.write_bytes(update.encode({"items": [records[10], records[12]]}))
            db_sha = hashlib.sha256(db.read_bytes()).hexdigest()
            plan = {"revision": update.UPDATE_REVISION, "engineSha256": update.UPDATE_CLI, "nativeSha256": db_sha,
                    "iterations": 2000, "jobs": jobs, "direct": [11], "targets": [11], "unmatchedTargets": [],
                    "profiles": {profile: details}, "hydration": {"11": [records[11], []]}}
            plan["signature"] = hashlib.sha256(update.encode(plan)).hexdigest()
            plan_bytes = update.encode(plan)
            (root / "plan.json.gz").write_bytes(gzip.compress(plan_bytes))
            selection = {"parentPlan": plan["signature"], "targets": [11], "jobs": [0, 1], "extraCompleted": [2]}
            selection["signature"] = update.signed_digest(selection)
            (root / "selection.json").write_bytes(update.encode(selection))
            protocol = {"release": "test", "assets": {}, "scenario": {}, "duration": 120, "seed": 19841210}
            manifest = {**protocol, "nativeRevision": plan["revision"], "nativePlan": plan["signature"],
                        "signature": update.UPDATE_SWING, "selection": selection["signature"], "pilot": False, "targets": [11], "iterations": 2000,
                        "profiles": sorted(update.SWING_PROFILES), "cases": 0,
                        "planSha256": hashlib.sha256(plan_bytes).hexdigest()}
            (root / "manifest.json").write_bytes(update.encode(manifest))
            (root / "status.json").write_bytes(update.encode({"state": "complete", "total": 0, "complete": 0,
                                                             "skipped": 0, "references": 4}))
            rows = []
            checkpoints = root / "results" / profile
            checkpoints.mkdir(parents=True)
            for job, dps in zip(jobs, [100, 110, 108], strict=True):
                rows.append({"job": job["id"], "profile": profile, "kind": job["kind"], "slotIndex": job["pos"],
                             "item": job["item"], "mob": 0, "appliedGearChanges": job["set"],
                             "state": "measured", "requiresReview": False, "notes": []})
                metrics = {"dps": {"avg": dps, "allValues": [dps] * 2000}}
                native = {"error": "", "iterationsDone": 2000, "raidMetrics": {"parties": [{"players": [metrics]}]}}
                request = roles.request_for(plan, job, 2000)
                result = {"signature": plan["signature"], "job": job["id"], "profile": profile, "iterations": 2000,
                          "state": "measured", "issues": [], "native": native,
                          "requestSha256": hashlib.sha256(update.encode(request)).hexdigest()}
                (checkpoints / f"{job['id']}.json.gz").write_bytes(gzip.compress(update.encode(result)))
            audit = {"plan": plan["signature"], "engine": update.UPDATE_CLI, "iterations": 2000,
                     "checkedJobs": len(rows), "rows": rows}
            (root / "evidence.json.gz").write_bytes(gzip.compress(update.encode(audit)))
            with patch.multiple(update, UPDATE_PLAN=plan["signature"], UPDATE_DB=db_sha,
                                UPDATE_SELECTION=selection["signature"],
                                SWING_PROTOCOL=hashlib.sha256(update.encode(protocol)).hexdigest()):
                data = update.export(root, root, db)
            self.assertEqual((data["requiredJobs"], data["previouslyCompletedControls"], data["reviewedNativeJobs"]), (2, 1, 3))
            group, = data["profiles"][profile]["head"]
            self.assertEqual(group["items"], [10, 11, 12])
            self.assertEqual({(r["winner"], r["loser"], tuple(r["jobs"])) for r in group["edges"]},
                             {(11, 10, (1, 0)), (11, 12, (1, 2))})
            self.assertEqual(data["coverage"][profile]["acceptedTargets"], {11: 1})

    def test_selected_review_consults_only_existing_checkpoints_and_writes_nothing_when_one_is_missing(self):
        ids = [5, 6, 7]
        plan = {"jobs": [{"id": number, "profile": "MAGE-1-a"} for number in ids]}
        with tempfile.TemporaryDirectory() as tmp, patch.object(update, "selection_jobs", return_value=({5}, {6})), \
                patch.object(update, "load", side_effect=lambda path: plan if path.name == "plan.json.gz" else {}), \
                patch.object(update, "review") as review, patch.object(update, "verify_inputs") as verify:
            root = Path(tmp)
            results = root / "results" / "MAGE-1-a"
            results.mkdir(parents=True)
            for number in (5, 7):
                (results / f"{number}.json.gz").touch()
            with self.assertRaisesRegex(ValueError, "still missing"):
                update.review_selection(root)
            review.assert_not_called()
            self.assertFalse((results / "6.json.gz").exists())
            (results / "6.json.gz").touch()
            update.review_selection(root)
            self.assertEqual([job["id"] for job in review.call_args.args[1]["jobs"]], [5, 6])
            verify.assert_called_once()


if __name__ == "__main__":
    unittest.main()
