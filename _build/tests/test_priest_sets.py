"""Priest scenarios must match the full reviewed loadouts, including weapons and rings."""

import csv
from pathlib import Path
import unittest

from test_addon import Game, lupa

REPORT = (
    Path(__file__).resolve().parents[2]
    / "docs/audit-forever/t1-pretre-2026-12-17-controle.csv"
)


def card(group, value):
    """The card of that choice, None when it is not shown."""
    for button in group.cards.values():
        if button.IsShown(button) and button.card.value == value:
            return button


def selected(group):
    return [
        b.card.value for b in group.cards.values() if b.IsShown(b) and b.selected
    ]


def tooltip(game, button):
    """The lines a card's tooltip shows, a pair of columns as one text."""
    game.stub.run(button, "OnEnter")
    tip = game.lua.globals().GameTooltip
    lines = [tip.GetText(tip)] + [
        ": ".join(line.values()) for line in tip.lines.values()
    ]
    game.stub.run(button, "OnLeave")
    return "\n".join(text for text in lines if text)


def signature(ns, slots):
    return [
        p.id if p else 0
        for slot in ns.SLOTS.values()
        for p in (list(slots[slot].best.values()) or [None])
    ]


@unittest.skipIf(lupa is None, "lupa is not installed")
class PriestSets(unittest.TestCase):
    def test_exact_winners_across_filters(self):
        with REPORT.open(encoding="utf-8-sig") as file:
            rows = list(csv.DictReader(file, delimiter=";"))
        for locale in ("enUS", "frFR"):
            best = {}
            game = Game(cls="PRIEST", locale=locale)
            ns = game.ns
            ns.SetPhase(ns, 1)
            game.lua.execute(
                "C_QuestLog={IsQuestFlaggedCompleted=function(q) return q==96411 and unlock end}"
            )
            for spec in (1, 2):
                state = game.lua.table_from(
                    {"class": "PRIEST", "spec": spec, "list": "pve"}
                )
                for side in "ah":
                    ns.SetSide(ns, side)
                    for key in ("staff", "insight", "shortStaff", "shortInsight"):
                        if spec == 1 and key.startswith("short"):
                            continue
                        conditions = [
                            "Discipline" if spec == 1 else "Sacré",
                            "Alliance" if side == "a" else "Horde",
                            "Bâton"
                            if key.lower().endswith("staff")
                            else "Clairvoyance",
                            "2 soins" if key.startswith("short") else "soutenu",
                        ]
                        trials = {
                            r["ID en ordre WoWSims"]: float(r["HPS bruts"])
                            for r in rows
                            if list(r.values())[:4] == conditions
                        }
                        ns.Ladders.SetPriestChoice(spec, key)
                        worn = signature(ns, ns.Ladders.For("PRIEST", spec, "pve"))
                        # One outfit for both factions: the best measured, or within half a percent of it.
                        self.assertGreater(
                            trials[" ".join(map(str, worn))],
                            0.995 * max(trials.values()),
                            conditions,
                        )
                        best[conditions[0], side, conditions[3], conditions[2]] = trials[
                            " ".join(map(str, worn))
                        ]
                        expected = worn
                        for unlock in (False, True):
                            game.lua.globals().unlock = unlock
                            slots = ns.Ladders.For("PRIEST", spec, "pve")
                            self.assertEqual(signature(ns, slots), expected, conditions)
                            self.assertEqual(slots.twoHand, expected[15] == 0)
                            self.assertEqual(
                                ns.Browser.ScoreInfo("PRIEST", spec, "pve")[3],
                                ns.L.PRIEST_COMPARE,
                            )
                            cells = list(ns.Rows.Character(state).values())
                            self.assertCountEqual(
                                [cell.id for cell in cells if cell.id],
                                [i for i in expected if i],
                            )
                            self.assertFalse(any(len(cell.ties) for cell in cells))
                            self.assertEqual(
                                slots.main.best[1].healingChoice,
                                "throughput" if slots.twoHand else "regen",
                            )
                            for alts in (False, True):
                                shown, _ = ns.Rows.Items(state, alts)
                                items = [r for r in shown.values() if r.kind == "item"]
                                self.assertEqual(
                                    [r.id for r in items if r.bis],
                                    [i for i in expected if i],
                                )
                                self.assertEqual(
                                    len(items), len({(r.slot, r.id) for r in items})
                                )
                                self.assertFalse(
                                    any(r.gap is not None or r.tie for r in items)
                                )
                                self.assertTrue(
                                    any(r.bisContext == "standalone" for r in items)
                                )

            for (spec, side, fight, weapon), value in best.items():
                if weapon == "Bâton":
                    staff_first = (spec, side, fight) == ("Sacré", "h", "soutenu")
                    other = best[spec, side, fight, "Clairvoyance"]
                    self.assertEqual(value > other, staff_first, (spec, side, fight))

    def test_atomic_fallback_and_persistence(self):
        game = Game(
            cls="PRIEST",
            spec=("PRIEST", 2),
            locale="frFR",
            saved='EasyBISCharDB={priestSets={[1]="insight",[2]="shortStaff"}}',
        )
        ns = game.ns
        ns.SetPhase(ns, 1)
        ns.SetSide(ns, "a")
        ns.Browser.Open()
        menu = ns.Browser.window.outfits
        self.assertTrue(menu.IsShown(menu))
        self.assertEqual(ns.Ladders.For("PRIEST", 1, "pve").priestSet, "noHead")
        self.assertEqual(ns.Ladders.For("PRIEST", 2, "pve").priestSet, "virtuous")
        self.assertIsNone(ns.Ladders.For("PRIEST", 3, "pve").priestSet)
        self.assertIsNone(ns.Ladders.For("PRIEST", 2, "pvp").priestSet)
        ns.SetOption(ns, "unsourced", True)
        ns.SetPvPRewards(ns, "pve", True)
        self.assertEqual(ns.Ladders.For("PRIEST", 2, "pve").priestSet, "virtuous")
        self.assertEqual(ns.Ladders.For("PRIEST", 1, "pve").priestSet, "noHead")
        ns.SetOption(ns, "seenOnly", True)
        slots = ns.Ladders.For("PRIEST", 2, "pve")
        self.assertTrue(slots.priestSetUnavailable)
        self.assertEqual(selected(menu), ["standard"])
        blocked = card(menu, "shortStaff")
        self.assertTrue(blocked.card.blocked)
        self.assertIn(ns.L.PRIEST_SEEN_ONLY, tooltip(game, blocked))
        game.stub.run(blocked, "OnClick")
        self.assertEqual(ns.Ladders.PriestChoice(2, ns.char.priestSets), "shortStaff")
        flt = ns.Filter()
        flt.priestSets = None
        base = ns.Ladders.Compute(ns.Ladders.Decode("PRIEST"), 2, "pve", flt)
        self.assertEqual(signature(ns, base), signature(ns, slots))
        ns.SetOption(ns, "seenOnly", False)
        self.assertEqual(ns.Ladders.For("PRIEST", 2, "pve").priestSet, "virtuous")
        ns.SetOption(ns, "unsourced", False)
        ns.SetPvPRewards(ns, "pve", False)
        ns.SetPhase(ns, 0)
        self.assertFalse(menu.IsShown(menu))
        self.assertIsNone(ns.Ladders.For("PRIEST", 2, "pve").priestSet)
        ns.SetPhase(ns, 1)
        ns.Ladders.SetPriestChoice(2, "standard")
        self.assertEqual(ns.Ladders.For("PRIEST", 2, "pve").legs.best[1].id, 280915)
        self.assertEqual(ns.Ladders.For("PRIEST", 1, "pve").priestSet, "noHead")
        self.assertEqual(selected(menu), ["standard"])
        self.assertIn(ns.L.PRIEST_DEFAULT, tooltip(game, card(menu, "standard")))

    def test_holy_cards_with_pvp_rewards_and_current_rank_cap(self):
        for faction in ("Alliance", "Horde"):
            game = Game(
                cls="PRIEST",
                spec=("PRIEST", 2),
                faction=faction,
                saved="EasyBISDB={availableNow=true,altCount=6,listAlts=true,"
                "seenOnly=false,pvpRewards={pve=true,pvp=true}}",
            )
            ns = game.ns
            ns.SetPhase(ns, 1)
            ns.Browser.Open()
            window = ns.Browser.window
            menu = window.outfits

            def displayed():
                return [
                    (r.slot, r.id)
                    for r in window.rowData.values()
                    if r.kind == "item" and r.bis
                ]

            standard = displayed()
            firsts = ["insight", "staff"] if faction == "Alliance" else ["staff", "insight"]
            self.assertEqual(
                [b.card.value for b in menu.cards.values()],
                ["standard", *firsts, "shortInsight", "shortStaff"],
            )
            self.assertEqual(
                [b.card.value for b in menu.cards.values() if b.best.IsShown(b.best)],
                [firsts[0], "shortInsight"],
            )
            for choice, chest, hands, main, off in (
                ("staff", 280912, 280913, 278664, None),
                ("insight", 280912, 280913, 278551, 19312),
                ("shortStaff", 226945, 280913, 278664, None),
                ("shortInsight", 226945, 280913, 278551, 19312),
                ("standard", None, None, None, None),
            ):
                game.stub.run(card(menu, choice), "OnClick")
                self.assertEqual(selected(menu), [choice])
                self.assertTrue(ns.PvPRewards(ns, "pve"))
                self.assertTrue(ns.GetOption(ns, "availableNow"))
                if choice == "standard":
                    self.assertEqual(displayed(), standard)
                    continue
                slots = ns.Ladders.For("PRIEST", 2, "pve")
                self.assertIsNotNone(slots.priestSet)
                self.assertEqual(
                    [i for _, i in displayed()], [i for i in signature(ns, slots) if i]
                )
                ids = dict(displayed())
                self.assertEqual(
                    (ids["chest"], ids["hands"], ids["main"], ids.get("off")),
                    (chest, hands, main, off),
                )
                text = tooltip(game, card(menu, choice))
                for item in (chest, hands, main, off):
                    if item:
                        self.assertIn(ns.Items.Name(item), text)
                if choice == "insight":
                    self.assertGreater(
                        window.scroll.GetVerticalScroll(window.scroll), 0
                    )

    def test_browser_and_tooltip_change_together(self):
        game = Game(cls="PRIEST", spec=("PRIEST", 1))
        ns = game.ns
        ns.SetPhase(ns, 1)
        ns.Browser.Open()
        menu = ns.Browser.window.outfits

        def contexts(item):
            return [
                r.bisContext
                for r in (ns.Index.ForItem(item) or {}).values()
                if r["class"] == "PRIEST" and r.spec == 1 and r.list == "pve"
            ]

        # The raid legs lead, the crafted ones of the same name are the alternative.
        self.assertEqual(contexts(280915), ["set"])
        self.assertEqual(contexts(273924), [None])
        self.assertEqual(contexts(280912), [])
        game.stub.run(card(menu, "staff"), "OnClick")
        self.assertEqual(contexts(280912), ["set"])
        self.assertIn(ns.L.PRIEST_noHead, tooltip(game, card(menu, "staff")))
        self.assertEqual(contexts(20717), ["standalone"])
        ns.Ladders.SetPriestChoice(1, "standard")
        self.assertNotIn("set", contexts(280912))
        self.assertEqual(contexts(280915), ["set"])


if __name__ == "__main__":
    unittest.main()
