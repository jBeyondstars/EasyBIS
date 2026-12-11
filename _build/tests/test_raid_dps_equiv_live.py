"""Verify all published sub-1-DPS choices through the installed addon's regular views."""
import unittest

from test_addon import Game, lupa
import raid_dps_outfits as outfits


@unittest.skipIf(lupa is None, "lupa not installed")
class InstalledEquivalences(unittest.TestCase):
    def check_run_view(self, ns, model, drops_for, slot, rank, group, label):
        primary = group.reference[group.position]
        expected = {primary, *group.alternatives}
        pieces = {(p.id, p.suffix or 0): p for p in model.rows.values() if p.slot == slot}

        # The grid includes the "elsewhere" column. Only the run entries require a drop in this tab.
        self.assertTrue(expected <= pieces.keys())
        for key in expected:
            piece = pieces[key]
            self.assertTrue(piece.raidTie and piece.raidMeasured and not piece.raidEstimate)
            self.assertEqual(ns.Ladders.RaidRank(piece, piece.best), label)
            self.assertEqual(bool(piece.best), key == primary)
            if piece.best:
                self.assertEqual(piece.rank, rank)
            self.assertEqual(piece.source.category, ns.Sources.Describe(key[0]).category)
            routes = {(d.run, d.encounter or d.boss) for d in (drops_for(key[0]) or {}).values()}
            self.assertEqual(set((piece.runs or {}).keys()), {run for run, _ in routes})
            listed = {(run.key, d.encounter or d.boss) for run in model.runs.values()
                      for e in run.entries.values() if e.piece.id == key[0] and (e.piece.suffix or 0) == key[1]
                      for d in e.drops.values()}
            self.assertEqual(listed, routes)

    def test_equipped_choices_items_character_sources_and_tooltip_in_both_languages(self):
        catalog = outfits.equivalences()
        self.assertTrue(catalog)
        for locale, label in (("enUS", "Tied BiS"), ("frFR", "BiS ex æquo")):
            g = Game(locale=locale)
            ns = g.ns
            ns.SetPhase(ns, 1)
            ns.SetOption(ns, "listAlts", False)
            ns.SetOption(ns, "alternatives", False)
            for (cls, spec), groups in catalog.items():
                for group in groups:
                    with self.subTest(locale=locale, cls=cls, spec=spec, side=group.side, pos=group.position):
                        ns.SetSide(ns, group.side)
                        slot = outfits.SLOTS[group.position]
                        rank = outfits.POSITIONS[slot].index(group.position) + 1
                        expected = {group.reference[group.position], *group.alternatives}
                        state = g.lua.table_from({"class": cls, "spec": spec, "list": "pve", "slot": slot})
                        slots = ns.Ladders.For(cls, spec, "pve")
                        worn = []
                        for loc in outfits.POSITIONS:
                            for i in range(len(outfits.POSITIONS[loc])):
                                p = slots[loc].best[i + 1]
                                worn.append((p.id, p.suffix or 0) if p else (0, 0))
                        self.assertEqual(tuple(worn), group.reference)
                        rows = {(r.id, r.suffix or 0): r for r in ns.Rows.Items(state, False)[0].values()
                                if r.kind == "item" and r.raidTie}
                        self.assertTrue(expected <= rows.keys())
                        for key in expected:
                            row = rows[key]
                            self.assertTrue(row.bis and row.raidMeasured and not row.raidEstimate)
                            self.assertEqual(ns.Ladders.RaidRank(row, True), label)
                            hits = [h for h in ns.Index.ForItem(key[0]).values()
                                    if h["class"] == cls and h.spec == spec and h.list == "pve"
                                    and h.slot == slot and (h.suffix or 0) == key[1]]
                            self.assertTrue(any(h.bis and h.raidTie and ns.Ladders.RaidRank(h, h.bis) == label
                                                for h in hits))
                            class_name = ns.ClassName(cls)
                            spec_name = ns.SpecName(ns.Index.SpecName(cls, spec))
                            matching = [right for left, right in g.lines(key[0])
                                        if (name := left.removeprefix(ns.ClassIcon(cls) + " ")) == class_name
                                        or (name.startswith(class_name + " ")
                                            and spec_name in name[len(class_name) + 1:].split(", "))]
                            self.assertTrue(any(label in right for right in matching), (key, matching))
                        cell = next(c for c in ns.Rows.Character(state).values() if c.slot == slot and c.rank == rank)
                        self.assertEqual((cell.id, cell.suffix or 0), group.reference[group.position])
                        self.assertEqual(ns.Ladders.RaidRank(cell, True), label)
                        self.assertEqual(set(cell.ties.values()), {i for i, _ in group.alternatives})
                        self.check_run_view(ns, ns.Dungeons.For(state), ns.Sources.Runs, slot, rank, group, label)
                        self.check_run_view(ns, ns.Raids.For(state), ns.Raids.Drops, slot, rank, group, label)
