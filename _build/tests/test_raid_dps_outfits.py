import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

BUILD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BUILD), str(BUILD / "tests")]
import fdb  # noqa: E402
import ladders  # noqa: E402
import luaout  # noqa: E402
import raid_dps_outfits as outfits  # noqa: E402
from test_addon import Game, lupa  # noqa: E402


def item(number, score=100, **flags):
    return ladders.Entry(number, score, "", None, True, False, False, False, False, False, None, **flags)


def change(ref, changes):
    result = list(ref)
    for pos, value in changes.items():
        result[pos] = (value, 0) if isinstance(value, int) else value
    return tuple(result)


@unittest.skipIf(lupa is None, "lupa not installed")
class DPSOutfitProjection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = fdb.load(BUILD / "cache/ForeverDB")

    def setUp(self):
        self.slots = {s: ladders.OptionLadder([]) for s in outfits.POSITIONS}
        for i, slot in enumerate(outfits.SLOTS):
            self.slots[slot].append(item(100 + i, 100 - i))
        self.ref = tuple((100+i, 0) for i in range(17))

    def evaluate(self, trials, *, side="a", phase=1, mode="pve", rewards=False, seen=False, unsourced=False, count=2):
        self.slots["head"].dps_outfits = trials
        modes = {k: self.slots if k == "pve" else {s: list(rows) for s, rows in self.slots.items()}
                 for k in ladders.MODES}
        with patch("specs.order", return_value=[2]):
            block = luaout.lists_file(self.db, {"WARRIOR": {2: modes}}).split("WARRIOR = [==[\n", 1)[1].split("\n]==]", 1)[0]
        def inject(ns):
            ns.data.lists.WARRIOR = block
        game = Game(cls="WARRIOR", spec=("WARRIOR", 2), prepare=inject)
        ns = game.ns
        ns.SetSide(ns, side)
        ns.SetPhase(ns, phase)
        ns.SetPvPRewards(ns, mode, rewards)
        ns.SetOption(ns, "unsourced", unsourced)
        ns.SetOption(ns, "seenOnly", seen)
        ns.SetAlternatives(ns, count)
        lua = ns.Ladders.For("WARRIOR", 2, mode)
        py = ladders.visible_slots(modes[mode], (side, unsourced, seen, phase, rewards, None))
        signature, worn = outfits.equipped(py, side)
        marks = {i for i, e in enumerate(worn) if e and e.raid_measured}
        actual, lua_marks = [], set()
        for slot, pos in outfits.POSITIONS.items():
            for n, i in enumerate(pos, 1):
                pick = lua[slot].best[n]
                actual.append((pick.id, pick.suffix or 0) if pick else (0, 0))
                if pick and pick.raidMeasured:
                    lua_marks.add(i)
                    self.assertFalse(pick.raidEstimate)
                    self.assertTrue(ns.Ladders.HasFlag(pick.entry, "y"))
                    self.assertFalse(ns.Ladders.IsTie(lua[slot], pick))
        self.assertEqual(tuple(actual), signature)
        self.assertEqual(lua_marks, marks)
        return signature, marks, lua, game

    def test_chain_applies_only_the_final_certified_positions_and_clears_the_losing_item(self):
        self.slots["chest"].extend([item(204, 20, raid_estimate=True), item(304, 10, raid_estimate=True)])
        mid, win = change(self.ref, {4: 204}), change(self.ref, {4: 304})
        trials = [outfits.Outfit("a", self.ref, mid, (4,)), outfits.Outfit("a", mid, win, (4,)),
                  outfits.Outfit("a", win, win, (7,))]
        actual, marks, result, game = self.evaluate(trials, count=6)
        self.assertEqual((actual, marks), (win, {4, 7}))
        self.assertFalse(next(p for p in result.chest.alts.values() if p.id == 204).raidMeasured)
        hits = [h for h in game.ns.Index.ForItem(304).values() if h["class"] == "WARRIOR" and h.spec == 2 and h.list == "pve"]
        self.assertTrue(any(h.bis and h.raidMeasured for h in hits))
        for options in ({"side": "h"}, {"phase": 0}, {"phase": 9}, {"mode": "pvp"}):
            self.assertEqual(self.evaluate(trials, **options)[:2], (self.ref, set()))

    def test_pending_estimate_requires_its_exact_replay(self):
        self.slots["legs"].append(item(208, 40, raid_estimate=True, alternative_only=True))
        win = change(self.ref, {8: 208})
        proof = outfits.Outfit("a", self.ref, win, (), (8,))
        actual, marks, lua, _ = self.evaluate([proof])
        self.assertEqual((actual, marks), (win, set()))
        self.assertTrue(lua.legs.best[1].raidEstimate)
        self.assertNotIn("b", lua.legs.best[1].entry.flags)
        for options in ({"side": "h"}, {"rewards": True}, {"mode": "pvp"}, {"phase": 0}):
            self.assertEqual(self.evaluate([proof], **options)[0], self.ref)
        self.slots["legs"][-1] = item(208, 40, alternative_only=True)
        self.assertEqual(self.evaluate([proof])[0], self.ref)

    def test_installed_review_winners_are_provisional_on_both_factions(self):
        game = Game()
        ns = game.ns
        ns.SetPhase(ns, 1)
        review = json.loads((BUILD / "corrections/phase1_review_20261212.json").read_bytes())
        self.assertEqual(len(review["outfits"]), 33)
        for trial in review["outfits"]:
            cls, spec, side = trial["profile"].split("-")
            with self.subTest(profile=trial["profile"]):
                ns.SetSide(ns, side)
                slots = ns.Ladders.For(cls, int(spec), "pve")
                for i, slot in enumerate(outfits.SLOTS):
                    pick = slots[slot].best[1 + outfits.POSITIONS[slot].index(i)]
                    self.assertEqual((pick.id, pick.suffix or 0) if pick else (0, 0),
                                     (trial["winner"][i], trial["winnerSuffixes"][i]), slot)
                    if i in trial["provisional"]:
                        self.assertTrue(pick.raidEstimate, slot)
                        self.assertFalse(pick.raidMeasured, slot)

    def test_atomic_two_hander_and_ring_pair_respect_filters_suffixes_and_unique_limits(self):
        from dataclasses import replace
        self.slots["main"].append(replace(item(214, 10), two_hand=True, seen=False))
        self.slots["finger"].extend([replace(item(210, 8), suffix=42, random=True), item(211, 7)])
        win = change(self.ref, {10: (210, 42), 11: 211, 14: 214, 15: 0})
        proof = outfits.Outfit("a", self.ref, win, (10, 11, 14, 15))
        self.assertEqual(self.evaluate([proof], seen=True)[:2], (self.ref, set()))
        actual, marks, lua, _ = self.evaluate([proof])
        self.assertEqual((actual, marks), (win, {10, 11, 14}))
        self.assertTrue(lua.twoHand)
        self.assertEqual(lua.main.other[1].id, 114)
        self.assertEqual(lua.finger.best[2].pairedWith, 210)
        bad = outfits.Outfit("a", self.ref, change(win, {10: (210, 43)}), proof.positions)
        self.assertEqual(self.evaluate([bad])[:2], (self.ref, set()))
        self.slots["finger"][-2:] = [replace(e, limit="TestCategory") for e in self.slots["finger"][-2:]]
        self.assertEqual(self.evaluate([proof])[:2], (self.ref, set()))

    def test_expanding_the_measured_candidate_pool_disables_a_path_even_with_identical_reference(self):
        from dataclasses import replace
        self.slots["head"].extend([item(200, 15, pvp=True), replace(item(300, 10), unsourced=True), item(400, 18)])
        win = change(self.ref, {0: 400})
        proof = outfits.Outfit("a", self.ref, win, (0,))
        self.assertEqual(self.evaluate([proof], seen=True)[:2], (win, {0}))
        for filters in ({"rewards": True}, {"unsourced": True}, {"seen": True, "rewards": True}):
            self.assertEqual(self.evaluate([proof], **filters)[:2], (self.ref, set()))

    def test_reference_winner_without_change_still_requires_all_seventeen_ids(self):
        wrong = change(self.ref, {2: 1002})
        proofs = [outfits.Outfit("a", wrong, wrong, (14,)), outfits.Outfit("a", self.ref, self.ref, (3,))]
        self.assertEqual(self.evaluate(proofs)[:2], (self.ref, {3}))

    def test_equivalent_items_keep_one_equipped_goal_and_both_labels_when_alternatives_are_hidden(self):
        self.slots["wrist"].extend([item(305, 18), item(205, 17, raid_estimate=True)])
        self.slots["head"].dps_equivalences = [outfits.Equivalence("a", self.ref, 5, ((205, 0),))]
        _, marks, result, game = self.evaluate([], count=1)
        self.assertEqual(marks, {5})
        ns = game.ns
        wrist = result.wrist
        self.assertEqual([p.id for p in ns.Ladders.DisplayPicks(wrist, False).values()], [105, 205])
        self.assertEqual([p.id for p in ns.Ladders.DisplayPicks(wrist, True).values()], [105, 205, 305])
        for pick in (wrist.best[1], wrist.raidPeers[1]):
            self.assertTrue(pick.raidTie and pick.raidMeasured and not pick.raidEstimate)
        ns.SetOption(ns, "listAlts", False)
        hit, = [h for h in ns.Index.ForItem(205).values() if h["class"] == "WARRIOR" and h.spec == 2 and h.list == "pve"]
        self.assertTrue(hit.bis and hit.raidTie)
        state = game.lua.table_from({"class": "WARRIOR", "spec": 2, "list": "pve"})
        for owned, goal in ((False, 105), (True, 205)):
            game.stub.itemCounts[205] = int(owned)
            pieces = [p for p in ns.Dungeons.For(state).rows.values() if p.slot == "wrist"]
            self.assertEqual({p.id for p in pieces}, {105, 205})
            self.assertEqual([p.id for p in pieces if p.best], [goal])
            self.assertTrue(all(p.raidTie for p in pieces))
        for filters in ({"side": "h"}, {"phase": 0}, {"phase": 9}, {"rewards": True}, {"mode": "pvp"}):
            self.assertFalse(self.evaluate([], **filters)[2].wrist.raidPeers)

    def test_equivalent_ring_keeps_its_partner_and_requires_the_exact_outfit(self):
        self.slots["finger"].append(item(211, 15))
        tie = outfits.Equivalence("a", self.ref, 11, ((211, 0),))
        self.slots["head"].dps_equivalences = [tie]
        _, marks, result, game = self.evaluate([])
        self.assertEqual(marks, {11})
        self.assertFalse(result.finger.best[1].raidTie)
        self.assertTrue(game.ns.Ladders.IsTie(result.finger, result.finger.raidPeers[1]))
        self.slots["head"].insert(0, item(300, 150))
        self.assertFalse(self.evaluate([])[2].finger.raidPeers)

    def test_move_to_a_stronger_provisional_piece_retracts_prior_outfit_marks(self):
        self.slots["trinket"].append(item(213, 2))
        old = change(self.ref, {3: 303})
        win = change(old, {13: 213})
        self.slots["back"].append(item(303, 4))
        before = outfits.Outfit("a", self.ref, old, (3, 10))
        revised = outfits.Outfit("a", old, win, (), (3, 10, 13))
        got, marks, result, _ = self.evaluate([before, revised])
        self.assertEqual((got, marks), (win, set()))
        for pick in (result.back.best[1], result.finger.best[1], result.trinket.best[2]):
            self.assertTrue(pick.raidEstimate)
            self.assertFalse(pick.raidMeasured)

    def test_equivalence_export_rejects_an_interval_touching_a_boundary_or_the_wrong_equipped_item(self):
        primary = self.ref[5][0]
        alternative = {"id": 205, "suffix": 0, "delta": 0.3, "lower": -0.5, "upper": 0.8, "n": 2000}
        row = {"profile": "WARRIOR-1-h", "position": 5, "reference": [i for i, _ in self.ref],
               "primary": primary, "alternatives": [alternative]}
        with tempfile.TemporaryDirectory() as tmp, patch.object(outfits, "FILE", Path(tmp) / "outfits.json"):
            self.addCleanup(outfits.equivalences.cache_clear)
            path = Path(tmp) / "raid_dps_equiv_warrior.json"
            for record in (dict(row, alternatives=[dict(alternative, lower=-1)]),
                           dict(row, alternatives=[dict(alternative, upper=1)]), dict(row, primary=primary+1)):
                path.write_text(json.dumps({"plan": "test", "alpha": 0.05, "margin": 1, "equivalences": [record]}))
                outfits.equivalences.cache_clear()
                with self.assertRaisesRegex(ValueError, "Invalid equivalence"):
                    outfits.equivalences()

    def test_shadow_neck_keeps_ring_ties_only_on_the_certified_final_outfit(self):
        ref = [i for i, _ in self.ref]
        old = dict(profile="PRIEST-3-a", reference=ref, position=11, primary=ref[11],
                   companion=ref[10], alternatives=[dict(id=211, delta=0, lower=-0.2, upper=0.2, n=2000)])
        neck = dict(old, position=1, primary=ref[1], alternatives=[dict(id=201, delta=0, lower=-0.3, upper=0.3, n=2000)])
        del neck["companion"]
        with tempfile.TemporaryDirectory() as tmp, patch.object(outfits, "FILE", Path(tmp) / "outfits.json"):
            self.addCleanup(outfits.equivalences.cache_clear)
            protocol = dict(alpha=0.05, margin=1, plan="verified")
            previous = outfits.FILE.with_name("raid_dps_equiv_nonwar.json")
            previous.write_text(json.dumps(dict(protocol, equivalences=[old])))
            for changed in (False, True):
                final = list(ref)
                if changed:
                    final[1] = 900
                latest = dict(neck, reference=final, primary=final[1])
                shadow = dict(protocol, changedProfiles=["PRIEST-3-a"] if changed else [], equivalences=[latest])
                outfits.FILE.write_text(json.dumps(dict(shadowNecks=shadow)))
                outfits.equivalences.cache_clear()
                verified = outfits.equivalences()["PRIEST", 3]
                self.assertEqual({e.position for e in verified}, {1} if changed else {1, 11})

    def test_artisan_limit_blocks_the_entire_swap_and_an_unmarked_companion_never_gets_a_measurement(self):
        from dataclasses import replace
        self.slots["shoulder"][0] = replace(self.slots["shoulder"][0], limit="ArtisansTier")
        self.slots["feet"].append(replace(item(209, 10), limit="ArtisansTier"))
        impossible = change(self.ref, {9: 209})
        self.assertEqual(self.evaluate([outfits.Outfit("a", self.ref, impossible, (9,))])[:2], (self.ref, set()))
        self.slots["main"].append(replace(item(214, 10), two_hand=True))
        complete = change(self.ref, {14: 214, 15: 0})
        self.assertEqual(self.evaluate([outfits.Outfit("a", self.ref, complete, (14,))])[:2], (complete, {14}))

    def test_staff_to_one_hand_pair_updates_both_slots_leaves_the_staff_available_and_checks_suffix(self):
        from dataclasses import replace
        self.slots["main"].insert(0, replace(item(214, 400), two_hand=True))
        self.slots["neck"][0] = replace(self.slots["neck"][0], suffix=93, random=True)
        staff = change(self.ref, {1: (101, 93), 14: 214, 15: 0})
        win = change(staff, {14: 114, 15: 115})
        trial = outfits.Outfit("a", staff, win, (14, 15))
        actual, marks, result, _ = self.evaluate([trial])
        self.assertEqual((actual, marks, result.twoHand), (win, {14, 15}, False))
        self.assertEqual(result.main.other[1].id, 214)
        self.assertFalse(result.main.other[1].raidMeasured)
        wrong = outfits.Outfit("a", change(staff, {1: (101, 94)}), win, trial.positions)
        self.assertEqual(self.evaluate([wrong])[:2], (staff, set()))

    def test_generator_requires_unique_deterministic_routes_and_keeps_low_ranked_winners(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(outfits, "FILE", Path(tmp) / "proofs.json"):
            self.addCleanup(outfits.catalog.cache_clear)
            outfits.catalog.cache_clear()
            self.assertEqual(outfits.catalog(), {})
            row = {"profile": "WARRIOR-2-a", "reference": list(range(100, 117)), "winner": list(range(100, 117)),
                   "positions": [3]}
            row["winner"][3] = 900
            outfits.FILE.write_text(json.dumps({"outfits": [row]}))
            outfits.catalog.cache_clear()
            rows = [item(n, 1000-n) for n in range(100, 150)] + [item(900, 1)]
            full = ladders._retain_outfit_items("WARRIOR", 2, "pve", "back", rows)
            self.assertIn(900, {e.item_id for e in ladders.kept_ladder("back", full)})
            other = {**row, "winner": row["reference"]}
            outfits.FILE.write_text(json.dumps({"outfits": [row, other]}))
            outfits.catalog.cache_clear()
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                outfits.catalog()
