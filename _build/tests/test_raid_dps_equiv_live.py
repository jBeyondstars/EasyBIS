"""Verify all published sub-1-DPS choices through the installed addon's regular views."""
import unittest

from test_addon import Game, lupa
import raid_dps_outfits as outfits


@unittest.skipIf(lupa is None, "lupa not installed")
class InstalledEquivalences(unittest.TestCase):
    @staticmethod
    def worn(slots):
        pieces = (slots[slot].best[rank] for slot, positions in outfits.POSITIONS.items()
                  for rank in range(1, len(positions) + 1))
        return tuple((p.id, p.suffix or 0) if p else (0, 0) for p in pieces)

    @staticmethod
    def tooltip_ranks(game, key, cls, spec):
        ns = game.ns
        class_name = ns.ClassName(cls)
        spec_name = ns.SpecName(ns.Index.SpecName(cls, spec))
        return [right for left, right in game.lines(key[0])
                if (name := left.removeprefix(ns.ClassIcon(cls) + " ")) == class_name
                or (name.startswith(class_name + " ") and spec_name in name[len(class_name) + 1:].split(", "))]

    def check_inactive(self, game, state, group, label, active):
        ns, slot = game.ns, state.slot
        rank = outfits.POSITIONS[slot].index(group.position) + 1
        allowed = {key for current in active if outfits.SLOTS[current.position] == slot
                   for key in (current.reference[current.position], *current.alternatives)}
        absent = {group.reference[group.position], *group.alternatives} - allowed
        views = (ns.Rows.Items(state, False)[0], ns.Dungeons.For(state).rows, ns.Raids.For(state).rows)
        for rows in views:
            for row in rows.values():
                if row.slot == slot and (row.id, row.suffix or 0) in absent:
                    self.assertFalse(row.raidTie)
        cell = next(c for c in ns.Rows.Character(state).values() if c.slot == slot and c.rank == rank)
        if not any(other.position == group.position for other in active):
            self.assertFalse(cell.raidTie)
            self.assertNotEqual(ns.Ladders.RaidRank(cell, True), label)
        for key in absent:
            hits = [h for h in ns.Index.ForItem(key[0]).values()
                    if h["class"] == state["class"] and h.spec == state.spec and h.list == "pve"]
            self.assertFalse(any(h.raidTie and h.slot == slot and (h.suffix or 0) == key[1] for h in hits))
            # Item-ID tooltips combine slots and suffixes. A separate live proof may still justify their label.
            if not any(item[0] == key[0] for other in active
                       for item in (other.reference[other.position], *other.alternatives)):
                self.assertFalse(any(label in text for text in
                                     self.tooltip_ranks(game, key, state["class"], state.spec)))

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
            verified = set()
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
                        worn = self.worn(slots)
                        if worn != group.reference:
                            active = [other for other in groups if other.side == group.side and other.reference == worn]
                            self.check_inactive(g, state, group, label, active)
                            continue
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
                            matching = self.tooltip_ranks(g, key, cls, spec)
                            self.assertTrue(any(label in right for right in matching), (key, matching))
                        cell = next(c for c in ns.Rows.Character(state).values() if c.slot == slot and c.rank == rank)
                        self.assertEqual((cell.id, cell.suffix or 0), group.reference[group.position])
                        self.assertEqual(ns.Ladders.RaidRank(cell, True), label)
                        self.assertEqual(set(cell.ties.values()), {i for i, _ in group.alternatives})
                        self.check_run_view(ns, ns.Dungeons.For(state), ns.Sources.Runs, slot, rank, group, label)
                        self.check_run_view(ns, ns.Raids.For(state), ns.Raids.Drops, slot, rank, group, label)
                        verified.update((cls, spec, group.side, slot, group.reference[group.position], peer)
                                        for peer in group.alternatives)
            # With Persuader, only Alliance's new belt interval fits inside ±1 DPS.
            self.assertIn(("WARRIOR", 2, "a", "waist", (278616, 0), (279497, 0)), verified)
            self.assertNotIn(("WARRIOR", 2, "h", "waist", (278303, 0), (279497, 0)), verified)
            for side in "ah":
                for ring in (20682, 278395):
                    self.assertIn(("WARLOCK", 3, side, "finger", (275982, 0), (ring, 0)), verified)

    def test_a_proof_for_a_different_suffix_never_labels_the_live_outfit(self):
        group = next(row for row in outfits.equivalences()["WARRIOR", 2]
                     if row.side == "a" and outfits.SLOTS[row.position] == "waist"
                     and row.reference[row.position] == (278616, 0))
        head, suffix = group.reference[0]
        changed = ((head, suffix + 1), *group.reference[1:])

        def alter_proof(ns):
            text = ns.data.lists["WARRIOR"]
            prefix = "Q\t2\tpve\ta\t"
            original = prefix + outfits.encode(group.reference) + f" {group.position + 1} "
            self.assertEqual(text.count(original), 1)
            replacement = prefix + outfits.encode(changed) + f" {group.position + 1} "
            ns.data.lists["WARRIOR"] = text.replace(original, replacement)

        game = Game(prepare=alter_proof)
        ns = game.ns
        ns.SetPhase(ns, 1)
        ns.SetSide(ns, "a")
        ns.SetOption(ns, "listAlts", False)
        ns.SetOption(ns, "alternatives", False)
        self.assertEqual(self.worn(ns.Ladders.For("WARRIOR", 2, "pve")), group.reference)
        state = game.lua.table_from({"class": "WARRIOR", "spec": 2, "list": "pve", "slot": "waist"})
        self.check_inactive(game, state, group, "Tied BiS", [])
