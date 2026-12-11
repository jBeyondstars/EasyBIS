import copy
import tempfile
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_sim_campaign as batch
import raid_sim_profiles as profiles


class RaidSimulationTests(unittest.TestCase):
    def test_supplement_deduplicates_targets_and_preserves_equipment_and_parent(self):
        source = {"profiles": {"p": {}}, "signature": "primary", "hydration": {}, "jobs": []}
        base = dict(profile="p", id=0, kind="baseline", mob=0, pos=-1, item=0, issues=[], set={})
        item = dict(profile="p", id=1, kind="launch", mob=0, pos=15, item=17,
                    issues=["observed rate"], set={"15": {"id": 17}}, artisanSlots=2)
        source["jobs"] = [base, item, {**base, "id": 2, "mob": 8}, {**item, "id": 3, "mob": 8},
                          {**base, "id": 4, "mob": 2}]
        native = {17: {"mobTypes": [8, 2, 1], "scalingOptions": {"0": {"mobTypeStats": [{"mobTypes": [8]}]}}}}
        original = copy.deepcopy(source)
        plan = batch.supplement(source, native)
        self.assertEqual(source, original)
        self.assertEqual([(j["kind"], j["mob"]) for j in plan["jobs"]], [("baseline", 1), ("launch", 1), ("launch", 2)])
        self.assertEqual(plan["externalBaselines"]["p"]["2"]["id"], 4)
        self.assertEqual(plan["parentSignature"], source["signature"])
        for job in plan["jobs"][1:]:
            self.assertEqual([job[k] for k in ("set", "issues", "pos", "artisanSlots")],
                             [item[k] for k in ("set", "issues", "pos", "artisanSlots")])

    def test_supplement_pairs_saved_samples_without_resimulating_parent_baseline(self):
        from contextlib import redirect_stdout
        import io
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            root = Path(tmp)
            parent, work = root / "main", root / "supplement"
            meta = {"role": "dps", "petRequired": False, "healSpell": None, "survivalRanged": False,
                    "request": {"raid": {"parties": [{"players": [{"equipment": {"items": [{}]}}]}]},
                                "encounter": {"targets": [{}]}}}
            base = dict(id=19, profile="p", item=0, pos=-1, mob=2, kind="baseline", issues=[], set={})
            candidate = {**base, "id": 0, "pos": 0, "kind": "launch", "item": 17, "set": {"0": {"id": 17}}}
            origin = dict(signature="main", profiles={"p": meta}, jobs=[base], hydration={})
            plan = dict(signature="extra", parentSignature="main", parentDirectory=str(parent), profiles={"p": meta},
                        externalBaselines={"p": {"2": base}}, jobs=[candidate], iterations=2, hydration={})
            batch.save(parent / "plan.json.gz", origin)
            def native(seq):
                return {"iterationsDone": len(seq), "raidMetrics": {"parties": [{"players": [{"dps": {"allValues": seq}}]}]}}
            pilot = {"signature": "extra", "iterations": 8, "state": "measured"}
            batch.save(batch.job_path(work, "pilot", candidate), pilot)
            with patch.object(batch, "execute", return_value={"native": native([7, 9]), "samples": {"dps": [7, 9]}}) as engine:
                batch.run_supplement(work, plan, False, 0, 1, False)
                self.assertEqual(engine.call_count, 1)
            self.assertEqual(batch.read(batch.job_path(work, "results", candidate))["state"], "awaiting-reference")
            req = batch.request_for(origin, base, 2)
            batch.save(batch.job_path(parent, "results", base), {"signature": "main", "iterations": 2, "job": 19,
                       "profile": "p", "state": "measured", "native": native([5, 6]),
                       "requestSha256": batch.hashlib.sha256(batch.encode(req)).hexdigest()})
            with patch.object(batch, "execute", side_effect=AssertionError("Already simulated")):
                batch.run_supplement(work, plan, False, 0, None, False)
            proof = batch.read(batch.job_path(work, "results", candidate))
            self.assertEqual(proof["state"], "measured")
            self.assertEqual(proof["metrics"]["dps"]["delta"], 2.5)

    def test_pins_upstream_revision_and_accepts_a_clean_platform_build(self):
        prefix = ("cli: go1.27.3\n\tpath\tgithub.com/wowsims/forever/cmd/wowsimcli\n"
                  "\tbuild\t-tags=with_db\n\tbuild\tvcs.revision=" + batch.ENGINE_REV +
                  "\n\tbuild\tvcs.modified=")
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "wowsimcli"
            path.write_bytes(b"test fixture")
            with patch.object(batch.subprocess, "run", return_value=SimpleNamespace(stdout=prefix + "false\n")):
                self.assertEqual(batch.verify_engine(path), batch.digest(path))
            for output in (prefix + "true\n", prefix.replace(batch.ENGINE_REV, "old") + "false\n",
                           prefix.replace("with_db", "no_db") + "false\n"):
                with patch.object(batch.subprocess, "run", return_value=SimpleNamespace(stdout=output)):
                    with self.assertRaises(ValueError):
                        batch.verify_engine(path)

    def test_artisan_limit_and_two_handed_pairing(self):
        gear = [{} for _ in profiles.SLOTS]
        gear[2] = {"id": 11}
        gear[14:16] = [{"id": 13}, {"id": 14}]
        db = SimpleNamespace(items={11: {"limit": "ArtisansTier"}, 12: {"limit": "ArtisansTier"}},
                             gear={13: {"inv": 13}, 14: {"inv": 14}, 15: {"inv": 17}})
        self.assertIn("ArtisansTier", profiles.change_item(gear, 6, 12, db, "h", {})[1])
        self.assertIsNone(profiles.change_item(gear, 6, 12, db, "h", {}, 2)[1])
        trial, problem = profiles.change_item(gear, 14, 15, db, "h", {})
        self.assertFalse(problem)
        self.assertEqual(trial[15], {})
        self.assertEqual(gear[15], {"id": 14})
        self.assertIsNone(profiles.change_item(trial, 15, 14, db, "h", {"main": [13]})[1])

    def test_each_role_uses_its_own_samples_and_healing_spell(self):
        unit = {"dps": {"allValues": [300, 330]}, "dtps": {"allValues": [40, 45]},
                "threat": {"allValues": [450, 470]}, "hps": {"allValues": [20, 25]},
                "actions": [{"id": {"spellId": 25314}, "targets": [{"healing": 50}]}], "pets": []}
        out = {"iterationsDone": 2, "raidMetrics": {"parties": [{"players": [unit]}]}}
        meta = {"role": "tank", "petRequired": False, "healSpell": None, "survivalRanged": False}
        self.assertEqual(set(batch.check_result(out, meta, 2)), {"dtps", "threat"})
        meta.update(role="healer", healSpell=25314)
        self.assertEqual(batch.check_result(out, meta, 2), {"hps": [20, 25]})
        meta.update(healSpell=25297)
        with self.assertRaisesRegex(ValueError, "did not heal"):
            batch.check_result(out, meta, 2)
        unit["hps"]["allValues"] = [0, 0]
        with self.assertRaisesRegex(ValueError, "positive hps"):
            batch.check_result(out, meta, 2)

    def test_hydration_merges_request_database_and_applies_documented_mob(self):
        base = {"raid": {"parties": [{"players": [{"equipment": {"items": [{"id": 1}]},
                                                    "database": {"items": [{"id": 11}], "enchants": [1]}}]}]},
                "encounter": {"targets": [{}]}}
        plan = {"profiles": {"p": {"request": base}}, "hydration": {"2": [{"id": 2}, []]}}
        req = batch.request_for(plan, {"profile": "p", "set": {"0": {"id": 2}}, "mob": 4}, 12)
        self.assertEqual(profiles.player(req)["database"], {"items": [{"id": 11}, {"id": 2}], "enchants": [1]})
        self.assertEqual(profiles.player(base)["equipment"]["items"], [{"id": 1}])
        self.assertEqual(req["encounter"]["targets"][0]["mobType"], 4)
        self.assertEqual(req["simOptions"]["iterations"], 12)

    def test_evidence_records_delta_uncertainty_and_rejects_mismatched_samples(self):
        self.assertEqual(batch.comparisons({"dps": [2, 4]}, {"dps": [1, 3]})["dps"],
                         {"mean": 3, "delta": 1, "pairedSE": 0.0})
        with self.assertRaises(ValueError):
            batch.comparisons({"dps": [2, 4]}, {"dps": [1]})

    def test_every_spec_and_faction_has_a_real_role_profile(self):
        import zipfile
        presets = profiles.get_presets()
        self.assertEqual(len(presets), 30)
        with zipfile.ZipFile(profiles.ARCHIVE) as archive:
            for (cls, index), preset in presets.items():
                for side in "ah":
                    with self.subTest(cls=cls, index=index, side=side):
                        req, meta = profiles.make_profile(archive, cls, index, side, preset)
                        self.assertEqual(profiles.player(req)["race"], preset["races"][side])
                        self.assertEqual(req["encounter"]["targets"][0]["level"], 63)
                        if meta["role"] == "healer":
                            self.assertEqual(req["raid"]["tanks"][0], {"type": "Player", "index": 1})
                            self.assertEqual(len(req["raid"]["parties"][0]["players"]), 2)

    def test_checkpoint_roundtrip_atomic_and_recovery(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            path = work / "item.json.gz"
            original = {"nested": [{"id": 1}]}
            batch.save(path, original)
            changed = copy.deepcopy(original)
            changed["nested"][0]["id"] = 2
            batch.save(path, changed)
            self.assertEqual(batch.read(path), changed)
            with self.assertRaises(ValueError):
                batch.save(path, {"bad": float("nan")})
            self.assertEqual(batch.read(path), changed)


if __name__ == "__main__":
    unittest.main()
