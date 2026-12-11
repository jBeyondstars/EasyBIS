import unittest
from copy import deepcopy

from test_addon import BUILD
from raid_dps_item_model import GRIPS, WEAPON_MOBS, correct_request, correctable_grips, correctable_weapon
from raid_launch import read
from raid_sim_items import DECEMBER_11_REVISION, simulation_item
from raid_sim_profiles import player


class FocusedItemModelTest(unittest.TestCase):
    def setUp(self):
        import json
        path = BUILD / "cache/wowsims-9a96feab/db.json"
        if not path.is_file():
            self.skipTest("The pinned WoWSims database is unavailable")
        items = {i["id"]: i for i in json.loads(path.read_bytes())["items"]}
        self.plan = {"revision": DECEMBER_11_REVISION, "hydration": {}}
        for i in (GRIPS, *WEAPON_MOBS):
            self.plan["hydration"][str(i)] = simulation_item(i, items[i], read()["items"][str(i)], DECEMBER_11_REVISION)
            self.assertNotIn(900000000 + i, items)
        gear = [{} for _ in range(17)]
        self.request = {"raid": {"parties": [{"players": [{"equipment": {"items": gear}}]}]},
                        "encounter": {"targets": [{}]}}

    def test_only_the_tooltip_stamina_is_added_to_existing_gear_bonuses(self):
        unit = player(self.request)
        unit["equipment"]["items"][6] = {"id": GRIPS}
        unit["bonusStats"] = {"stats": [3, 5, 7]}
        self.assertTrue(correctable_grips(self.plan))
        correct_request(self.request, self.plan)
        self.assertEqual(unit["bonusStats"]["stats"][:3], [3, 5, -13])
        self.plan["hydration"][str(GRIPS)][0]["scalingOptions"]["0"]["stats"]["18"] = 20
        self.assertFalse(correctable_grips(self.plan))

    def test_beast_spell_damage_and_giant_attack_power_use_the_target_table(self):
        for item, mob, stats in ((278668, 1, {"5": 14}), (278614, 5, {"14": 21, "15": 21})):
            self.assertTrue(correctable_weapon(self.plan, item))
            req = deepcopy(self.request)
            unit = player(req)
            piece = unit["equipment"]["items"][14] = {"id": item, "enchant": 30}
            correct_request(req, self.plan)
            self.assertEqual(piece, {"id": item, "enchant": 30})
            req["encounter"]["targets"][0]["mobType"] = mob
            correct_request(req, self.plan)
            alias = unit["database"]["items"][0]
            self.assertEqual(piece, {"id": alias["id"], "enchant": 30})
            self.assertNotEqual(alias["id"], item)
            self.assertEqual(alias["scalingOptions"]["0"]["mobTypeStats"], [{"mobTypes": [mob], "stats": stats}])
            self.assertNotIn("mobTypeStats", self.plan["hydration"][str(item)][0]["scalingOptions"]["0"])
