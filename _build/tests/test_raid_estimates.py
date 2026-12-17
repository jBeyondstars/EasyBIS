"""Provisional raid rankings in the real lists, planner and item tooltips."""
from dataclasses import replace
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

BUILD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BUILD), str(BUILD / "tests")]

import fdb
import hunter_bm
import ladders
import luaout
import raid_dps_outfits
import raid_estimates
import raid_measured
import simulated
import test_addon

CHOPPER = 278669


class RaidEstimateRankingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fdb.load(BUILD / "cache/ForeverDB")

    def test_weapon_base_damage_is_not_multiplied_by_the_stat_budget(self):
        controls = [(10, 410), (20, 420), (30, 430), (40, 440), (50, 900)]
        self.assertEqual(raid_estimates._weapon_score(60, controls), 460)
        self.assertEqual(raid_estimates._weapon_score(60, [(20, 420)] * 3), 420)

    def test_bonus_armor_counts_once_even_on_jewelry(self):
        for item, total in ((278207, 938), (279511, 154), (18813, 50)):
            self.assertEqual(ladders.score(self.db, item, {"armor": 1}, "WARRIOR"), total)
            self.assertEqual(ladders.score(self.db, item, {"armor": 1, 50: 1}, "WARRIOR"), total)

    def test_raid_projections_respect_weapon_controls_and_stronger_spell_power_ring(self):
        for token, spec, slot, winner, loser in (
                ("ROGUE", 1, "main", 12590, 278461),
                ("MAGE", 1, "main", 22383, 278221),
                ("MAGE", 2, "finger", 278395, 22339),
                ("MAGE", 3, "finger", 278395, 22339)):
            full = ladders.full_ladder(self.db, token, spec, "pve", slot)
            for side in "ah":
                with self.subTest(token=token, spec=spec, side=side):
                    rows = ladders.visible(full, (side, False, False, 1, False))
                    ids = [row.shown(side) for row in rows]
                    self.assertLess(ids.index(winner), ids.index(loser))
                    raid = winner if slot == "finger" else loser
                    self.assertTrue(rows[ids.index(raid)].raid_estimate)

    def test_unsimulated_drops_leave_the_picks_of_every_list_as_they_are(self):
        met = set()
        for token, spec, mode in (("MAGE", 1, "pve"), ("WARRIOR", 1, "pve"), ("WARRIOR", 3, "pve"),
                                  ("DRUID", 1, "pve"), ("HUNTER", 1, "pve"), ("PALADIN", 1, "pve"),
                                  ("PRIEST", 3, "pve"), ("ROGUE", 2, "pvp"), ("SHAMAN", 2, "pvp")):
            for slot, pools in ladders.SLOTS:
                pending = raid_estimates.waiting(token, spec, mode)
                new = raid_estimates.pending(self.db, token, spec, pools, mode)
                if not new:
                    continue
                before = ladders._full_ladder(self.db, token, spec, mode, slot, None, True, new)
                after = ladders.full_ladder(self.db, token, spec, mode, slot)
                for side in "ah":
                    for phase in (0, 1, 9):
                        flt = (side, False, False, phase, True)
                        with self.subTest(token=token, spec=spec, mode=mode, slot=slot, side=side, phase=phase):
                            old, rows = ladders.visible(before, flt), ladders.visible(after, flt)
                            added = [e for e in rows if e.item_id in pending]
                            self.assertEqual([e for e in rows if e.item_id not in pending], old)
                            self.assertTrue(phase or not added)
                            for entry in added:
                                self.assertTrue(entry.alternative_only and entry.pvp_utility and entry.raid_estimate)
                                self.assertFalse(entry.can_be_best or entry.raid_measured)
                            met.update(e.item_id for e in added)
                            for count in (2, ladders.MAX_ALTERNATIVES):
                                best, others = ladders.picks(slot, rows, count)
                                self.assertEqual((best, [e for e in others if e.item_id not in pending]),
                                                 ladders.picks(slot, old, count))
        self.assertGreater(len(met), 10)

    def test_unsimulated_drops_are_exported_as_estimates_only(self):
        found = set()
        for line in (BUILD.parent / "Data/Lists.lua").read_text(encoding="utf-8").splitlines():
            if line.startswith(("L\t", "F\t")):
                for item, _, flags, *_ in (token.split(":") + [""] for token in line.split("\t")[-1].split()):
                    if int(item) in raid_estimates.PENDING_SIMULATION:
                        found.add(int(item))
                        self.assertLessEqual(set("bjz1"), set(flags), line[:60])
                        self.assertTrue(set("xy").isdisjoint(flags), line[:60])
        self.assertEqual(found, raid_estimates.PENDING_SIMULATION)

    @unittest.skipIf(test_addon.lupa is None, "lupa is not installed")
    def test_tied_picks_stay_together_above_the_unsimulated_drops(self):
        game = test_addon.Game()
        shelves = game.ns.Ladders
        for side in "ah":
            flt = game.lua.table(side=side, phase=1, alternatives=2, pvpRewards=False, seenOnly=False, unsourced=False)
            wrist = shelves.Compute(shelves.Decode("WARRIOR"), 1, "pve", flt).wrist
            shown = [pick.id for pick in shelves.DisplayPicks(wrist, True).values()]
            tied = [wrist.best[1].id, *(pick.id for pick in wrist.raidPeers.values())]
            self.assertGreater(len(tied), 1)
            self.assertEqual(shown[:len(tied)], tied)
            self.assertTrue(raid_estimates.PENDING_SIMULATION.intersection(shown[len(tied):]))

    def test_only_comparable_measured_weapons_calibrate_a_raid_drop(self):
        weapon = ladders.Entry(item_id=1, score=50, side="", twin=None, seen=True, new=False, unsourced=False,
                               unique=False, two_hand=True, random=False, limit=None)
        controls = [replace(weapon, item_id=i, score=points) for i, points in enumerate((50, 75, 100), 1)]
        axe = replace(weapon, item_id=4, score=1, phase=1, estimated=True, model="unmeasured")
        staff = replace(axe, item_id=5)
        pre_raid = replace(axe, item_id=6, phase=0)
        weights = {1: 50, 2: 75, 3: 100, 4: 100, 5: 100, 6: 100}
        gear = {i: {"kind": "2.10" if i == 5 else "2.1", "inv": 17} for i in weights}
        fixture = SimpleNamespace(gear=gear, raid_launch_items={4, 5, 6}, classes=self.db.classes)
        # Both factions have the same axe. Their measured gains differ on their own gear.
        alliance = [replace(e, model="measured") for e in reversed(controls)]
        horde = [replace(e, score=e.score / 2, model="measured") for e in reversed(controls)]
        variants = {("a", None): alliance + [axe, staff, pre_raid], ("h", None): horde + [axe, staff, pre_raid]}
        entries = hunter_bm.ContextLadder(list(reversed(controls)) + [axe, staff, pre_raid], variants)
        raid_estimates.apply(fixture, "PALADIN", 3, "main", entries, weights,
                             simulated.SlotRanking({e.item_id: e.score for e in controls}))
        for side, expected in (("a", 100), ("h", 50)):
            rows = entries.contexts[side, None]
            by_id = {e.item_id: e for e in rows}
            self.assertEqual(by_id[4].score, expected)
            self.assertTrue(by_id[4].raid_estimate and by_id[4].can_be_best and by_id[4].unscored)
            self.assertLess(rows.index(by_id[3]), rows.index(by_id[4]), "keep the measurement first at equal score")
            for item in (5, 6):
                self.assertFalse(by_id[item].raid_estimate)
                self.assertEqual(by_id[item].score, 1)

    def test_blackmaw_chopper_is_ranked_for_two_hand_profiles(self):
        for token, spec, side in (("PALADIN", 3, "a"), ("SHAMAN", 2, "h")):
            with self.subTest(token=token):
                whole = ladders.full_ladder(self.db, token, spec, "pve", "main")
                active = ladders.visible(whole, (side, False, False, 1, False))
                axe = next(e for e in active if e.item_id == CHOPPER)
                self.assertGreater(axe.score, 0)
                self.assertTrue(axe.can_be_best)
                self.assertFalse(axe.passes((side, False, False, 0, False)))
                if axe.raid_estimate:
                    self.assertTrue(axe.unscored)
                    self.assertFalse(axe.estimated or axe.alternative_only)
                    self.assertIn("z", luaout.encode_entry(axe).split(":")[2])
                elif axe.raid_measured:
                    self.assertTrue(axe.unscored, "an ordinal comparison does not have an empty-slot score")
                    self.assertIn("y", luaout.encode_entry(axe).split(":")[2])
                else:
                    self.assertFalse(axe.unscored, "a complete measurement can replace the estimate")
                pvp = ladders.full_ladder(self.db, token, spec, "pvp", "main")
                self.assertFalse(next(e for e in pvp if e.item_id == CHOPPER).raid_estimate)
        fury = ladders.full_ladder(self.db, "WARRIOR", 2, "pve", "main")
        self.assertNotIn(CHOPPER, {entry.item_id for entry in fury}, "Fury's PvE profile dual wields")

    @patch("raid_measured.edges", return_value={})
    def test_existing_faction_measurement_and_partial_proc_keep_their_status(self, _):
        # Isolate the estimate pass. A newer measured comparison may supersede
        # a fully measured result, separately exercised in test_raid_measured.
        faction = self.db.simulated.by_faction["PALADIN", 3]["main"]["a"]
        for model in ("measured", "unregistered_effect", "assumed_proc", "class_restriction"):
            with self.subTest(model=model), patch.dict(faction, {str(CHOPPER): [211.5, 0.1, 1000, model]}):
                whole = ladders.full_ladder(self.db, "PALADIN", 3, "pve", "main")
                rows = {e.item_id: e for e in ladders.visible(whole, ("a", False, False, 1, False))}
                if model == "class_restriction":
                    self.assertNotIn(CHOPPER, rows)
                    continue
                axe = rows[CHOPPER]
                self.assertEqual(axe.model, model)
                self.assertFalse(axe.raid_estimate)
                self.assertEqual(axe.unscored, model != "measured")
                self.assertEqual(axe.can_be_best, model == "measured")
                if model == "measured":
                    self.assertEqual(axe.score, 211.5)


