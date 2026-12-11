import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_sim_update as update
import raid_sim_selection as selection


class RaidSimulationUpdateTests(unittest.TestCase):
    def test_worker_resumes_the_same_job_and_pairs_with_its_own_mob_reference(self):
        baseline = dict(id=0, profile="p", kind="baseline", mob=0, pos=-1, item=0, issues=[], set={})
        typed = dict(baseline, id=1, mob=8)
        candidate = dict(typed, id=2, kind="launch", item=11, pos=0, set={"0": {"id": 11}})
        profile = dict(role="dps", petRequired=False, healSpell=None, survivalRanged=False)
        plan = dict(revision=update.REVISION, iterations=2, profiles={"p": profile},
                    jobs=[baseline, typed, candidate])
        plan["signature"] = hashlib.sha256(update.batch.encode(plan)).hexdigest()

        def result(_, plan, job, n):
            seq = [50.0 + job["id"] * 9] * n
            native = {"iterationsDone": n, "raidMetrics": {"parties": [{"players": [{"dps": {"allValues": seq}}]}]}}
            return dict(native=native, samples={"dps": seq})

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            update.batch.save(path / "plan.json.gz", plan)
            update.setup_worker(path)
            self.addCleanup(update.baseline.cache_clear)
            with patch.object(update.batch, "execute", side_effect=result) as engine:
                for stage, index in (("pilot", 0), ("results", 0), ("results", 1), ("results", 2), ("results", 2)):
                    self.assertEqual(update.simulate(stage, index), "measured")
                self.assertEqual(engine.call_count, 4)
            saved = update.checkpoint("results", candidate, 2)
            self.assertEqual(saved["metrics"]["dps"]["delta"], 9)
            invalid = dict(candidate, id=3)
            update.batch.save(update.batch.job_path(path, "results", invalid), saved)
            with self.assertRaisesRegex(ValueError, "Stale checkpoint"):
                update.checkpoint("results", invalid, 2)

    def test_invalid_signature_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            update.batch.save(path / "plan.json.gz", {"revision": update.REVISION, "signature": "other"})
            with self.assertRaisesRegex(ValueError, "signature"):
                update.load_plan(path)

    def test_selects_two_comparable_incumbents_and_keeps_reference_separate(self):
        controls = [dict(item=i, issues=[], artisanSlots=1) for i in range(1, 8)]
        controls[1]["issues"] = ["unknown effect"]
        controls[2]["blocked"] = "unique pair"
        controls[5]["artisanSlots"] = 2
        order = [1, 2, 3, 5, 6, 8, 4, 7]
        picked = selection.anchors([{"item": 8}], controls, order, {"id": 1})
        self.assertEqual([j["item"] for j in picked], [5, 4])
