import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BUILD))
from raid_sim_items import DECEMBER_11_REVISION, VERIFIED_REVISION, simulation_item


class RaidSimulationItems(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        snapshot = json.loads((BUILD / "corrections/raid_launch.json").read_text(encoding="utf-8"))
        cls.items = snapshot["items"]
        cls.launch_date = snapshot["asOf"]

    def item(self, item, native=None, revision=None):
        return simulation_item(item, native, self.items[str(item)], revision)

    def test_chopper_is_a_two_handed_axe_with_real_damage_and_hit(self):
        record, issues = self.item(278669)
        self.assertEqual(issues, [])
        self.assertEqual((record["weaponType"], record["handType"], record["weaponSpeed"]), (1, 4, 3.2))
        props = record["scalingOptions"]["0"]
        self.assertEqual((props["weaponDamageMin"], props["weaponDamageMax"]), (157, 236))
        self.assertEqual(props["stats"], {"1": 31, "3": 14, "2": 22, "17": 14})

    def test_conditional_ap_and_unmodelled_proc_stay_separate(self):
        record, issues = self.item(280206)
        props = record["scalingOptions"]["0"]
        self.assertNotIn("14", props["stats"])
        self.assertEqual(props["mobTypeStats"], [{"mobTypes": [8], "stats": {"14": 33, "15": 33}}])
        self.assertTrue(any("Holy damage proc" in issue for issue in issues))
        self.assertIn("Item set bonuses", self.item(18204)[1])

    def test_december_12_one_handed_weapon_skill_and_beast_bonus(self):
        for item, skill in ((278222, 3), (278447, 5)):
            with self.subTest(item=item):
                record, issues = self.item(item)
                self.assertEqual(issues, [])
                props = record["scalingOptions"]["0"]
                self.assertEqual(props["weaponSkills"], [{"skill": skill, "value": 1}])
                if item == 278222:
                    self.assertEqual(props["stats"]["14"], 18)
                    self.assertEqual(props["mobTypeStats"], [{"mobTypes": [1], "stats": {"14": 15, "15": 15}}])
                self.assertEqual(self.item(item, record, DECEMBER_11_REVISION)[1], [])
                del props["weaponSkills"]
                self.assertIn("Built-in simulator item differs from the raid tooltip",
                              self.item(item, record, DECEMBER_11_REVISION)[1])

    def test_native_mismatch_and_unreviewed_capture_block_promotion(self):
        source, issues = self.item(272403)
        self.assertFalse(issues)
        source["scalingOptions"]["0"]["stats"]["1"] = 2
        native, issues = self.item(272403, source)
        self.assertEqual(native, source)
        self.assertTrue(issues)
        row = dict(self.items["278669"])
        del row["simulation"]
        self.assertTrue(simulation_item(278669, None, row)[1])

    def test_snapshot_coverage_and_wand_school(self):
        for item, row in self.items.items():
            if "gear" not in row:
                continue
            with self.subTest(item=item):
                record, issues = self.item(item)
                self.assertGreater(record["scalingOptions"]["0"]["ilvl"], 0)
                self.assertFalse(any("Unmapped" in issue for issue in issues))
        self.assertEqual(self.item(278305)[0]["spellSchool"], 4)
        self.assertEqual(self.item(279511)[0]["scalingOptions"]["0"]["stats"]["28"], 110)
        self.assertEqual(self.item(278226)[0]["spellSchool"], 6)
        self.assertEqual(self.item(278614)[0]["scalingOptions"]["0"]["mobTypeStats"],
                         [{"mobTypes": [5], "stats": {"14": 21, "15": 21}}])
        self.assertTrue(self.item(278217)[1], "the cleave proc has no validated measurement")

    def test_native_precision_preserves_endpoint_speed_and_dps_checks(self):
        item = 278669
        native, _ = self.item(item)
        props = native["scalingOptions"]["0"]
        props.update(unroundedDps=61.543453, randPropPoints=47)
        native.update(sources=[{"drop": {"zoneId": 16871}}], gemSockets=[1])
        record, issues = self.item(item, native, VERIFIED_REVISION)
        self.assertEqual(issues, [])
        self.assertEqual(record["scalingOptions"]["0"], props)
        self.assertNotIn("sources", record)
        self.assertNotIn("gemSockets", record)
        self.assertTrue(self.item(item, native, "07648faf")[1])
        for field in ("weaponDamageMin", "weaponDamageMax", "unroundedDps", "weaponSpeed"):
            altered = deepcopy(native)
            target = altered if field == "weaponSpeed" else altered["scalingOptions"]["0"]
            target[field] += 1
            with self.subTest(field=field):
                self.assertIn("Built-in simulator item differs from the raid tooltip",
                              self.item(item, altered, VERIFIED_REVISION)[1])

    def test_only_audited_registrations_and_their_set_can_clear_an_effect(self):
        shard, _ = self.item(17064)
        shard.update(setId=241, itemEffects=[{"buffId": 1305426}])
        self.assertEqual(self.item(17064, shard, VERIFIED_REVISION)[1], [])
        self.assertEqual(len(self.item(17064, shard, "future-revision")[1]), 2)
        shard["itemEffects"][0]["buffId"] += 1
        self.assertEqual(self.item(17064, shard, VERIFIED_REVISION)[1], ["Dragonkin kill mana return"])
        shard.pop("setId")
        self.assertIn("Item set bonuses", self.item(17064, shard, VERIFIED_REVISION)[1])
        matron, _ = self.item(278551)
        matron["itemEffects"] = [{"buffId": 1305718}]
        self.assertIn("Summoned whelpling", self.item(278551, matron, VERIFIED_REVISION)[1])

    def test_unverified_proc_rates_and_incomplete_set_are_kept_separate(self):
        claw, _ = self.item(18203)
        claw.update(setId=261, itemEffects=[{"buffId": 22640}], procRate={"status": 5})
        record, issues = self.item(18203, claw, VERIFIED_REVISION)
        self.assertEqual(record["setId"], 261)
        self.assertNotIn("procRate", record)
        self.assertTrue(any("four-piece" in reason for reason in issues))
        self.assertTrue(any("Vanilla" in reason for reason in issues))
        self.assertNotIn("Attack speed proc", issues)

    def test_area_and_feral_conditions_require_native_item_data(self):
        boot, _ = self.item(278656)
        props = boot["scalingOptions"]["0"]
        props["areaStats"] = [{"areaType": 3, "stats": {"4": 21, "5": 21}}]
        self.assertEqual(self.item(278656, boot, VERIFIED_REVISION)[1], [])
        props["areaStats"][0]["areaType"] = 2
        self.assertIn("Snowy area spell power", self.item(278656, boot, VERIFIED_REVISION)[1])
        staff, _ = self.item(278477)
        staff["pseudoStats"] = [0] * 37 + [1]
        self.assertEqual(self.item(278477, staff, VERIFIED_REVISION)[1], [])
        staff["pseudoStats"][37] = 0
        self.assertIn("Feral Combat skill", self.item(278477, staff, VERIFIED_REVISION)[1])

    def test_pinned_database_matches_the_156_item_audit(self):
        path = BUILD / "cache" / ("wowsims-" + VERIFIED_REVISION[:8]) / "db.json"
        if not path.exists():
            self.skipTest("download the pinned WoWSims database to check its records")
        native = {i["id"]: i for i in json.loads(path.read_bytes())["items"]}
        audited = {int(i): self.item(i, native[int(i)], VERIFIED_REVISION)[1]
                   for i, row in self.items.items() if "gear" in row
                   and row.get("asOf", self.launch_date) == self.launch_date}
        self.assertEqual(len(audited), 156)
        partial = {17067, 17068, 17075, 18202, 18203, 18204, 18205, 228162, 228166, 278202, 278203,
                   278211, 278216, 278218, 278219, 278229, 278236, 278259, 278304, 278419, 278436,
                   278456, 278480, 278503, 278545, 278551, 278611, 278668, 278938, 278963, 280206, 280213}
        self.assertEqual({i for i, reasons in audited.items() if reasons}, partial)

    def test_hotfix_effects_require_the_expected_area_spell_and_revision(self):
        belt, _ = self.item(278268)
        area = {"areaType": 2, "stats": {"4": 18, "5": 6}}
        belt["scalingOptions"]["0"]["areaStats"] = [area]
        self.assertEqual(self.item(278268, belt, DECEMBER_11_REVISION)[1], [])
        self.assertIn("Mountainous healing and damage bonus", self.item(278268, belt, VERIFIED_REVISION)[1])
        area["stats"]["5"] = 18
        self.assertIn("Mountainous healing and damage bonus", self.item(278268, belt, DECEMBER_11_REVISION)[1])

        mask, _ = self.item(278929)
        mask["itemEffects"] = [{"buffId": 1298502}]
        self.assertEqual(self.item(278929, mask, DECEMBER_11_REVISION)[1], [])
        mask["itemEffects"][0]["buffId"] += 1
        self.assertIn("Reduced threat", self.item(278929, mask, DECEMBER_11_REVISION)[1])

    def test_december_11_database_matches_the_82_additional_items(self):
        path = BUILD / "cache" / ("wowsims-" + DECEMBER_11_REVISION[:8]) / "db.json"
        if not path.exists():
            self.skipTest("download the December 11 WoWSims database to check its records")
        native = {i["id"]: i for i in json.loads(path.read_bytes())["items"]}
        audited = {int(i): self.item(i, native[int(i)], DECEMBER_11_REVISION)[1]
                   for i, row in self.items.items() if "gear" in row and row.get("asOf") == "2026-12-11"}
        self.assertEqual(len(audited), 82)
        partial = {278217, 278224, 278237, 278239, 278250, 278258, 278278, 278316, 278461,
                   278504, 278614, 278661, 278930, 278936, 278939}
        self.assertEqual({i for i, reasons in audited.items() if reasons}, partial)
        self.assertTrue(any("Swift Judgement" in issue for issue in audited[278278]))
        for item in (278239, 278614):
            self.assertIn("Built-in simulator item differs from the raid tooltip", audited[item])
        self.assertEqual(self.item(278219, native[278219], DECEMBER_11_REVISION)[1],
                         ["Native proc rate is provisional (observed)"])


if __name__ == "__main__":
    unittest.main()