@unittest.skipIf(test_addon.lupa is None, "lupa is not installed")
class RaidEstimateAddonTest(unittest.TestCase):
    def test_warrior_main_hand_uses_the_boss_trials_even_with_pvp_rewards(self):
        for saved in ("", test_addon.WITH_PVP, test_addon.UNKNOWN_TOO,
                      "EasyBISDB={unsourced=true}", "EasyBISDB={seenOnly=true}"):
            game = test_addon.Game(cls="WARRIOR", saved=saved)
            ns = game.ns
            ns.SetPhase(ns, 1)
            ns.SetOption(ns, "altCount", 6)
            for side in "ah":
                ns.SetSide(ns, side)
                for spec, winner, overvalued in ((1, 647, 278477), (2, 22384, 278222)):
                    with self.subTest(spec=spec, side=side, saved=saved):
                        slots = ns.Ladders.For("WARRIOR", spec, "pve")
                        main = slots.main.best[1]
                        self.assertNotEqual(main.id, overvalued)
                        shown = [p.id for p in ns.Ladders.DisplayPicks(slots.main, True).values()]
                        for high, low in raid_measured.warrior_weapons()[1][f"WARRIOR-{spec}-{side}"]:
                            if high in shown and low in shown:
                                self.assertLess(shown.index(high), shown.index(low), (high, low))
                        if saved in ("", test_addon.WITH_PVP):
                            self.assertEqual(main.id, winner)
                            self.assertTrue(main.raidMeasured)
                            self.assertFalse(main.raidEstimate)
                            if spec == 2:
                                self.assertEqual(slots.off.best[1].id, 278220)

    def test_projections_keep_the_exact_outfits_used_in_phase_one_trials(self):
        game = test_addon.Game()
        ns = game.ns
        ns.SetPhase(ns, 1)
        for (token, spec), trials in raid_dps_outfits.catalog().items():
            for side in {t.side for t in trials}:
                with self.subTest(token=token, spec=spec, side=side):
                    ns.SetSide(ns, side)
                    slots = ns.Ladders.For(token, spec, "pve")
                    worn = []
                    for slot, positions in raid_dps_outfits.POSITIONS.items():
                        for i in range(len(positions)):
                            pick = slots[slot].best[i + 1]
                            worn.append((pick.id, pick.suffix or 0) if pick else (0, 0))
                    winners = {t.winner for t in trials if t.side == side}
                    intermediate = {t.reference for t in trials if t.side == side and t.reference != t.winner}
                    self.assertIn(tuple(worn), winners - intermediate)

    def test_every_selectable_specialization_has_phase_one_raid_targets(self):
        for faction in ("Alliance", "Horde"):
            game = test_addon.Game(faction=faction)
            for token in game.ns.CLASSES.values():
                for spec in game.ns.Ladders.Decode(token).specs:
                    with self.subTest(faction=faction, token=token, spec=spec):
                        state = game.lua.table_from({"class": token, "spec": spec, "list": "pve"})
                        runs = game.ns.Raids.For(state).runs
                        self.assertTrue(any(len(run.entries) > 0 for run in runs.values()))

    def test_provisional_leader_keeps_its_label_when_two_measured_alternatives_form_a_set(self):
        def inject(ns):
            ns.data.lists.SHAMAN = (
                "S\t2\tEnhancement\tMelee DPS\t2h\nL\t2\tpve\tchest\t991003:1000\n"
                "L\t2\tpve\thead\t991000:2000:z1 991001:1000 991002:800:1\nG\t2\tpve\t70\t2:400 991002 991003")

        ns = test_addon.Game(prepare=inject).ns
        head = ns.Ladders.For("SHAMAN", 2, "pve").head
        self.assertEqual(head.best[1].id, 991000)
        self.assertTrue(head.best[1].raidEstimate)
        self.assertIsNone(head.best[1].bisContext)
        self.assertIsNone(head.standalone)

    def test_set_bonus_and_measured_outfit_do_not_promote_a_provisional_swap(self):
        baseline = {"head": 991001, "chest": 991003}
        signature = ",".join(str(baseline.get(slot, 0)) for slot, _ in ladders.SLOTS
                             for _ in range(2 if slot in ladders.PAIRED else 1))
        for rule in ("G\t2\tpve\t70\t2:400 991002 991003", f"J\t2\tpve\ta\t{signature} head:991002:400"):
            for flag, best in (("z1", 991001), ("1", 991002)):
                with self.subTest(rule=rule[0], flag=flag):
                    def inject(ns):
                        ns.data.lists.SHAMAN = (
                            "S\t2\tEnhancement\tMelee DPS\t2h\nL\t2\tpve\tchest\t991003:1000\n"
                            f"L\t2\tpve\thead\t991001:1000 991002:800:{flag}\n{rule}")

                    ns = test_addon.Game(prepare=inject).ns
                    slot = ns.Ladders.For("SHAMAN", 2, "pve").head
                    self.assertEqual(slot.best[1].id, best)
                    if flag == "z1":
                        self.assertEqual(slot.alts[1].score, 80)
                        self.assertTrue(slot.alts[1].raidEstimate)

    def test_other_weapon_style_follows_alternatives_and_its_own_inventory(self):
        def inject(ns):
            ns.data.lists.PRIEST = (
                "S\t2\tHoly\tHealer\tany\n"
                "L\t2\tpve\tmain\t278664:9000:t1 278551:7000:1\nL\t2\tpve\toff\t17067:4000:1")

        game = test_addon.Game(cls="PRIEST", spec=("PRIEST", 2), prepare=inject)
        ns = game.ns
        ns.Browser.Open()
        ns.Browser.ShowRaids()
        view = ns.DungeonView.view

        def pieces():
            return {e.piece.id: e.piece for raid in view.model.runs.values() for e in raid.entries.values()}

        self.assertEqual(ns.Ladders.For("PRIEST", 2, "pve").main.other[1].id, 278664)
        self.assertFalse(pieces()[278664].best)
        self.assertEqual(view.model.need, 2)
        ns.SetOption(ns, "listAlts", False)
        self.assertNotIn(278664, pieces())
        ns.SetOption(ns, "listAlts", True)
        ns.SetOption(ns, "raidUpgrades", True)
        game.stub.itemCounts[278551] = 1
        game.stub.fire("BAG_UPDATE_DELAYED")
        self.assertFalse(pieces()[278664].moot)
        self.assertEqual((view.model.need, view.model.got), (1, 1))
        game.stub.itemCounts[278664] = 1
        game.stub.fire("BAG_UPDATE_DELAYED")
        self.assertNotIn(278664, pieces())

    def test_estimated_bis_and_alternative_expose_no_measured_comparison(self):
        # A partial proc leads numerically. A raid estimate can win the slot, while the
        # incomplete proc cannot. Both estimated items tie the measured one numerically.
        def inject(ns):
            ns.data.lists.SHAMAN = (
                "S\t2\tEnhancement\tMelee DPS\t2h\nM\t2\tpve\t2026-12-10\n"
                "L\t2\tpve\tmain\t1263:4500:tgb 278669:4000:tz1 279260:4000:t 280206:4000:tz1")

        for locale in ("enUS", "frFR"):
            with self.subTest(locale=locale):
                game = test_addon.Game(locale=locale, faction="Horde", cls="SHAMAN", spec=("SHAMAN", 2),
                                       saved="EasyBISDB={altCount=6,onlyMyClass=true}", prepare=inject)
                ns = game.ns
                ns.Browser.Open()
                ns.Browser.ShowSlot("main", "pve")
                rows = {r.id: r for r in ns.Browser.window.rowData.values() if r.id}
                self.assertTrue(rows[CHOPPER].bis)
                self.assertFalse(rows[1263].bis or rows[1263].raidEstimate)
                self.assertTrue(rows[1263].estimated)
                for item, label in ((CHOPPER, ns.L.RANK_BIS_ESTIMATE), (280206, ns.L.RANK_RAID_ESTIMATE)):
                    self.assertTrue(rows[item].raidEstimate)
                    self.assertFalse(rows[item].tie)
                    self.assertIsNone(rows[item].gap)
                    self.assertIsNone(rows[item].ratio)
                    self.assertTrue(any(label in right for _, right in game.lines(item)))
                    ns.Browser.ItemTooltip(ns.Browser.window, rows[item])
                    self.assertIn(ns.L.RAID_ESTIMATE_NOTE,
                                  [line[1] for line in game.lua.globals().GameTooltip.lines.values()])
                self.assertFalse(rows[279260].raidEstimate)
                self.assertIsNone(rows[279260].gap)
                self.assertIsNone(rows[279260].ratio)
                self.assertFalse(rows[279260].tie)
                ns.Browser.ShowRaids()
                view = ns.DungeonView.view
                pieces = {e.piece.id: e.piece for raid in view.model.runs.values() for e in raid.entries.values()}
                self.assertTrue(pieces[CHOPPER].best and pieces[CHOPPER].raidEstimate)
                self.assertTrue(pieces[280206].raidEstimate)
                self.assertFalse(pieces[280206].best)
                ns.SetPhase(ns, 0)
                self.assertEqual(len(view.model.runs), 0)
                self.assertEqual(ns.Ladders.For("SHAMAN", 2, "pve").main.best[1].id, 279260)

    def test_shipped_phase_one_lists_offer_raid_gear_to_melee_and_ranged_specs(self):
        for token, spec, faction in (("SHAMAN", 2, "Horde"), ("PALADIN", 3, "Alliance"),
                                     ("WARRIOR", 2, "Alliance"), ("MAGE", 3, "Alliance")):
            with self.subTest(token=token):
                game = test_addon.Game(cls=token, spec=(token, spec), faction=faction)
                ns = game.ns
                ns.Browser.Open()
                ns.Browser.ShowRaids()
                view = ns.DungeonView.view
                pieces = {e.piece.id for raid in view.model.runs.values() for e in raid.entries.values()}
                self.assertTrue(pieces - {272403, 278440, 278963}, "actual equipment beyond the vendor belt and totems")
                if token in ("SHAMAN", "PALADIN"):
                    self.assertIn(CHOPPER, pieces)
                    picks = ns.Ladders.For(token, spec, "pve").main
                    main = {p.id: p for p in ns.Ladders.DisplayPicks(picks, True).values()}
                    self.assertIn(CHOPPER, main)
                    if main[CHOPPER].raidEstimate:
                        self.assertTrue(ns.Ladders.HasFlag(main[CHOPPER].entry, "z"))
                elif token == "WARRIOR":
                    self.assertNotIn(CHOPPER, pieces)
                ns.SetPhase(ns, 0)
                self.assertEqual(len(view.model.runs), 0)


if __name__ == "__main__":
    unittest.main()
