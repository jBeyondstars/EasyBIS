"""The opening raids as seen in the running addon's two planning views."""
from pathlib import Path
import sys
import unittest

BUILD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BUILD), str(BUILD / "tests")]

import raid_launch
from test_addon import Game, lupa
from test_ui import find, label, open_dropdown, plain


@unittest.skipIf(lupa is None, "lupa is not installed")
class RaidsTest(unittest.TestCase):
    def test_routes_match_the_published_encounters_and_evidence(self):
        game = Game()
        raids = game.ns.Raids
        for number, item in raid_launch.read()["items"].items():
            expected = [(s["instance"], s["encounter"], raid_launch.source_origin(s["evidence"]) == "c")
                        for s in item["sources"]]
            drops = raids.Drops(int(number))
            self.assertIsNotNone(drops, number)
            self.assertCountEqual([(d.instance, d.encounter, d.origin == "c") for d in drops.values()],
                                  expected, number)
            self.assertTrue(all(d.percent is None for d in drops.values()), number)
        claws = raids.Drops(2564)[1]
        self.assertEqual((claws.instance, claws.encounter, claws.origin, claws.percent), (249, "Onyxia", "w", None))
        self.assertIsNone(raids.Drops(12587), "the Eye of Rend drops in a dungeon")
        game.ns.SetPhase(game.ns, 0)
        self.assertIsNone(raids.Drops(2564))
        for number in raid_launch.read()["items"]:
            self.assertIsNone(raids.Drops(int(number)), number)
        self.assertEqual(game.ns.Sources.Describe(272403).detail, "Pix Xizzix")

    def test_two_encounters_in_one_raid_do_not_double_the_goal(self):
        def extra_routes(ns):
            ns.data["items"] += ("\n990901|Test item|r||d^2981^Council of Thorns^^1^c"
                                 "~d^2981^Council of Thorns^^1^s~d^2981^Tracker Stillwind^^1^c")

        saved = """EasyBISCharDB={dungeonLists={["WARRIOR:1"]={gear1=true}}}
            EasyBISDB={gearLists={{class="WARRIOR",spec=1,name="Goals",slots={head={{id=990901}}}}}}"""
        game = Game(cls="WARRIOR", saved=saved, prepare=extra_routes)
        game.ns.Browser.Open()
        game.ns.Browser.ShowRaids()
        view = game.ns.DungeonView.view
        model = view.model
        raid = model.runs[1]
        self.assertEqual((model.need, raid.total, raid.need), (1, 1, 1))
        groups = [(g.key, e.piece.id, e.drops[1].origin) for g in raid.encounters.values()
                  for e in g.entries.values()]
        self.assertEqual(groups, [("Council of Thorns", 990901, "s"), ("Tracker Stillwind", 990901, "c")])
        game.stub.run(view.mode.buttons[2], "OnClick")
        self.assertEqual(plain(view.rows[1].cells[1].text.text), "2 encounters (1 ?)")
        game.stub.itemCounts[990901] = 1
        game.stub.fire("BAG_UPDATE_DELAYED")
        self.assertTrue(view.rows[1].cells[1].text.shown)
        game.stub.run(view.upgrades, "OnClick")
        self.assertTrue(view.status.shown)
        self.assertIn("No raid piece left to get.", plain(view.status.text))

    def test_specialization_alternatives_and_phase(self):
        game = Game(cls="PALADIN", spec=("PALADIN", 4), saved='EasyBISCharDB={list="pvp"}')
        ns = game.ns
        ns.Browser.Open()
        ns.Browser.ShowRaids()
        view = ns.DungeonView.view

        def pieces():
            return {e.piece.id: e.piece for raid in view.model.runs.values() for e in raid.entries.values()}

        ns.SetOption(ns, "listAlts", False)
        best = pieces()
        self.assertTrue(best[278240].best)
        self.assertTrue(all(p.best and p.list == "pvp" for p in best.values()))
        ns.SetOption(ns, "listAlts", True)
        with_alts = pieces()
        waist = ns.Ladders.For("PALADIN", 4, "pvp").waist
        raid_alts = {pick.id for pick in waist.alts.values() if ns.Raids.Drops(pick.id)}
        self.assertTrue(raid_alts)
        self.assertTrue(all(i not in best and not with_alts[i].best for i in raid_alts))
        self.assertTrue(best.keys() <= with_alts.keys())
        ns.SetPhase(ns, 0)
        self.assertEqual(pieces(), {})
        self.assertTrue(view.status.shown)
        self.assertIn("Phase 1", view.status.text)
        game.stub.run(view.mode.buttons[2], "OnClick")
        self.assertTrue(view.status.shown)
        self.assertFalse(view.gridPane.shown)
        ns.SetPhase(ns, 1)
        self.assertFalse(view.status.shown)
        self.assertEqual(pieces().keys(), with_alts.keys())

    def test_goals_across_encounters_raids_and_tracked_lists(self):
        saved = """EasyBISCharDB={dungeonLists={["WARRIOR:1"]={gear1=true,gear2=true}}}
            EasyBISDB={gearLists={
                {class="WARRIOR",spec=1,name="Goals",slots={main={{id=17068}},off={{id=17068}},
                    waist={{id=272403}},shoulder={{id=278410}}}},
                {class="WARRIOR",spec=1,name="Shared",slots={waist={{id=272403}},back={{id=279318}}}}}}"""
        game = Game(cls="WARRIOR", saved=saved)
        ns = game.ns
        ns.Browser.Open()
        ns.Browser.ShowRaids()
        view = ns.DungeonView.view
        game.stub.itemCounts[17068] = 1
        game.stub.fire("BAG_UPDATE_DELAYED")
        model = view.model
        self.assertEqual((model.tracked, model.need, model.got), (2, 4, 1))
        self.assertEqual({r.instance: (r.size, r.total, r.need, r.got) for r in model.runs.values()},
                         {249: (40, 2, 1, 1), 2981: (20, 3, 3, 0), 3052: (10, 1, 1, 0)})
        for raid in model.runs.values():
            self.assertEqual(raid.total, len(raid.entries))
        groups = {(r.instance, g.key): [e.piece.id for e in g.entries.values()]
                  for r in model.runs.values() for g in r.encounters.values()}
        self.assertEqual(groups, {(249, "Onyxia"): [17068, 17068],
                                  (2981, "Ancient of Decay"): [272403], (2981, "Tracker Stillwind"): [278410],
                                  (2981, "Trash"): [279318], (3052, "Trash"): [279318]})
        ns.Browser.Close()
        game.stub.itemCounts[17068] = 2
        game.stub.fire("BAG_UPDATE_DELAYED")
        self.assertEqual(view.model.got, 1, "the closed planner does not refresh on bag events")
        ns.Browser.Open()
        self.assertEqual(view.model.got, 2)
        game.stub.itemCounts[17068] = 1
        game.stub.fire("BAG_UPDATE_DELAYED")
        game.stub.run(view.upgrades, "OnClick")
        self.assertEqual((view.model.need, view.model.got, view.model.runsByKey["249"].total), (4, 1, 1))
        ns.Browser.ShowDungeons()
        self.assertFalse(view.upgrades.checked)
        self.assertEqual(view.model.tracked, 2)
        ns.Browser.ShowRaids()
        self.assertTrue(view.upgrades.checked)
        open_dropdown(game, view.tracked.button)
        for name in ("Shared", "Goals"):
            self.assertTrue(find(game.stub.menu, name).selected())
            find(game.stub.menu, name).pick()
        self.assertEqual(view.model.tracked, 0)
        self.assertIn("Select a list", view.notice.text)

    def test_bilingual_encounter_cards_grid_and_item_actions(self):
        def provisional_route(ns):
            ns.data["items"] += "\n990902|Test helm|r||d^2981^Tracker Stillwind^^1^c"

        saved = """EasyBISCharDB={dungeonLists={["WARRIOR:1"]={gear1=true}}}
            EasyBISDB={gearLists={{class="WARRIOR",spec=1,name="Farm",slots={
                head={{id=990902}},waist={{id=272403}},shoulder={{id=278410}},finger={{id=279512}}}}}}"""
        for locale, raid_name, tracker, ancient, trash in (
                ("enUS", "Hyjal Summit", "Tracker Stillwind", "Ancient of Decay", "Trash mobs"),
                ("frFR", "Sommet d’Hyjal", "Pisteur Mortebrise", "Ancien de la putréfaction", "Ennemis ordinaires")):
            with self.subTest(locale=locale):
                game = Game(cls="WARRIOR", saved=saved, locale=locale, prepare=provisional_route)
                ns, stub = game.ns, game.stub
                ns.Browser.Open()
                button = ns.Browser.window.pages.buttons[3]
                stub.run(button, "OnEnter")
                self.assertEqual(game.lua.globals().GameTooltip.text, "Raids")
                stub.run(button, "OnClick")
                view = ns.DungeonView.view
                lanes = {lane.run.instance: lane for lane in view.lanes.values() if lane.shown}
                hyjal = lanes[2981]
                self.assertEqual(plain(hyjal.name.text), raid_name)
                self.assertEqual(label(view.tracked), "Farm")
                headings = [plain(f.text) for f in hyjal.encounterLabels.values() if f.shown]
                self.assertCountEqual(headings, [tracker, ancient])
                self.assertIn(trash, [plain(f.text) for f in lanes[3052].encounterLabels.values() if f.shown])
                chips = {c.entry.piece.id: c for c in hyjal.chips.values() if c.shown}
                self.assertEqual(ns.Raids.Drops(278410)[1].origin, "w")
                self.assertNotIn("?", chips[278410].sub.text)
                self.assertIn("?", chips[990902].sub.text)
                self.assertNotIn("?", chips[272403].sub.text)
                stub.run(chips[278410], "OnEnter")
                tip = [plain(line[1]) for line in game.lua.globals().GameTooltip.lines.values()]
                self.assertTrue(any(tracker in line for line in tip), tip)
                self.assertFalse(any("?" in line for line in tip if tracker in line), tip)
                stub.run(chips[990902], "OnEnter")
                tip = [plain(line[1]) for line in game.lua.globals().GameTooltip.lines.values()]
                self.assertTrue(any(tracker in line and "?" in line for line in tip), tip)
                stub.itemNames[278410] = "Spaulders of the King's Hunt"
                stub.modifier = True
                stub.run(chips[278410], "OnClick")
                self.assertIn("item:278410", stub.linked)
                self.assertEqual(ns.Browser.state.page, "raids")
                stub.modifier = False
                stub.run(view.mode.buttons[2], "OnClick")
                self.assertTrue(view.gridPane.shown)
                rows = {r.piece.id: r for r in view.rows.values() if r.shown}
                self.assertIn(tracker, plain(rows[278410].cells[1].text.text))
                self.assertNotIn("?", rows[278410].cells[1].text.text)
                cell = plain(rows[990902].cells[1].text.text)
                self.assertIn(tracker, cell)
                self.assertIn("?", cell)
                self.assertIn(ancient, plain(rows[272403].cells[1].text.text))
                self.assertNotIn("?", rows[272403].cells[1].text.text)
                ns.Browser.ShowDungeons()
                self.assertFalse(view.gridPane.shown)
                ns.Browser.ShowRaids()
                self.assertTrue(view.gridPane.shown)
                stub.run(rows[272403], "OnClick")
                state = ns.Browser.state
                self.assertEqual((state.page, state.tab, state.itemList, state.slot),
                                 ("lists", "items", "gear1", "waist"))


if __name__ == "__main__":
    unittest.main()
