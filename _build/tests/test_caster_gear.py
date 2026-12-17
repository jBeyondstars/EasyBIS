"""The pre-raid healer weapons have real sources and rank through the equipped weapon style."""
import json
import sys
import unittest
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BUILD), str(BUILD / "tests")]

import caster_gear
import fdb
import ladders
import luaout
import phases
from test_addon import Game, lupa


class CasterGearTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fdb.load(BUILD / "cache" / "ForeverDB")

    def test_healer_weapon_objectives_respect_phase_filters_and_class_proficiency(self):
        for cls, spec in (("DRUID", 3), ("PALADIN", 1), ("PRIEST", 1), ("PRIEST", 2), ("SHAMAN", 3)):
            slots = {}
            for slot in ("main", "off"):
                full = ladders.full_ladder(self.db, cls, spec, "pve", slot)
                slots[slot] = ladders.kept_ladder(slot, full)
                self.assertEqual(full.healing_roles, slots[slot].healing_roles)
            throughput = slots["main"].healing_roles["throughput"]
            regen_main = slots["main"].healing_roles["regen"]
            regen_off = slots["off"].healing_roles["regen"]
            all_ids = luaout.shown_ids({cls: {spec: {"pve": slots}}})
            for flt in ladders.FILTERS:
                side, unsourced, seen, phase, pvp, _ = flt
                if phase not in (0, 1):
                    continue
                staff, weapon, off = (next(e for e in choices if e.passes(flt))
                                      for choices in (throughput, regen_main, regen_off))
                self.assertTrue(staff.two_hand and staff.mighty_healing)
                self.assertFalse(weapon.two_hand or weapon.mighty_healing)
                self.assertIn(self.db.gear[off.item_id]["inv"], (ladders.INV_SHIELD, ladders.INV_HELD))
                self.assertTrue({row.shown(side) for row in (staff, weapon, off)} <= all_ids)
                self.assertFalse(weapon.limit and weapon.limit == off.limit)
                self.assertEqual((staff.stored, weapon.stored, off.stored), (0, 0, 0))
                if cls == "PRIEST":
                    self.assertEqual(off.shown(side), 19312)
                if not pvp and not unsourced:
                    regen_weapon = 278551 if cls == "PRIEST" and phase == 1 else 22315
                    self.assertEqual(weapon.shown(side), regen_weapon)
                    if cls != "PRIEST":
                        self.assertEqual(off.shown(side), 18536)
                    # The December 11 inventory includes a Forever observation of Gallowsbough.
                    best = 812 if phase == 0 else 278664
                    self.assertEqual(staff.shown(side), 18717 if cls == "PALADIN" else best)
        self.assertEqual(phases.item_phase(self.db.items[18608]), phases.raid_phase("mc"))
        self.assertEqual(phases.item_phase(self.db.items[18609]), phases.raid_phase("mc"))
        self.assertFalse(hasattr(ladders.full_ladder(self.db, "PRIEST", 2, "pvp", "main"), "healing_roles"))

    def test_lei_and_millis_lexicon_have_different_visibility_only_on_priest_healing_lists(self):
        for spec in (1, 2):
            full = ladders.full_ladder(self.db, "PRIEST", spec, "pve", "off")
            for flt in ladders.FILTERS:
                if flt[3] not in (0, 1):
                    continue
                with self.subTest(spec=spec, flt=flt):
                    visible = [e.shown(flt[0]) for e in ladders.visible(full, flt)]
                    self.assertIn(19312, visible)
                    self.assertNotIn(18536, visible)
        # Other healers retain their regen partner. Shadow and the priests' PvP lists
        # still apply the normal PvP reward filter to the Alterac Valley reputation item.
        for cls, spec, mode in (("DRUID", 3, "pve"), ("PALADIN", 1, "pve"), ("SHAMAN", 3, "pve"),
                                ("PRIEST", 3, "pve"), ("PRIEST", 1, "pvp"), ("PRIEST", 2, "pvp")):
            full = ladders.full_ladder(self.db, cls, spec, mode, "off")
            for phase in (0, 1):
                for side in "ah":
                    for rewards in (False, True):
                        flt = (side, False, False, phase, rewards, None)
                        rows = [e.shown(side) for e in ladders.visible(full, flt)]
                        with self.subTest(cls=cls, spec=spec, mode=mode, flt=flt):
                            self.assertEqual(19312 in rows, rewards)
                            self.assertIn(18536, rows)
                            if cls != "PRIEST":
                                first = next(e for e in full.healing_roles["regen"] if e.passes(flt))
                                self.assertEqual(first.shown(side), 18536)

    def test_healing_regen_weights_and_throughput_have_distinct_units(self):
        spirit, mp5 = {41: 20, 6: 7}, {41: 20, 43: 2}
        key = ladders._healing_role_key
        holy = self.db.classes["PRIEST"]["specs"][2]["weights"]["raid"]
        shaman = self.db.classes["SHAMAN"]["specs"][3]["weights"]["raid"]
        self.assertGreater(key(spirit, {}, holy, "regen"), key(mp5, {}, holy, "regen"))
        self.assertLess(key(spirit, {}, shaman, "regen"), key(mp5, {}, shaman, "regen"))
        self.assertEqual(key(mp5, {6: 5, 5: 6}, shaman, "regen"), (5, 20, 6))
        self.assertEqual(key(mp5, {41: 100}, shaman, "throughput"), (120, 0, 0))
        self.assertIsNone(key({4: 20, 6: 8}, {}, shaman, "regen"))

    def test_eligibility_and_permanent_stats(self):
        caster_gear.include(self.db)
        self.assertEqual(self.db.gear[12930]["stats"], {45: 15})
        for cls, data in self.db.classes.items():
            for spec in data["specs"].values():
                pools = spec.get("pools", {})
                for pool in pools.values():
                    for item in caster_gear.ITEMS:
                        self.assertLessEqual(sum(i == item for i, _ in pool), 1)
                if spec["role"] != "Healer" and spec["role"] != "Caster DPS" and spec["slug"] != "shockadin":
                    self.assertNotIn(13968, [i for i, _ in pools.get("trinket", ())])
                if cls in {"MAGE", "WARLOCK"}:
                    self.assertNotIn(22315, [i for i, _ in pools.get("mh", ())])

    def test_edward_forever_tooltip_and_shockadin_comparisons(self):
        mace = self.db.gear[2243]
        self.assertEqual((mace["kind"], mace["inv"], mace["req"], mace["stats"]),
                         ("2.4", 13, 57, {45: 90, 5: 13, 6: 10}))
        self.assertEqual(self.db.items[2243]["groups"], frozenset("w"))
        proof = json.loads((BUILD / "corrections/edward_shockadin.json").read_text(encoding="utf-8"))
        for side in "ah":
            runs = proof["comparisons"][side]
            best = max(runs["pairs"], key=lambda pair: pair["dps"])
            self.assertEqual(best["off"], caster_gear.EDWARD_PAIRS["PALADIN", 4][1])
            self.assertGreater(best["focusProcsPerFight"], 0)
            self.assertLess(best["deltaDps"] + 2 * best["pairedSE"], 0)

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_edward_pre_raid_pairs_in_actual_lists(self):
        for cls, spec in [*caster_gear.EDWARD_PAIRS, *((cls, spec) for cls in ("MAGE", "WARLOCK")
                                                      for spec in (1, 2, 3))]:
            for faction, locale in (("Alliance", "enUS"), ("Horde", "frFR")):
                game = Game(cls=cls, spec=(cls, spec), faction=faction, locale=locale)
                ns = game.ns
                ns.SetAlternatives(ns, 3)
                partner = caster_gear.EDWARD_PAIRS.get((cls, spec), (None, None))[1]
                for phase in (0, 1):
                    ns.SetPhase(ns, phase)
                    for seen in (False, True):
                        ns.SetOption(ns, "seenOnly", seen)
                        state = game.lua.table_from({"class": cls, "spec": spec, "slot": "main", "list": "pve"})
                        with self.subTest(cls=cls, phase=phase, seen=seen, faction=faction):
                            def rows(with_alts):
                                return [r for r in ns.Rows.Items(state, with_alts)[0].values() if r.kind == "item"]
                            visible = rows(True)
                            matches = [r for r in visible if r.id == 2243]
                            self.assertEqual(len(matches), int(partner is not None))
                            if not partner:
                                continue
                            row = matches[0]
                            self.assertIn(ns.Items.Name(partner), row.why)
                            self.assertIn("90", row.why)
                            if row.choiceLabel:
                                self.assertEqual(row.choiceLabel, ns.L.PRE_RAID_PAIR)
                                self.assertFalse(row.bis or row.tie or row.gap or row.ratio)
                                self.assertNotIn(2243, [r.id for r in rows(False)])
                            hit = next(h for h in ns.Index.ForItem(2243).values()
                                       if h["class"] == cls and h.spec == spec and h.list == "pve")
                            self.assertFalse(hit.beyondAltLimit)
                            if row.choiceLabel:
                                self.assertTrue(hit.accessibleOnly)
                                self.assertIsNone(hit.position)
                            state.slot = "off"
                            self.assertEqual(sum(r.id == partner for r in rows(True)), 1)
                    state.slot, state.list = "main", "pvp"
                    self.assertFalse(any(row.choiceLabel == ns.L.PRE_RAID_PAIR for row in rows(True)))

                ns.SetPhase(ns, 0)
                aoe = ns.Rows.AoeList(cls, spec).main
                matches = [(rank, sample.partner) for rank, sample in aoe.items()
                           if isinstance(rank, int) and sample[1] == 2243]
                self.assertEqual([off for _, off in matches], [22329 if cls == "DRUID" else 18316] if partner else [])
                if matches:
                    self.assertIn("90", ns.Notes.For(2243, cls, spec, "aoe", "main"))

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_edward_pair_stays_beside_the_outfits(self):
        """The Phase 1 lists open on an outfit with other weapons: the pre-raid pair is still an option."""
        chosen = set()
        for (cls, spec), (_, partner) in caster_gear.EDWARD_PAIRS.items():
            for faction in ("Alliance", "Horde"):
                game = Game(cls=cls, spec=(cls, spec), faction=faction, outfits=True)
                ns = game.ns
                ns.SetPhase(ns, 1)
                for rewards in (False, True):
                    ns.SetPvPRewards(ns, "pve", rewards)
                    with self.subTest(cls=cls, faction=faction, rewards=rewards):
                        chosen.add(ns.Ladders.For(cls, spec, "pve").tierChoice)
                        for slot, item in (("main", 2243), ("off", partner)):
                            state = game.lua.table_from({"class": cls, "spec": spec, "slot": slot, "list": "pve"})
                            rows = [r for r in ns.Rows.Items(state, True)[0].values() if r.kind == "item"]
                            self.assertEqual([r.id for r in rows].count(item), 1)
                        self.assertTrue(any(h["class"] == cls and h.spec == spec and h.list == "pve"
                                            for h in ns.Index.ForItem(2243).values()))
        self.assertIn("plain", chosen)

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_edward_shockadin_tooltip_toggle_and_pair_filters(self):
        game = Game(cls="PALADIN", spec=("PALADIN", 4), locale="frFR")
        ns = game.ns
        ns.SetPhase(ns, 1)
        ns.SetOption(ns, "onlyMyClass", True)
        ns.SetOption(ns, "altTooltipRanks", True)
        ns.SetOption(ns, "alternatives", True)
        self.assertIn(ns.L.PRE_RAID_PAIR, str(game.lines(2243)))
        ns.SetOption(ns, "alternatives", False)
        self.assertNotIn(ns.L.PRE_RAID_PAIR, str(game.lines(2243)))
        data = ns.Ladders.Decode("PALADIN")
        data.contexts[4]["pve"]["main"]["accessiblePair"][2].flags = ""
        flt = game.lua.table(side="a", phase=1, rankCap=6, pvpRewards=False, seenOnly=True)
        result = ns.Ladders.Compute(data, 4, "pve", flt)
        self.assertIsNone(result.main.accessiblePair)
        self.assertIsNone(result.off.accessiblePair)

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_drakkisath_quest_rewards_show_the_selected_factions_quest(self):
        for faction, quest in (("Alliance", "General Drakkisath's Demise"), ("Horde", "For The Horde!")):
            game = Game(faction=faction)
            for item in (13968, 13966):
                with self.subTest(faction=faction, item=item):
                    self.assertEqual(game.ns.Sources.Describe(item).detail, quest)

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_both_factions_see_the_correct_healer_weapon_set(self):
        game = Game()
        for cls, spec in (("DRUID", 3), ("PALADIN", 1), ("PRIEST", 1), ("PRIEST", 2), ("SHAMAN", 3)):
            data = game.ns.Ladders.Decode(cls)
            for side in "ah":
                with self.subTest(cls=cls, spec=spec, side=side):
                    selected = game.ns.Ladders.Compute(data, spec, "pve", game.lua.table(
                        side=side, phase=0, pvpRewards=False, rankCap=6, alternatives=2))
                    # The pre-raid two-handed healing enchant wins the complete set comparison.
                    self.assertTrue(selected.main.healingEnchant)
                    self.assertTrue(selected.twoHand)
                    self.assertEqual(len(selected.off.best), 0)
                    self.assertEqual(selected.off.other[1].id, 19312 if cls == "PRIEST" else 22319)
                    self.assertEqual(selected.main.other[1 if cls == "PALADIN" else 2].id, 22315)


if __name__ == "__main__":
    unittest.main()
