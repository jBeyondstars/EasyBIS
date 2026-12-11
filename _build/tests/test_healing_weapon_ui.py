"""Both healer weapon goals survive the addon's normal faction, phase and option filters."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

BUILD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BUILD), str(BUILD / "tests")]
import fdb
import ladders
import luaout
import test_addon


@unittest.skipIf(test_addon.lupa is None, "lupa is not installed")
class HealingWeaponUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db = fdb.load(BUILD / "cache/ForeverDB")
        cls.data = {}
        for token, specs in (("DRUID", [3]), ("PALADIN", [1]), ("PRIEST", [1, 2]), ("SHAMAN", [3])):
            profiles = {}
            for spec in specs:
                modes = {mode: {slot: [] for slot, _ in ladders.SLOTS} for mode in ladders.MODES}
                for slot in ("main", "off"):
                    modes["pve"][slot] = ladders.kept_ladder(slot, ladders.full_ladder(db, token, spec, "pve", slot))
                profiles[spec] = modes
            with patch("specs.order", return_value=specs):
                source = luaout.lists_file(db, {token: profiles})
            cls.data[token] = source.split(f"{token} = [==[\n", 1)[1].split("\n]==]", 1)[0]

    def inject(self, ns):
        for token, block in self.data.items():
            ns.data.lists[token] = block

    def test_raid_priests_mix_weapon_styles_in_progression_order(self):
        for locale, faction in (("frFR", "Alliance"), ("enUS", "Horde")):
            for spec in (1, 2):
                game = test_addon.Game(locale=locale, faction=faction, cls="PRIEST", spec=("PRIEST", spec),
                                       prepare=self.inject)
                ns = game.ns
                ns.SetPhase(ns, 1)
                ns.Browser.Open()
                ns.Browser.ShowSlot("main", "pve")
                for count in (2, 3, 6):
                    with self.subTest(locale=locale, spec=spec, alternatives=count):
                        ns.SetAlternatives(ns, count)
                        rows = [r for r in ns.Browser.window.rowData.values() if r.id]
                        ranked = [r for r in rows if not r.other]
                        expected = [278664, 278551, 812, 13360, 22406][:2 + count]
                        self.assertEqual([r.id for r in ranked[:len(expected)]], expected)
                        self.assertEqual(len(ranked), 2 + count)
                        self.assertEqual(len({r.id for r in rows}), len(rows))
                        self.assertEqual([r.healingChoice for r in ranked[:4]], ["throughput", "regen", None, None])
                        self.assertFalse(ranked[3].bis or ranked[3].raidMeasured)
                        for row, enchant in ((ranked[0], "+100"), (ranked[1], "Insight"), (ranked[3], "Insight")):
                            ns.Browser.ItemTooltip(ns.Browser.window, row)
                            tooltip = [line[1] for line in game.lua.globals().GameTooltip.lines.values()]
                            self.assertTrue(any(enchant in line for line in tooltip if line))
                            if enchant == "Insight":
                                self.assertNotIn("+100", row.enchantNote)
                        if count >= 3:
                            self.assertIn("+100", ranked[4].enchantNote)
                        hits = [h for h in ns.Index.ForItem(13360).values()
                                if h["class"] == "PRIEST" and h.spec == spec and h.list == "pve"]
                        self.assertEqual([(h.position, bool(h.bis)) for h in hits], [(4, False)])
                        self.assertTrue(any("4" in right and ns.L.HEAL_INSIGHT_NAME in right
                                            for _, right in game.lines(13360)))

    def test_all_five_healers_index_both_goals_and_show_the_partner_without_alternatives(self):
        for locale, faction in (("enUS", "Alliance"), ("frFR", "Horde")):
            for token, spec in (("PALADIN", 1), ("DRUID", 3), ("PRIEST", 1), ("PRIEST", 2), ("SHAMAN", 3)):
                with self.subTest(locale=locale, token=token, spec=spec):
                    game = test_addon.Game(locale=locale, faction=faction, cls=token, spec=(token, spec), prepare=self.inject,
                                           saved="EasyBISDB={alternatives=false,listAlts=false}")
                    ns = game.ns
                    for phase in (0, 1):
                        ns.SetPhase(ns, phase)
                        slots = ns.Ladders.For(token, spec, "pve")
                        main = list(ns.Ladders.DisplayPicks(slots.main, False).values())
                        off = list(ns.Ladders.DisplayPicks(slots.off, False).values())
                        staff = 18717 if token == "PALADIN" else (812 if phase == 0 else 278664)
                        weapon = 278551 if token == "PRIEST" and phase == 1 else 22315
                        partner = 19312 if token == "PRIEST" else 18536
                        self.assertEqual([(p.id, p.healingChoice) for p in main], [(staff, "throughput"), (weapon, "regen")])
                        self.assertEqual([(p.id, p.healingChoice, p.healingPartner) for p in off], [(partner, "regen", weapon)])
                        self.assertEqual(main[1].healingPartner, off[0].id)
                        self.assertTrue(all(not ns.Ladders.IsTie(slots.main, pick) for pick in main))
                        for item, goal in ((staff, "throughput"), (weapon, "regen"), (partner, "regen")):
                            hits = [h for h in ns.Index.ForItem(item).values()
                                    if h["class"] == token and h.spec == spec and h.list == "pve"]
                            self.assertEqual([(h.healingChoice, bool(h.bis)) for h in hits], [(goal, True)])
                            self.assertTrue(any(ns.Ladders.HealingLabel(goal) in right for _, right in game.lines(item)))
                    ns.Browser.Open()
                    ns.Browser.ShowSlot("main", "pve")
                    rows = {r.id: r for r in ns.Browser.window.rowData.values() if r.id}
                    for item, role in ((staff, "throughput"), (weapon, "regen")):
                        self.assertTrue(rows[item].bis)
                        self.assertIsNone(rows[item].gap)
                        self.assertIsNone(rows[item].ratio)
                        ns.Browser.ItemTooltip(ns.Browser.window, rows[item])
                        self.assertIn(ns.Ladders.HealingNote(role), [l[1] for l in game.lua.globals().GameTooltip.lines.values()])
                    state = game.lua.table_from({"class": token, "spec": spec, "list": "pve"})
                    tracker = ns.Dungeons.For(state)
                    tracked = {piece.id: piece for piece in tracker.sheet.values() if piece.id}
                    self.assertTrue(tracked[staff].best and tracked[staff].healingChoice == "throughput")
                    self.assertTrue(tracked[weapon].best and tracked[weapon].healingChoice == "regen")
                    self.assertTrue(tracked[partner].best and tracked[partner].healingPartner == weapon)
                    if staff == 278664:
                        pieces = [entry.piece for raid in ns.Raids.For(state).runs.values() for entry in raid.entries.values()]
                        self.assertTrue(any(p.id == staff and p.best and p.healingChoice == "throughput" for p in pieces))
                    ns.SetPhase(ns, 9)
                    self.assertIsNone(ns.Ladders.For(token, spec, "pve").main.healingBest)
                    self.assertIsNone(ns.Ladders.For(token, spec, "pvp").main.healingBest)

    def test_priest_offhand_pairs_and_index_follow_the_phase_with_or_without_pvp_rewards(self):
        for faction in ("Alliance", "Horde"):
            for spec in (1, 2):
                game = test_addon.Game(faction=faction, cls="PRIEST", spec=("PRIEST", spec), prepare=self.inject)
                ns = game.ns
                self.assertFalse(ns.PvPRewards(ns, "pve"))
                ns.Browser.Open()
                ns.Browser.ShowSlot("off", "pve")
                for phase in (0, 1):
                    ns.SetPhase(ns, phase)
                    for rewards in (False, True):
                        ns.SetPvPRewards(ns, "pve", rewards)
                        weapon = 278551 if phase == 1 else 22315
                        if phase == 0 and rewards:
                            weapon = 272857 if faction == "Alliance" else 272681
                        for count in (ns.ALTERNATIVES, ns.MaxAlternatives()):
                            with self.subTest(faction=faction, spec=spec, phase=phase, rewards=rewards, count=count):
                                ns.SetAlternatives(ns, count)
                                rows = [r for r in ns.Browser.window.rowData.values() if r.id]
                                self.assertEqual([r.id for r in rows if r.bis], [19312])
                                self.assertNotIn(18536, [r.id for r in rows])
                                partner = next(r for r in rows if r.id == 19312)
                                slots = ns.Ladders.For("PRIEST", spec, "pve")
                                main = next(p for p in slots.main.healingBest.values() if p.healingChoice == "regen")
                                self.assertEqual((main.id, main.healingPartner), (weapon, 19312))
                                self.assertEqual((partner.healingChoice, partner.healingPartner), ("regen", weapon))
                                self.assertFalse(partner.raidMeasured)
                                ns.Browser.ItemTooltip(ns.Browser.window, partner)
                                tooltip = [line[1] for line in game.lua.globals().GameTooltip.lines.values()]
                                self.assertIn(ns.L.HEAL_PARTNER % ns.Items.Name(weapon), tooltip)
                                hits = [h for h in ns.Index.ForItem(19312).values()
                                        if h["class"] == "PRIEST" and h.spec == spec and h.list == "pve"]
                                self.assertEqual([(h.slot, h.healingChoice, bool(h.bis)) for h in hits],
                                                 [("off", "regen", True)])
                                self.assertFalse(any(h["class"] == "PRIEST" and h.spec == spec and h.list == "pve"
                                                     for h in ns.Index.ForItem(18536).values()))

    def test_role_candidates_obey_faction_observation_and_the_current_pvp_cap(self):
        def inject(ns):
            ns.data.lists.PRIEST = "\n".join((
                "S\t2\tHoly\tHealer\tany", "S\t3\tShadow\tCaster DPS\tany",
                "L\t2\tpve\tmain\t2000:10:st 2001:5:s", "L\t2\tpve\toff\t2002:3:s",
                "F\t2\tpve\tmain\thealing:throughput\t3000:0:atp:::8 3001:0:st",
                "F\t2\tpve\tmain\thealing:regen\t3010:0:u 3011:0:s",
                "F\t2\tpve\toff\thealing:regen\t3012:0:hs 3013:0:s",
                "F\t3\tpve\tmain\thealing:throughput\t3001:0:st"))

        game = test_addon.Game(cls="PRIEST", prepare=inject)
        ns = game.ns
        data = ns.Ladders.Decode("PRIEST")
        def goals(side, seen, unknown, cap, rewards):
            flt = game.lua.table(side=side, seenOnly=seen, unsourced=unknown, rankCap=cap, pvpRewards=rewards,
                                 phase=1, alternatives=2)
            slots = ns.Ladders.Compute(data, 2, "pve", flt)
            return [[p.id for p in ns.Ladders.DisplayPicks(slots[s], False).values()] for s in ("main", "off")]
        self.assertEqual(goals("a", False, True, 8, True), [[3000, 3010], [3013]])
        self.assertEqual(goals("a", False, False, 7, True), [[3001, 3011], [3013]])
        self.assertEqual(goals("a", False, False, 8, False), [[3001, 3011], [3013]])
        self.assertEqual(goals("h", True, True, 8, True), [[3001, 3011], [3012]])
        self.assertIsNone(ns.Ladders.For("PRIEST", 3, "pve").main.healingBest)


if __name__ == "__main__":
    unittest.main()
