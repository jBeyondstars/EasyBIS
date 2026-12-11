import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from test_addon import BUILD
import raid_wowsims_models as fork
from raid_sim_profiles import player


class NativeRequestTest(unittest.TestCase):
    def setUp(self):
        pieces = [{} for _ in range(17)]
        unit = {"equipment": {"items": pieces}, "bonusStats": {"stats": [3, 5, 7]}}
        self.request = {"raid": {"parties": [{"players": [unit]}]}, "encounter": {"targets": [{"mobType": 1}]}}
        self.plan = {"profiles": {"p": {"request": deepcopy(self.request)}}, "hydration": {}}
        for item in fork.model.WEAPON_MOBS:
            self.plan["hydration"][str(item)] = [{"id": item, "scalingOptions": {"0": {"stats": {"19": 3}}}}, []]
        self.enterContext(patch.object(fork.model, "correctable_grips", return_value=True))
        self.enterContext(patch.object(fork.model, "correctable_weapon", return_value=True))

    def use(self, req, rev, scenario="tooltip"):
        return fork.native_request(req, self.plan, "p", rev, scenario)

    def test_native_and_request_corrections_idempotently_preserve_other_bonuses_and_enchants(self):
        unit = player(self.request)
        unit["equipment"]["items"][6] = {"id": fork.model.GRIPS, "enchant": 30}
        # Track the same legacy overlay used in both hand slots and an independent unrelated row.
        for pos in (14, 15):
            unit["equipment"]["items"][pos] = {"id": 278668, "enchant": 100 + pos, "randomSuffix": pos}
        unit["database"] = {"items": [{"id": 123}]}
        raw = deepcopy(self.request)
        legacy = deepcopy(raw)
        fork.model.correct_request(legacy, self.plan)
        for input_request in (raw, legacy):
            saved = deepcopy(input_request)
            for rev, stamina, item in [(fork.ARCHIVE, 7, 278668), (fork.UPSTREAM, -13, 900278668)]:
                with self.subTest(rev=rev, already_corrected=input_request is legacy):
                    output = self.use(input_request, rev)
                    result = player(output)
                    gear = result["equipment"]["items"]
                    self.assertEqual(result["bonusStats"]["stats"][:3], [3, 5, stamina])
                    self.assertEqual(len(result["database"]["items"]), 1 if rev == fork.ARCHIVE else 2)
                    self.assertEqual(result["database"]["items"][0], {"id": 123})
                    for pos in (14, 15):
                        self.assertEqual(gear[pos], {"id": item, "enchant": 100 + pos, "randomSuffix": pos})
                    self.assertEqual(self.use(output, rev), output)
            self.assertEqual(input_request, saved)

    def test_ambiguous_stamina_and_unverified_inline_aliases_are_rejected(self):
        unit = player(self.request)
        unit["equipment"]["items"][6] = {"id": fork.model.GRIPS}
        unit["bonusStats"]["stats"][2] -= 2
        for rev in fork.ENGINES:
            with self.assertRaisesRegex(ValueError, "Ambiguous manual Stamina"):
                self.use(self.request, rev)
        unit["equipment"]["items"][6] = {}
        unit["equipment"]["items"][14] = {"id": 900278668}
        unit["database"] = {"items": [{"id": 900278668, "name": "unrelated"}]}
        for rev in fork.ENGINES:
            with self.assertRaisesRegex(ValueError, "Unknown creature-specific weapon overlay"):
                self.use(self.request, rev)

    def test_each_hammer_rate_preserves_signed_weapon_enchant_and_roll(self):
        weapon = {"id": fork.HAMMER, "enchant": 8212, "randomSuffix": 4}
        for rev in fork.ENGINES:
            for original_id in fork.HAMMER_IDS.values():
                player(self.request)["equipment"]["items"][14] = dict(weapon, id=original_id)
                for scenario, expected in fork.HAMMER_IDS.items():
                    result = self.use(self.request, rev, scenario)
                    self.assertEqual(player(result)["equipment"]["items"][14], dict(weapon, id=expected))
                self.assertEqual(player(self.request)["equipment"]["items"][14], dict(weapon, id=original_id))

    def test_unknown_revision_and_scenario_are_rejected(self):
        for rev, scenario in [("wrong", "tooltip"), (fork.ARCHIVE, "invented")]:
            with self.assertRaisesRegex(ValueError, "Unknown local"):
                self.use(self.request, rev, scenario)


class EffectAuditTest(unittest.TestCase):
    def test_every_equipped_and_estimated_item_is_counted_with_profiles(self):
        audit = json.loads((BUILD / "corrections/raid_effect_audit.json").read_bytes())
        items = audit["items"].values()
        held = [item for item in items if item["held"]]
        estimated = [item for item in items if item["estimated"]]
        self.assertEqual(audit["engine"], fork.ENGINES)
        self.assertEqual(len(estimated), audit["uniqueEstimated"])
        self.assertEqual(len(held), audit["uniqueEquipped"])
        self.assertEqual(sum(len(item["estimated"]) for item in estimated), audit["estimatedPositions"])
        self.assertTrue(all(set(map(tuple, item["estimated"])) <= set(map(tuple, item["held"])) for item in held))
