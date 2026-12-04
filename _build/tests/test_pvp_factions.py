"""Check faction rewards through the generator and the shipped PvP item browser."""
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent))
sys.path.insert(0, str(TESTS))

import fdb
import ladders
import pvp_factions
from test_addon import Game, lupa


class PvpFactionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fdb.load(TESTS.parent / "cache" / "ForeverDB")

    def test_each_reward_is_eligible_only_for_its_faction(self):
        sides = pvp_factions.SIDES
        covered = set()
        for token, data in self.db.classes.items():
            for spec in data["specs"]:
                for slot, _ in ladders.SLOTS:
                    for entry in ladders.full_ladder(self.db, token, spec, "pvp", slot):
                        # a row ForeverDB pairs across the factions stands for both items, each shown to its side
                        shown = {side: entry.shown(side) for side in ("a", "h")}
                        covered.update({entry.item_id, *shown.values()} & set(sides))
                        for side in ("a", "h"):
                            if not {entry.item_id, shown[side]} & set(sides):
                                continue
                            if shown[side] in sides:
                                self.assertEqual(sides[shown[side]], side, (token, spec, slot, entry.item_id))
                            self.assertEqual(entry.passes((side, True, False, 9, True)), shown[side] is not None,
                                             (token, spec, slot, entry.item_id))
        self.assertEqual(covered, set(sides))

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_published_rows_for_both_factions(self):
        for faction, side in (("Alliance", "a"), ("Horde", "h")):
            game = Game(faction=faction)
            game.ns.SetAlternatives(game.ns, game.ns.MaxAlternatives())
            for available_now in (False, True):
                game.ns.SetOption(game.ns, "availableNow", available_now)
                game.ns.SetOption(game.ns, "unsourced", True)
                for token in self.db.classes:
                    for spec in game.ns.Ladders.Specs(token).values():
                        for mode in ("pvp", "pve"):
                            state = game.lua.table_from({"class": token, "spec": spec.index, "list": mode})
                            rows, _ = game.ns.Rows.Items(state, True)
                            for row in rows.values():
                                if row.kind == "item" and row.id in pvp_factions.SIDES:
                                    self.assertEqual(pvp_factions.SIDES[row.id], side, (token, spec.index, row.id))
                        aoe = game.ns.data.aoe.lists[f"{token}:{spec.index}:{side}"]
                        for items in aoe.values() if aoe else ():
                            for pos in range(1, len(items) + 1):
                                pick = items[pos]
                                for item_id in (pick[1], pick.partner):
                                    if item_id in pvp_factions.SIDES:
                                        self.assertEqual(pvp_factions.SIDES[item_id], side,
                                                         (token, spec.index, "aoe", item_id))

    def test_rank_cap_and_observation_stay_specific_to_each_item(self):
        # The Alliance hunter chest was added from a capture. Both chests are blue honor gear.
        hunter = ladders.full_ladder(self.db, "HUNTER", 1, "pvp", "chest")
        for side, own, other in (("a", 272734, 272490), ("h", 272490, 272734)):
            visible = {e.shown(side) for e in hunter if e.passes((side, False, False, 0, True, 6))}
            self.assertIn(own, visible)
            self.assertNotIn(other, visible)
        # Both rogue helms have observations, each from its own faction's quartermaster.
        rogue = ladders.full_ladder(self.db, "ROGUE", 1, "pvp", "head")
        for side, item, other in (("a", 272727, 272474), ("h", 272474, 272727)):
            visible = {e.shown(side) for e in rogue if e.passes((side, False, True, 0, True, 6))}
            self.assertIn(item, visible)
            self.assertNotIn(other, visible)

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_holy_pve_compares_the_eligible_aegis_pair_with_one_set_bonus(self):
        for side, (gloves, boots) in {"a": (273363, 273365), "h": (274256, 274258)}.items():
            game = Game()
            client = game.ns.Ladders
            data = client.Decode("PALADIN")
            flt = game.lua.table(side=side, phase=0, alternatives=2, pvpRewards=True, rankCap=0)

            def best_pair():
                picks = client.Compute(data, 1, "pve", flt)
                return picks.hands.best[1].id, picks.feet.best[1].id

            self.assertEqual(best_pair(), (gloves, boots))
            flt.pvpRewards = False
            self.assertEqual(best_pair(), (18409, 13954))
            flt.pvpRewards = True
            feet = data.lists[1].pve.feet
            sabatons = next(e for e in feet.values() if e.id == boots)
            sabatons.rank = 1
            self.assertNotEqual(best_pair()[1], boots)
            # Other slots can now complete Aegis too. Isolate these two members to test the crossover.
            groups = data.sets[1].pve
            for item in list(groups.byItem):
                if item not in (gloves, boots):
                    groups.byItem[item] = None
            self.assertEqual(best_pair(), (18409, 13954))
            sabatons.rank = 0
            # At 50 points, Mooncloth + Verdant total 97.0 against 99.3 for Aegis. At 55 they win.
            mooncloth = next(e for e in data.lists[1].pve.hands.values() if e.id == 18409)
            previous = mooncloth.score10
            mooncloth.score10 = 500
            self.assertEqual(best_pair(), (gloves, boots))
            mooncloth.score10 = 550
            self.assertEqual(best_pair(), (18409, 13954))
            mooncloth.score10 = previous

    @unittest.skipIf(lupa is None, "lupa is not installed")
    def test_shadow_pvp_shows_underworld_band_and_keeps_julio_as_a_hit_option(self):
        for faction, side in (("Alliance", "a"), ("Horde", "h")):
            with self.subTest(faction=faction):
                game = Game(faction=faction)
                ladders = game.ns.Ladders
                data = ladders.Decode("PRIEST")
                flt = game.lua.table(side=side, phase=0, alternatives=2, pvpRewards=True, unsourced=False)
                rings = ladders.Compute(data, 3, "pvp", flt)["finger"]
                # Underworld Band's 12 Stamina make it the second ring since the hotfixes of 2026-12-01, when a point
                # weighs 1.5 (specs.pvp_stamina); Don Mauricio's Band, the second before, is the first alternative.
                self.assertEqual([pick.id for pick in rings.best.values()], [20682, 1980])
                self.assertEqual([pick.id for pick in rings.alts.values()], [22433, 19325])
                self.assertFalse(ladders.Unscored(rings.best[2].entry))
                self.assertTrue(ladders.HasFlag(rings.best[2].entry, "s"))
                self.assertTrue(ladders.HasFlag(rings.alts[2].entry, "j"))
                source = game.ns.Sources.Describe(1980)
                self.assertEqual((source.detail, source.origin, source.percent), ("Silverback Patriarch", "s", ""))
                flt.alternatives = 6
                rings = ladders.Compute(data, 3, "pvp", flt)["finger"]
                alternatives = [pick.id for pick in rings.alts.values()]
                self.assertEqual(len(alternatives), 6)
                self.assertEqual(alternatives[0], 22433)
                self.assertIn(19325, alternatives)
                flt.alternatives = 2
                flt.pvpRewards = False
                rings = ladders.Compute(data, 3, "pvp", flt)["finger"]
                self.assertEqual([pick.id for pick in rings.best.values()], [20682, 1980])
                self.assertEqual([pick.id for pick in rings.alts.values()], [22433], "Don Julio's Band is a PvP reward")


if __name__ == "__main__":
    unittest.main()
