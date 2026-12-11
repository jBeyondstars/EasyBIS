import unittest
from test_addon import Game, lupa, strip_colors


@unittest.skipIf(lupa is None, "lupa is not installed")
class RaidMeasuredUITests(unittest.TestCase):
    def test_pve_and_pvp_tooltip_ranks_merge_when_the_player_sees_the_same_label(self):
        for locale, pve, pvp, estimated, tied, measured_alt in (
            ("enUS", "PvE", "PvP", "Est. BiS", "Tied BiS", "Sim. alt."),
            ("frFR", "JcE", "JcJ", "BiS estimé", "BiS ex æquo", "Alt. simulée"),
        ):
            game = Game(locale=locale)
            ns = game.ns
            ns.SetOption(ns, "altTooltipRanks", False)
            pve_hit = game.lua.table_from({"class": "MAGE", "spec": 2, "list": "pve", "bis": True})
            pvp_hit = game.lua.table_from({"class": "MAGE", "spec": 2, "list": "pvp", "bis": True})
            hits = game.lua.table_from([pve_hit, pvp_hit])
            ns.Index.ForItem = lambda _: hits
            for measured, estimate, tie, best, expected in (
                (True, False, False, True, "BiS"),
                (False, True, False, True, f"{estimated} {pve} · BiS {pvp}"),
                (True, False, True, True, f"{tied} {pve} · BiS {pvp}"),
                (True, False, False, False, f"{measured_alt} {pve} · Alt {pvp}"),
            ):
                with self.subTest(locale=locale, expected=expected):
                    pve_hit.raidMeasured, pve_hit.raidEstimate, pve_hit.raidTie = measured, estimate, tie
                    pve_hit.bis = pvp_hit.bis = best
                    self.assertEqual([text for _, text in game.lines(990001)], [expected])

    def test_ordinal_rows_follow_phase_and_have_no_numeric_gaps(self):
        def inject(ns):
            ns.data.lists.SHAMAN = (
                "S\t2\tEnhancement\tMelee DPS\t2h\nL\t2\tpve\tmain\t1263:4500:t 279260:4000:t\n"
                "F\t2\tpve\tmain\traid:h\t278669:4500:ty1 279260:4500:t 280206:4000:tz1 1263:3500:ty")
        for locale in ("enUS", "frFR"):
            g = Game(cls="SHAMAN", spec=("SHAMAN", 2), faction="Horde", locale=locale,
                     saved="EasyBISDB={altCount=6}", prepare=inject)
            ns = g.ns
            ns.Browser.Open()
            ns.Browser.ShowSlot("main", "pve")
            rows = {r.id: r for r in ns.Browser.window.rowData.values() if r.id}
            self.assertTrue(rows[278669].bis and rows[278669].raidMeasured)
            self.assertTrue(rows[280206].raidEstimate)
            for item in (278669, 279260, 280206, 1263):
                self.assertFalse(rows[item].tie)
                self.assertIsNone(rows[item].ratio)
                self.assertIsNone(rows[item].gap)
            labels = {f.data.id: strip_colors(f.rank.text) for f in ns.Browser.window.rows.values()
                      if f.data and f.data.id}
            self.assertEqual(labels[278669], "BiS")
            self.assertEqual(labels[1263], "Sim. alt." if locale == "enUS" else "Alt. simulée")
            self.assertEqual(labels[280206], "Est. alt." if locale == "enUS" else "Alt. estimée")
            self.assertIn(("<classicon-shaman> Shaman", "BiS " + ns.ListName("pve")), g.lines(278669))
            ns.Browser.ItemTooltip(ns.Browser.window, rows[278669])
            self.assertIn(ns.L.RAID_MEASURED_NOTE, [line[1] for line in g.lua.globals().GameTooltip.lines.values()])
            ns.Browser.ShowRaids()
            targets = {e.piece.id: e.piece for raid in ns.DungeonView.view.model.runs.values() for e in raid.entries.values()}
            self.assertTrue(targets[278669].raidMeasured)
            for phase in (0, 9):
                ns.SetPhase(ns, phase)
                self.assertEqual(ns.Ladders.For("SHAMAN", 2, "pve").main.best[1].id, 1263)
