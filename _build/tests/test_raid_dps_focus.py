import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import raid_dps_focus as focus
import raid_dps_focus_review as review
import raid_dps_focus_activity as activity


def named(number, flags="s", partner=None):
    return SimpleNamespace(id=number, entry=SimpleNamespace(flags=flags), suffix=None, option=False,
                           artisanLimit=False, pairedWith=None, partner=partner)


class FocusTest(unittest.TestCase):
    def test_paired_rings_have_one_order_but_active_trinkets_test_both(self):
        bag = {"best": {1: named(10), 2: named(20)}, "alts": {1: named(30), 2: named(40, "x")}}
        for key, count in (("finger", 3), ("trinket", 6)):
            combos = [tuple(p.id for p in pair) for pair in focus.variants(key, {key:bag}, None, "WARRIOR-2-a")]
            self.assertEqual(len(combos), count)
            self.assertIn((10,20), combos)
            self.assertEqual((20,10) in combos, key == "trinket")
            self.assertFalse(any(40 in pair for pair in combos))

    def test_fury_keeps_the_two_confirmed_ranged_controls(self):
        bag = {"best": {1:named(278260)}, "alts": {i:named(v) for i,v in enumerate((5, 6, 278666),1)}}
        choices = focus.variants("ranged", {"ranged":bag}, None, "WARRIOR-2-h")
        self.assertEqual([p.id for (p,) in choices], [278260,5,6,278666])

    def test_target_scenarios_include_conditional_stats_effects_families_and_areas(self):
        native = {13965:{"creatureFamilies":[10,11]}, 278614:{},
                  42:{"mobTypes":[8], "areaTypes":[7], "scalingOptions":{"0":{"areaStats":[{"areaType":3}],
                       "mobTypeStats":[{"mobTypes":[2]}]}}}}
        self.assertEqual(focus.conditions(13965,native), {("family",10),("family",11)})
        self.assertEqual(focus.conditions(278614,native), {("mob",5)})
        self.assertEqual(focus.conditions(42,native), {("mob",8),("mob",2),("area",7),("area",3)})

    def test_enchant_spell_and_recipe_spell_share_the_native_effect(self):
        self.assertEqual(focus.enchant_lookup([{"effectId":1900, "applySpellIds":[20034],
                            "spellId":20000, "itemId":16252}]),
                         {"i16252":{1900},"s20034":{1900},"s20000":{1900}})

    def test_request_corrections_never_modify_real_item_ids_in_the_signed_plan(self):
        gear = [{} for _ in focus.SLOTS]
        gear[14] = {"id":278668, "enchant":123}
        base = {"raid":{"parties":[{"players":[{"equipment":{"items":[{} for _ in gear]}}]}]},
                "encounter":{"targets":[{}]}}
        plan = {"profiles":{"a":{"request":base}}, "hydration":{}}
        def alias(request, plan):
            focus.player(request)["equipment"]["items"][14]["id"] = 900278668
        with patch.object(focus.correction, "correct_request", alias):
            first = focus.make_request(plan, "a", gear, ["mob", 1], 2000)
            second = focus.make_request(plan, "a", gear, ["mob", 1], 2000)
        self.assertEqual(focus.sha(first), focus.sha(second))
        self.assertEqual(gear[14], {"id":278668,"enchant":123})

    def test_a_conditional_winner_a_tie_or_an_incomplete_model_cannot_get_a_global_tag(self):
        resolved = {"status":"significant","winner":[10]}
        self.assertEqual(review.winners([resolved, resolved]), [10])
        self.assertIsNone(review.winners([resolved, {**resolved,"winner":[20]}]))
        for state in ("undecided","unavailable","incompleteModel"):
            self.assertIsNone(review.winners([resolved, {**resolved,"status":state}]))
        self.assertEqual(review.paired([4,8,2], [4,8,2], 4)["lower"], 0)

    def test_the_two_seed_extension_is_paired_only_with_its_own_finalists(self):
        class Fake:
            def __init__(self, data):
                self.data = data
                self.plan = {"cases":data}
            def trial(self, key):
                return self.data[key], {}, None
        initial = Fake({"a":[10,12,8],"b":[9,11,7],"c":[4,6,2]})
        extra = Fake({"a":[60,61,62,63],"b":[63,64,65,66]})
        group = dict(profile="WARRIOR-2-a",slot="legs",condition=["generic",0],positions=[8],
                     targets=[1], issues={}, sharedIssues={},
                     rows=[{"case":c,"items":[i]} for i,c in enumerate("abc",1)])
        out = review.decide_group(initial, group, 0, {}, extra)
        self.assertEqual(out["winner"], [2])
        self.assertEqual([(r["items"],r["iterations"]) for r in out["comparisons"]], [([1],7),([3],3)])
        self.assertEqual(out["status"], "significant")

    def test_a_partial_model_stays_partial_even_with_a_large_measured_delta(self):
        parent = SimpleNamespace(trial=lambda k:([8,10,9] if k=="a" else [5,7,6],{},None))
        group = dict(profile="DRUID-4-h",slot="feet",condition=["generic",0],positions=[9],targets=[10],
                     issues={"10":["unknown proc rate"]},sharedIssues={},
                     rows=[{"case":"a","items":[10]},{"case":"b","items":[20]}])
        out = review.decide_group(parent, group, 2, {10:{}}, None)
        self.assertEqual(out["status"], "incompleteModel")
        self.assertGreater(out["comparisons"][0]["lower"], 0)

    def test_white_swings_and_windfury_cannot_replace_the_warriors_primary_strike(self):
        def action(identity, damage, hits):
            return {"id":identity,"targets":[{"damage":damage,"hits":hits}]}
        unit = {"actions":[action({"otherId":"OtherActionAttack"},100,12),action({"spellId":10610},90,9)]}
        names = {10610:"Windfury Totem",23894:"Bloodthirst"}
        self.assertEqual(activity.scan(unit,"WARRIOR-2-a",names,8)["failed"], ["Bloodthirst"])
        # A WoWSims rank/tag can report its damage and hit events on a child action.
        unit["actions"].append(action({"spellId":23894,"tag":1},100,15))
        found = activity.scan(unit,"WARRIOR-2-a",names,8)
        self.assertEqual(found["failed"],[])
        self.assertAlmostEqual(found["whitePercent"],100*100/290)


if __name__ == "__main__":
    unittest.main()
