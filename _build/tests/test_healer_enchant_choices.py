"""Weapon enchant objectives follow the healer profile, phase, and recipe filter."""
import unittest

from test_addon import Game, lupa


@unittest.skipIf(lupa is None, "lupa is not installed")
class HealerEnchantChoices(unittest.TestCase):
    def test_enchant_page_ranks_both_objectives_even_with_alternatives_hidden(self):
        for locale in ("enUS", "frFR"):
            game = Game(locale=locale)
            ns = game.ns
            ns.SetOption(ns, "listAlts", False)
            for cls, spec in (("DRUID", 3), ("PALADIN", 1), ("PRIEST", 1), ("PRIEST", 2), ("SHAMAN", 3)):
                for phase in (0, 1):
                    with self.subTest(locale=locale, cls=cls, spec=spec, phase=phase):
                        ns.SetPhase(ns, phase)
                        state = game.lua.table_from({"class": cls, "spec": spec, "slot": "main"})
                        rows = ns.Rows.Enchants(state)
                        best = {row.key: row for row in rows.values() if row.bis}
                        for key, enchant, objective in (("w1h", "s1248757", "regen"), ("w2h", "s1248636", "throughput")):
                            self.assertEqual(best[key].enchant.id, enchant)
                            self.assertEqual(best[key].healingChoice, objective)
                        self.assertEqual(sum(row.enchant.id == "s1248757" and row.key == "w1h" for row in rows.values()), 1)

    def test_insight_respects_filters_and_other_profiles_keep_their_rankings(self):
        game = Game()
        ns = game.ns
        excluded = game.lua.eval('function(id) return id ~= "s1248757" end')
        for cls, spec, phase, allowed in (("PRIEST", 2, 1, excluded), ("PRIEST", 2, 9, None),
                                            ("PRIEST", 3, 1, None), ("MAGE", 1, 0, None)):
            with self.subTest(cls=cls, spec=spec, phase=phase):
                group = next(g for g in ns.Enchants.For(cls, spec, phase, allowed).values() if g.key == "w1h")
                self.assertIsNone(group.healingChoice)
                self.assertNotEqual(group.ids[1], "s1248757")
                self.assertEqual("s1248757" in list(group.unranked.values()), allowed is None)
