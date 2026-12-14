"""Check Aisarra's mutually exclusive quest rewards and their live enchant effects."""

import sys
import unittest
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BUILD), str(BUILD / "tests")]

import enchantments
import fdb
import phases
import raid_reputations
from test_addon import Game


class ProfessionRewardsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fdb.load(BUILD / "cache/ForeverDB")

    def test_choice_routes_and_their_requirements(self):
        for quest, (title, profession, recipes) in raid_reputations.PROFESSION_QUESTS.items():
            for number in recipes:
                item = self.db.items[number]
                self.assertEqual(item["groups"], {"q", "e"})
                source, gate = phases.shown_sources(item)
                self.assertEqual(source[:3], ["q", str(quest), title])
                self.assertEqual(source[4], "h" if quest == 96404 else "")
                self.assertEqual(source[6:9], ["2482", "71.0", "51.2"])
                self.assertEqual(gate[1:3], ["2765", "4"])
                self.assertEqual(phases.source_phase(source), 1)
                self.assertEqual(phases.item_phase(item), 1)
                self.assertNotIn(number, self.db.raid_launch_items)
        self.assertEqual(set(raid_reputations.PROFESSION_QUESTS[96404][2]), set(range(274277, 274281)))
        self.assertEqual(len(raid_reputations.QUEST_RECIPES), 10)

    def test_scrolls_recipes_and_live_spells_have_separate_ids_and_phases(self):
        for spell, (formula, scroll) in raid_reputations.HYJAL_ENCHANTS.items():
            self.assertIn(formula, raid_reputations.QUEST_RECIPES)
            self.assertIn(f"i{scroll}", enchantments.UNAVAILABLE)
            self.assertNotIn(spell, enchantments.UNAVAILABLE)
            self.assertEqual(phases.enchant_phase(self.db, spell), 1)
            where = enchantments.info(self.db, spell)[2]
            self.assertIn("Aisarra", where)
            self.assertNotIn("scroll", where)
        for spell in ("s1248757", "s1248636", "s1219579"):  # Insight, +100 healing, Wisdom
            self.assertEqual(phases.enchant_phase(self.db, spell), 0)
            self.assertNotIn("Aisarra", enchantments.info(self.db, spell)[2])

    def test_recipes_appear_once_with_quest_routes_and_no_reputation_gain(self):
        game = Game(cls="PRIEST", faction="Horde")
        ns = game.ns
        for phase in (0, 1):
            ls = ns.Reputation.Needs("PRIEST", 2, "pve", phase, "h")
            entries = [entry for group in ls.artisan.values() if group.factionID == 2765
                       for step in group.steps.values() for entry in step.values()
                       if entry.requirement.recipe in raid_reputations.QUEST_RECIPES]
            self.assertCountEqual([e.requirement.recipe for e in entries],
                                  raid_reputations.QUEST_RECIPES if phase else [])
            ways = ns.Reputation.Ways(2765, "PRIEST", phase)
            self.assertEqual((ways.total, ways.once), (8, 1050) if phase else (5, 650))
        for _, (title, profession, choices) in raid_reputations.PROFESSION_QUESTS.items():
            for number in choices:
                req = ns.Reputation.Requirement(number)
                if profession == "Alchemy":
                    self.assertIsNone(ns.Reputation.Requirement(number, "a"))
                self.assertEqual((req.recipe, req.vendor, req.profession, req.skill, req.standing),
                                 (number, 264797, profession, 300, 4))
                self.assertEqual(ns.Reputation.RecipeQuest(req), title)
                self.assertEqual(ns.Sources.Describe(number).detail, title)
        group = next(group for group in ls.artisan.values() if group.factionID == 2765)
        sellers = [line.text for line in ns.Reputation.Sellers(group).values()]
        for title in ("A Useful Concoction", "Choice Ammunition", "Dust to Dust"):
            self.assertEqual(sum(title in line and "choose one" in line and "Aisarra" in line
                                 for line in sellers), 1)

    def test_healer_weapon_options_keep_their_phase_zero_enchants(self):
        game = Game(cls="PRIEST")
        for phase in (0, 1):
            groups = {r.key: set(r.ids.values()) | set(r.unranked.values())
                      for r in game.ns.Enchants.For("PRIEST", 2, phase).values()}
            self.assertIn("s1248636", groups["w2h"])
            self.assertIn("s1248757", groups["w1h"])
            self.assertIn("s1219579", groups["held"])
        for spell in raid_reputations.HYJAL_ENCHANTS:
            need = game.ns.Reputation.EnchantRequirement(spell)
            self.assertEqual(need.kind, "r")
            self.assertFalse(need.scroll)
            self.assertTrue(game.ns.Reputation.Reachable(need))

    def test_watchers_notes_distinguish_reported_kills_and_base_prices(self):
        for locale in ("enUS", "frFR"):
            with self.subTest(locale=locale):
                game = Game(locale=locale, cls="PRIEST")
                ns = game.ns
                ns.Browser.Open()
                game.stub.run(ns.Browser.window.tabs.buttons[5], "OnClick")
                view = ns.ReputationView.view
                group = next(button for button in view.buttons.values() if button.group and button.group.factionID == 2819)
                game.stub.run(group, "OnClick")
                notes = {line.text: line.evidence for line in view.detailData.values() if line.kind == "note"}
                self.assertEqual(notes[ns.L.REP_WATCHERS_KILLS], "check")
                self.assertIn("770", ns.L.REP_WATCHERS_KILLS)
                self.assertEqual(notes[ns.L.REP_WATCHERS_PRICES], "data")
                self.assertEqual(ns.L.REP_WATCHERS_PRICES.count("200"), 2)

    def test_artisan_view_shows_all_profession_choices_alongside_ranked_patterns(self):
        flasks = set(range(274277, 274281))
        for locale, faction, choice in (("enUS", "Horde", "choose one recipe"),
                                       ("frFR", "Alliance", "une recette au choix")):
            with self.subTest(locale=locale, faction=faction):
                game = Game(locale=locale, faction=faction, cls="WARLOCK", spec=("WARLOCK", 3))
                ns = game.ns
                ns.Browser.Open()
                game.stub.run(ns.Browser.window.tabs.buttons[5], "OnClick")
                view = ns.ReputationView.view
                group = next(button for button in view.buttons.values() if button.group and button.group.artisan
                             and button.group.factionID == 2765)
                game.stub.run(group, "OnClick")
                lines = list(view.detailData.values())
                recipes = [line.entry.requirement.recipe for line in lines if line.kind == "entry"]
                expected = raid_reputations.QUEST_RECIPES
                if faction == "Alliance":
                    expected = expected - flasks
                self.assertCountEqual([r for r in recipes if r in raid_reputations.QUEST_RECIPES],
                                      expected)
                self.assertTrue(any(r not in raid_reputations.QUEST_RECIPES for r in recipes))
                sellers = [line.text for line in lines if line.kind == "seller" and choice in line.text]
                self.assertEqual(len(sellers), 3 if faction == "Horde" else 2)
                self.assertEqual(any("A Useful Concoction" in line for line in sellers), faction == "Horde")
                for number in flasks:
                    source = ns.Sources.Describe(number)
                    self.assertEqual(source.category, "quest" if faction == "Horde" else "unknown")
                self.assertEqual(any(line.kind == "note" and line.text == ns.L.REP_HYJAL_FLASKS_ALLIANCE
                                     for line in lines), faction == "Alliance")


if __name__ == "__main__":
    unittest.main()
