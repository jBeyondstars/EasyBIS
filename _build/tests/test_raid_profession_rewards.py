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
                self.assertEqual(source[4], "")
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
            self.assertEqual((ways.total, ways.once), (8, 1250) if phase else (5, 650))
        for _, (title, profession, choices) in raid_reputations.PROFESSION_QUESTS.items():
            for number in choices:
                req = ns.Reputation.Requirement(number)
                for side in "ah":
                    self.assertEqual(ns.Reputation.Requirement(number, side).recipe, number)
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

    def test_watchers_notes_distinguish_base_gains_and_prices_from_bonuses(self):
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
                self.assertEqual(notes[ns.L.REP_WATCHERS_KILLS], "data")
                for detail in ("700", "770", "Diplomat"):
                    self.assertIn(detail, ns.L.REP_WATCHERS_KILLS)
                self.assertIn("Umbrinoth", ns.L.REP_WATCHERS_KILLS)
                self.assertEqual(ns.L.REP_WATCHERS_KILLS.count("770"), 2)
                self.assertEqual(notes[ns.L.REP_WATCHERS_PRICES], "data")
                self.assertEqual(ns.L.REP_WATCHERS_PRICES.count("200"), 2)
                self.assertIn("First One's Free", ns.L.REP_WATCHERS_PRICES)
                self.assertIn("1 Azerothian Diamond" if locale == "enUS" else "1 diamant d’Azeroth",
                              ns.L.REP_WATCHERS_PRICES)
                self.assertEqual(notes[ns.L.REP_WATCHERS_PRISON], "data")
                self.assertIn("Umbrinoth", ns.L.REP_WATCHERS_PRISON)
                sellers = [line for line in view.detailData.values() if line.kind == "seller"]
                giver = next(line for line in sellers if "Secret of the Barrow Deeps" in line.text)
                self.assertIn("Thera Duskwhisper", giver.text)
                self.assertEqual((giver.map, giver.x, giver.y), (1452, 52.9, 40.4))

    def test_brooch_is_the_phase_one_quest_key(self):
        source, gate = phases.shown_sources(self.db.items[277136])
        self.assertEqual(source[:3], ["q", "96266", "Secret of the Barrow Deeps"])
        self.assertEqual(phases.source_phase(source), 1)
        self.assertEqual(gate[1:3], ["2819", "5"])
        self.assertNotIn(277136, self.db.raid_launch_items)
        ns = Game(cls="PRIEST").ns
        route = ns.Reputation.Requirement(277136)
        self.assertEqual((route.factionID, route.standing, route.kind, route.vendor), (2819, 5, "q", 268606))
        self.assertEqual(ns.Sources.Describe(277136).category, "quest")

    def test_friendly_advice_seal_is_a_raid_phase_quest_reward(self):
        source, gate = phases.shown_sources(self.db.items[274020])
        self.assertEqual(source[:5], ["q", "96344", "Friendly Advice", "60", ""])
        self.assertEqual(source[6:9], ["2482", "71.0", "51.2"])
        self.assertEqual(gate[1:3], ["2765", "4"])
        self.assertEqual(phases.source_phase(source), 1)
        self.assertNotIn(274020, self.db.raid_launch_items)

    def test_watchers_first_ring_and_first_jewel_have_priority_over_repurchases(self):
        for item, quest in [(number, "97235") for number in raid_reputations.WATCHER_RINGS[4]] + [(277519, "97266")]:
            sources = phases.shown_sources(self.db.items[item])
            self.assertEqual([s[:2] for s in sources[:2]], [["q", quest], ["V", "266861"]])
            self.assertEqual([phases.source_phase(s) for s in sources[:2]], [1, 1])
        ns = Game(cls="PRIEST").ns
        self.assertEqual(ns.Sources.Describe(275968).cost.amount, 8)
        jewel = ns.Sources.Describe(277519)
        self.assertEqual((jewel.category, jewel.detail, jewel.cost), ("quest", "First One's Free", None))

    def test_wild_king_bag_is_a_quest_reward_for_both_sides(self):
        bag = self.db.items[294110]
        self.assertEqual(bag["name"], "Big Bauble Bag")
        self.assertEqual(bag["groups"], {"q"})
        (source,) = phases.shown_sources(bag)
        self.assertEqual(source[:5], ["q", "99602", "The Wild King Must Die", "60", ""])
        self.assertEqual((phases.source_phase(source), phases.item_phase(bag)), (1, 1))
        self.assertNotIn(294110, self.db.raid_launch_items)
        for faction in ("Alliance", "Horde"):
            ns = Game(cls="PRIEST", faction=faction).ns
            observed = ns.Sources.Describe(294110)
            self.assertEqual((observed.category, observed.detail), ("quest", "The Wild King Must Die"))
            self.assertIsNone(ns.Reputation.Requirement(294110))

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
                self.assertCountEqual([r for r in recipes if r in raid_reputations.QUEST_RECIPES],
                                      raid_reputations.QUEST_RECIPES)
                self.assertTrue(any(r not in raid_reputations.QUEST_RECIPES for r in recipes))
                sellers = [line.text for line in lines if line.kind == "seller" and choice in line.text]
                self.assertEqual(len(sellers), 3)
                self.assertTrue(any("A Useful Concoction" in line for line in sellers))
                for number in flasks:
                    source = ns.Sources.Describe(number)
                    self.assertEqual((source.category, source.detail), ("quest", "A Useful Concoction"))


if __name__ == "__main__":
    unittest.main()
