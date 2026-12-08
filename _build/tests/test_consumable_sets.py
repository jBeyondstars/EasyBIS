"""Compatible buffs in the level-60 catalogue, including overlapping elixir effects."""
import itertools
import sys
import unittest
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BUILD))

import consumable_lists as lists
import consumable_sets as sets
import consumable_stacking as stacking
import fdb
import phases


class SetTest(unittest.TestCase):
    def test_global_choice_with_overlapping_exclusions_and_effects(self):
        def candidate(item, groups, stats):
            return sets.Choice(item, frozenset(groups), tuple(stats.items()), 0)

        candidates = [
            candidate(1, ["armor", "health"], {"armor": 5, "hp": 5}),
            candidate(2, ["armor"], {"armor": 9}),
            candidate(3, ["health"], {"hp": 8}),
            candidate(4, [], {"armor": 2, "crit": 1}),
            candidate(5, [], {"crit": 1}),
            candidate(6, [], {"hp": 2}),
        ]
        for ordering in (candidates, list(reversed(candidates))):
            picked = sets.choose(ordering)
            self.assertIn(set(picked), ({2, 3, 4}, {2, 3, 5}))

    @classmethod
    def setUpClass(cls):
        cls.db = fdb.load(BUILD / "cache" / "ForeverDB")
        _, cls.records, cls.phases = lists._kept_readings(cls.db)
        cls.sets = {raid: sets.build(cls.db, raid) for raid in (False, True)}

    def read(self, token, spec, mode, phase, raid):
        return next(slots for s, m, p, slots in reversed(self.sets[raid][token])
                    if (s, m) == (spec, mode) and p <= phase)

    def test_every_set_is_eligible_and_compatible(self):
        for cls, definition in self.db.classes.items():
            for spec, mode, phase, raid in itertools.product(definition["specs"], lists.MODES, phases.PHASES, self.sets):
                with self.subTest(cls=cls, spec=spec, mode=mode, phase=phase, raid=raid):
                    slots = self.read(cls, spec, mode, phase, raid)
                    used = set()
                    for slot in slots:
                        groups = stacking.groups(slot[0], self.records[slot[0]])
                        self.assertIsNotNone(groups)
                        self.assertFalse(groups & used)
                        used.update(groups)
                        for item in slot:
                            record = self.records[item]
                            self.assertTrue(lists._usable(record, mode, cls))
                            self.assertLessEqual(self.phases[item], phase)
                            self.assertEqual(groups, stacking.groups(item, record))
                            self.assertFalse(record.get("unread"))
                        if isinstance(slot, lists.HealingOils):
                            self.assertEqual(groups, {"weapon"})
                        elif isinstance(slot, sets.BlastedLandsChoice):
                            self.assertEqual(groups, {"blasted-lands"})
                        elif len(slot) > 1:
                            self.assertEqual([lists._edge(self.records[item]) for item in slot], ["sharp", "blunt"])
                    self.assertIn("flask", used)
                    self.assertIn("well-fed", used)

    def test_holy_priest_selects_one_oil_and_one_quest_buff(self):
        for raid, mode, phase in itertools.product(self.sets, lists.MODES, phases.PHASES):
            with self.subTest(raid=raid, mode=mode, phase=phase):
                slots = self.read("PRIEST", 2, mode, phase, raid)
                expected_oil = (20749, 20748) if phase == phases.LATER else (20750, 20747)
                expected_reward = (8423, 8424) if mode == "pve" else (8411, 8423)
                self.assertEqual([s for s in slots if isinstance(s, lists.HealingOils)], [expected_oil])
                self.assertEqual([s for s in slots if isinstance(s, sets.BlastedLandsChoice)], [expected_reward])
                for spec in (1, 3):
                    self.assertFalse(any(isinstance(s, (lists.HealingOils, sets.BlastedLandsChoice))
                                         for s in self.read("PRIEST", spec, mode, phase, raid)))

    def test_priest_healing_and_shadow_builds_in_both_buff_contexts(self):
        for raid, mode, phase in itertools.product(self.sets, lists.MODES, phases.PHASES):
            for spec in (1, 2):
                picks = {slot[0] for slot in self.read("PRIEST", spec, mode, phase, raid)}
                self.assertLessEqual({13511, 250333, 250341, 249870}, picks)
                self.assertTrue({13512, 13454, 250937, 10306, 10307}.isdisjoint(picks))
                if raid:
                    self.assertTrue({9179, 250354, 10308, 12458}.isdisjoint(picks))
                else:
                    self.assertIn(12458, picks)
            shadow = {slot[0] for slot in self.read("PRIEST", 3, mode, phase, raid)}
            self.assertLessEqual({13512, 9264, 13454}, shadow)

    def test_only_the_documented_single_target_profiles_prefer_shadow_oil(self):
        for spec in (3, 4):
            for phase in phases.PHASES:
                self.assertIn((3824,), self.read("PALADIN", spec, "pve", phase, False))
                self.assertNotIn((3824,), self.read("PALADIN", spec, "pvp", phase, False))

    def test_staff_scrolls_and_warlock_stones_stack_with_the_weapon_oil(self):
        for spec, scroll in ((1, 277502), (2, 277500), (3, 277501)):
            picks = set(self.read("MAGE", spec, "pve", 0, True))
            self.assertLessEqual({(20750,), (277493,), (scroll,)}, picks)
            self.assertIn("Requires a staff", lists.effect(self.records[scroll]))
        for spec in (1, 2, 3):
            picks = set(self.read("WARLOCK", spec, "pve", 0, True))
            self.assertIn((20750,), picks)
            self.assertEqual(len(picks & {(13603,), (13701,)}), 1)

    def test_rogue_poisons_for_single_target_raid(self):
        for spec, phase, raid in itertools.product((1, 2, 3), phases.PHASES, self.sets):
            self.assertLessEqual({(8928,), (8985,)}, set(self.read("ROGUE", spec, "pve", phase, raid)))
            self.assertTrue({(8928,), (8985,)}.isdisjoint(self.read("ROGUE", spec, "pvp", phase, raid)))
        self.assertIn("Main hand", lists.effect(self.records[8928]))
        self.assertIn("Off hand", lists.effect(self.records[8985]))

    def test_ranged_survival_flasks_and_ranged_buffs(self):
        shelves = lists.build(self.db)["HUNTER"][4]["pve"]
        zone_flasks = dict(shelves["flask"].unranked)
        for item in (274273, 274274, 274276):  # hit, crit and haste in Hyjal
            self.assertIn(item, zone_flasks)
        self.assertNotIn(274275, zone_flasks)  # less dodge/parry affects melee
        self.assertIn(13510, zone_flasks)  # defensive alternative
        for phase, raid in itertools.product(phases.PHASES, self.sets):
            picks = {slot[0] for slot in self.read("HUNTER", 4, "pve", phase, raid)}
            self.assertLessEqual({13511, 13452, 250341, 12460, 8412}, picks)
            self.assertTrue({13510, 250350, 12451}.isdisjoint(picks))
            self.assertEqual(12458 in picks, not raid)  # Arcane Intellect covers Juju Guile
            self.assertIn((13510,), self.read("HUNTER", 4, "pvp", phase, raid))

    def test_kreegs_cost_and_exclusion_with_rum(self):
        record = self.records[18284]
        self.assertEqual(stacking.groups(18284, record), stacking.groups(21151, self.records[21151]))
        self.assertEqual(lists.score(record, {5: 1, 6: 1}, "Healer"), 20)
        self.assertEqual(self.phases[18284], phases.PRE_RAID)

    def test_ranged_hunters_have_additive_defenses_at_the_end_of_the_pve_set(self):
        for spec, phase, raid in itertools.product((1, 4), phases.PHASES, self.sets):
            with self.subTest(spec=spec, phase=phase, raid=raid):
                slots = self.read("HUNTER", spec, "pve", phase, raid)
                expected = [250329, 21151] if raid else [250329, 21151, 13453]
                optional = [slot.item for slot in slots if isinstance(slot, sets.DefensiveBuff)]
                self.assertEqual(optional, expected)
                self.assertEqual(list(slots[-len(expected):]), [sets.DefensiveBuff(item) for item in expected])
                active = {slot[0] for slot in slots if not isinstance(slot, sets.DefensiveBuff)}
                self.assertTrue(active.isdisjoint(optional))
                oil = 20748 if phase == phases.LATER else 20747
                food = 13932 if spec == 1 else 250069
                expected_active = {13511, 13452, 250341, 12460, 8412, oil, food}
                if not raid:
                    expected_active.add(12458)
                self.assertEqual(active, expected_active)
                pvp = self.read("HUNTER", spec, "pvp", phase, raid)
                self.assertFalse(any(isinstance(slot, sets.DefensiveBuff) for slot in pvp))
                self.assertLessEqual({(13510,), (250329,), (21151,)}, set(pvp))
                self.assertEqual((13453,) in pvp, not raid)
        for cls, rows in self.sets[False].items():
            for spec, mode, phase, slots in rows:
                if cls != "HUNTER" or spec not in (1, 4):
                    self.assertFalse(any(isinstance(slot, sets.DefensiveBuff) for slot in slots))

    def test_optional_defenses_respect_active_groups_shared_stats_and_availability(self):
        # A useful Strength elixir, health elixir and alcohol each block their competitor.
        self.assertEqual(sets._hunter_defenses((250350, 250334, 18284), self.records, self.phases, 0, False), ())
        # If a useful mixed elixir already supplies the full Stamina, Brute Force adds nothing.
        records = dict(self.records)
        records[250341] = {**records[250341], "stats": {**records[250341]["stats"], "7": 25}}
        del records[21151]
        item_phases = {**self.phases, 250329: 9}
        self.assertEqual(sets._hunter_defenses((250341,), records, item_phases, 0, False), ())
        self.assertEqual(sets._hunter_defenses((250341,), records, item_phases, 9, False),
                         (sets.DefensiveBuff(250329),))


if __name__ == "__main__":
    unittest.main()
