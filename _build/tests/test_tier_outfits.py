"""Campaign signatures replay against the actual addon, independently of local simulator caches."""

import csv
import json
from pathlib import Path
import unittest
from zipfile import ZipFile

from test_addon import Game, lupa, strip_colors
from test_priest_sets import card, selected, tooltip

REPORT = (
    Path(__file__).resolve().parents[2] / "docs/audit-forever/t1-classes-2026-12-15.csv"
)


RAID = REPORT.with_name("t1-raid-dps-2026-12-16.csv")


def read(path):
    with path.open(encoding="utf-8-sig") as file:
        return list(csv.DictReader(file, delimiter=";"))


def rows():
    """The report of December 15, whose raid DPS part was measured again the day after."""
    found = [r for r in read(REPORT) if r["Scénario"] != "raid"]
    for r in read(RAID):
        if r["Récompenses JcJ"] == "non":
            found.append(r | {"Scénario": "raid", "Tenue": r["Set"]})
    return found


def signature(ns, slots, aoe):
    parts = []
    for slot in ns.SLOTS.values():
        block = slots[slot]
        for n in range(1, 3 if ns.PAIRED[slot] else 2):
            if aoe:
                goals = block.goals if block and block.goals is not None else 1
                parts.append(str(block[n][1] if block and n <= goals else 0))
            else:
                p = block.best[n]
                parts.append(
                    str(p.id) + (f"~{p.suffix}" if p.suffix else "") if p else "0"
                )
    return ",".join(parts)


def standard(ns, cls, spec):
    """The best piece of each slot, as before any outfit replaces it."""
    flt = ns.Filter()
    flt.tierChoices, flt.offers = None, True
    return ns.Ladders.Compute(ns.Ladders.Decode(cls), spec, "pve", flt)


def superseded(offer):
    """Where the off-set outfit beats the standard list, which then has no card. Healers keep theirs."""
    return not offer.worn and offer.kind not in ("holy", "resto") and offer.plainGain > 0


@unittest.skipIf(lupa is None, "lupa is not installed")
class TierOutfits(unittest.TestCase):
    def test_shadow_neck_with_raid_rings(self):
        ns = Game(outfits=True).ns
        ns.SetPhase(ns, 1)
        for side in "ah":
            ns.SetSide(ns, side)
            for rewards in (False, True):
                ns.SetPvPRewards(ns, "pve", rewards)
                slots = ns.Ladders.For("PRIEST", 3, "pve")
                self.assertEqual(slots.neck.best[1].id, 278495)
                self.assertFalse(slots.neck.best[1].raidEstimate)
                self.assertEqual({slots.finger.best[i].id for i in (1, 2)}, {275982, 278981})
        ns.SetPvPRewards(ns, "pve", False)
        ns.SetPhase(ns, 0)
        self.assertEqual(ns.Ladders.For("PRIEST", 3, "pve").neck.best[1].id, 22403)

    def test_all_references_and_choices(self):
        game = Game(outfits=True)
        ns = game.ns
        ns.SetPhase(ns, 1)
        game.lua.execute(
            "C_QuestLog={IsQuestFlaggedCompleted=function(q) return q==96411 and unlock end}"
        )
        data = read(REPORT)
        self.assertEqual(len(data), 196)
        active = {
            (cls, str(n))
            for cls in ns.CLASSES.values()
            for n in ns.Ladders.Decode(cls).specs.keys()
        }
        self.assertEqual(
            active - {("PRIEST", "1"), ("PRIEST", "2")},
            {
                tuple(r["Profil"].split("-")[:2])
                for r in data
                if r["Scénario"] not in ("aoe", "melee")
            },
        )
        with ZipFile(REPORT.with_suffix(".zip")) as archive:
            self.assertIsNone(archive.testzip())
            catalog = json.loads(archive.read("catalog.json"))
            self.assertEqual(len(catalog["tier"]), 180)
            self.assertEqual(set(catalog["crafts"]), set(ns.data.tierCrafts.keys()))
            for record in data:
                gear = [s.split("~")[0] for s in record["Tenue"].split(",")]
                for column, family in (("T1", "tier"), ("Donjon", "dungeon")):
                    members = [catalog[family][i] for i in gear if i in catalog[family]]
                    self.assertEqual(len(members), int(record[column]))
                    self.assertLessEqual(len(set(members)), 1)
            self.assertEqual(
                len([s for s in archive.namelist() if s.startswith("aoe/")]), 42
            )
        keys = set()
        for row in rows():
            cls, n, side = row["Profil"].split("-")
            spec = int(n)
            aoe = row["Scénario"] == "aoe"
            mode = "aoe" if aoe else "pve"
            ns.SetSide(ns, side)
            game.lua.globals().unlock = row["Plafond artisan"] == "2"
            with self.subTest(
                profile=row["Profil"], mode=mode, cap=row["Plafond artisan"]
            ):
                ns.Outfits.Select(cls, spec, mode, "standard")
                if aoe:
                    value = ns.Rows.AoeComparison(cls, spec)
                    offer = value[1] if isinstance(value, tuple) else None
                else:
                    offer = ns.Ladders.For(cls, spec, mode).tierOffer
                if row["Choix"] == "standard" or row["Scénario"] == "melee":
                    self.assertIsNone(offer)
                    continue
                self.assertIsNotNone(offer)
                keys.add(f"{mode}:{cls}:{spec}:{side}")
                self.assertEqual(offer.ref, row["Référence"])
                self.assertEqual(offer.plain, row["Hors set"])
                self.assertEqual(
                    offer.set, row["Tenue"] if row["Choix"] == "set" else None
                )
                if row["Scénario"] == "raid":
                    self.assertEqual(
                        round(offer.gain if offer.set else offer.plainGain, 2),
                        float(row["Gain"]),
                    )
                state = game.lua.table_from({"class": cls, "spec": spec, "list": mode})
                for choice in ["set", "plain"] if offer.set else ["plain"]:
                    ns.Outfits.Select(cls, spec, mode, choice)
                    slots = (
                        ns.Rows.AoeList(cls, spec)
                        if aoe
                        else ns.Ladders.For(cls, spec, mode)
                    )
                    self.assertEqual(signature(ns, slots, aoe), offer[choice])
                    ids = [
                        int(p.split("~")[0])
                        for p in offer[choice].split(",")
                        if p != "0"
                    ]
                    self.assertLessEqual(
                        sum(bool(ns.data.tierCrafts[i]) for i in ids),
                        int(row["Plafond artisan"]),
                    )
                    if not aoe:
                        self.assertEqual(
                            [x.id for x in ns.Rows.Character(state).values() if x.id],
                            ids,
                        )
                    self.assertEqual(
                        ns.Browser.ScoreInfo(cls, spec, mode)[2],
                        ns.L.TIER_COMPARE_OUTFIT if superseded(offer) else ns.L.TIER_COMPARE,
                    )
                    for alts in (False, True):
                        ns.SetOption(ns, "listAlts", alts)
                        shown, _ = (
                            ns.Rows.Aoe(state) if aoe else ns.Rows.Items(state, alts)
                        )
                        items = [r for r in shown.values() if r.kind == "item"]
                        self.assertEqual([r.id for r in items if r.bis], ids)
                        # With no set to choose, the outfit is plain BiS.
                        self.assertEqual(
                            any(r.bisContext == "standalone" for r in items),
                            bool(offer.set),
                        )
                        self.assertEqual(
                            any(r.bisContext == "set" for r in items), choice == "set"
                        )
                        self.assertFalse(
                            any(
                                r.gap is not None or r.gain is not None
                                for r in items
                                if r.bisContext
                            )
                        )
                        self.assertEqual(
                            len({(r.slot, r.id) for r in items}), len(items)
                        )
        self.assertEqual(keys, set(ns.data.tierOutfits.keys()))

    def test_selector_index_and_atomic_fallback(self):
        game = Game(cls="HUNTER", spec=("HUNTER", 1), locale="frFR", outfits=True)
        ns = game.ns
        ns.SetPhase(ns, 1)
        ns.SetSide(ns, "a")
        ns.Browser.Open()
        window = ns.Browser.window
        menu = window.outfits

        def select(value):
            game.stub.run(card(menu, value), "OnClick")

        self.assertTrue(menu.IsShown(menu))
        select("set")
        self.assertEqual(selected(menu), ["set"])
        self.assertIn(ns.Items.Name(280898), tooltip(game, card(menu, "set")))
        self.assertEqual(ns.Ladders.For("HUNTER", 1, "pve").head.best[1].id, 280898)
        self.assertTrue(
            any(
                r.bisContext == "set" and r.spec == 1
                for r in ns.Index.ForItem(280898).values()
            )
        )
        self.assertIsNone(ns.Ladders.For("HUNTER", 1, "pvp").tierOffer)
        for option in ("seenOnly", "unsourced", "pvp"):
            if option == "pvp":
                ns.SetPvPRewards(ns, "pve", True)
            else:
                ns.SetOption(ns, option, True)
            # What the player has not seen yet hides the set; a wider pool does not.
            kept = option != "seenOnly"
            self.assertEqual(menu.IsShown(menu), kept)
            self.assertEqual(
                ns.Ladders.For("HUNTER", 1, "pve").tierChoice, "set" if kept else None
            )
            if option == "pvp":
                ns.SetPvPRewards(ns, "pve", False)
            else:
                ns.SetOption(ns, option, False)
            self.assertEqual(ns.Ladders.For("HUNTER", 1, "pve").tierChoice, "set")
        game.stub.run(window.scenario.buttons[3], "OnClick")
        select("set")
        self.assertEqual(selected(menu), ["set"])
        ns.SetOption(ns, "alternatives", False)
        ns.SetOption(ns, "listAlts", False)
        for mode in ("pve", "aoe"):
            state = game.lua.table_from({"class": "HUNTER", "spec": 1, "list": mode})
            for tab in (ns.Dungeons, ns.Raids):
                head = [
                    (r.id, r.bisContext, r.best)
                    for r in tab.For(state).rows.values()
                    if r.slot == "head"
                ]
                self.assertEqual(
                    head, [(280898, "set", True), (252605, "standalone", False)]
                )
        self.assertTrue(
            any(
                ns.L.RANK_BIS_STANDALONE + " AoE" in line
                for _, line in game.lines(252605)
            )
        )
        select("plain")
        self.assertEqual(ns.Rows.AoeList("HUNTER", 1).head[1][1], 252605)
        self.assertEqual(ns.Ladders.For("HUNTER", 1, "pve").tierChoice, "set")
        ns.SetPhase(ns, 0)
        self.assertFalse(menu.IsShown(menu))
        ns.SetPhase(ns, 1)
        self.assertEqual(ns.Rows.AoeList("HUNTER", 1).head[1].bisContext, "standalone")
        plan = ns.data.tierOutfits["aoe:HUNTER:1:a"].both
        plan.ref = plan.ref.replace("280898", "999999")
        self.assertIsNone(ns.Rows.AoeList("HUNTER", 1).head[1].bisContext)

    def test_raid_outfits_with_pvp_rewards(self):
        """Each rank cap has its standard list, and the gains measured against that very list."""
        game = Game(outfits=True)
        ns = game.ns
        ns.SetPhase(ns, 1)
        ns.SetPvPRewards(ns, "pve", True)
        game.lua.execute(
            "C_QuestLog={IsQuestFlaggedCompleted=function(q) return q==96411 and unlock end}"
        )
        keys, pvp = set(), 0
        for row in read(RAID):
            if row["Récompenses JcJ"] != "oui":
                continue
            cls, n, side = row["Profil"].split("-")
            spec = int(n)
            game.lua.globals().unlock = row["Plafond artisan"] == "2"
            for cap in row["Rangs JcJ"].split("/"):
                ns.RankCap = lambda *_, cap=cap: 14 if cap == "sans" else int(cap)
                ns.SetOption(ns, "availableNow", cap == "sans")
                ns.SetOption(ns, "availableNow", cap != "sans")
                ns.SetSide(ns, side)
                with self.subTest(profile=row["Profil"], cap=cap, crafts=row["Plafond artisan"]):
                    slots = standard(ns, cls, spec)
                    self.assertEqual(signature(ns, slots, False), row["Référence"])
                    offer = slots.tierOffer
                    if row["Choix"] == "standard":
                        self.assertTrue(offer is None or offer.worn)
                        continue
                    keys.add(f"{cls}:{spec}:{side}")
                    self.assertIsNone(offer.worn)
                    self.assertEqual(offer.ref, row["Référence"])
                    self.assertAlmostEqual(offer.plainGain, float(row["Gain hors set"]), delta=0.011)
                    if offer.set:
                        self.assertAlmostEqual(offer.gain, float(row["Gain"]), delta=0.011)
                    for choice, column in (("plain", "Hors set"), ("set", "Set")):
                        self.assertEqual(offer[choice] or "", row[column])
                        if not row[column]:
                            continue
                        ns.Outfits.Select(cls, spec, "pve", choice)
                        slots = ns.Ladders.For(cls, spec, "pve")
                        self.assertEqual(signature(ns, slots, False), row[column])
                        self.assertEqual(slots.tierChoice, choice)
                        pvp += any(
                            "p" in pick.entry.flags
                            for slot in ns.SLOTS.values()
                            for pick in slots[slot].best.values()
                        )
                    ns.Outfits.Select(cls, spec, "pve", "standard")
        self.assertEqual(keys, set(ns.data.tierRewards.keys()))
        self.assertGreater(pvp, 0)

    def test_weapons_and_jewelry_of_an_outfit(self):
        """What the outfit takes out of the standard list stays among the alternatives, in its weapon style."""
        game = Game(outfits=True)
        ns = game.ns
        ns.SetPhase(ns, 1)
        styles = set()
        for row in read(RAID):
            if row["Récompenses JcJ"] == "oui" or row["Plafond artisan"] == "2":
                continue
            cls, n, side = row["Profil"].split("-")
            spec = int(n)
            ns.SetSide(ns, side)
            before = standard(ns, cls, spec)
            for choice in ("plain", "set"):
                if not before.tierOffer or not before.tierOffer[choice]:
                    continue
                ns.Outfits.Select(cls, spec, "pve", choice)
                after = ns.Ladders.For(cls, spec, "pve")
                with self.subTest(profile=row["Profil"], choice=choice):
                    styles.add((bool(before.twoHand), bool(after.twoHand)))
                    self.assertEqual(bool(after.twoHand), not after.off.best[1] and before.twoHand is not None)
                    for slot in ("neck", "back", "finger", "trinket", "main", "off", "ranged"):
                        old = {p.id for p in before[slot].best.values()}
                        new = [p.id for p in after[slot].best.values()]
                        rest = [p.id for g in ("alts", "other") for p in after[slot][g].values()]
                        self.assertEqual(len(set(new + rest)), len(new + rest))
                        self.assertLessEqual(old - set(new), set(rest))
                    if after.twoHand:
                        self.assertIn("t", after.main.best[1].entry.flags)
                        self.assertEqual(len(after.off.best), 0)
                    shown, _ = ns.Rows.Items(
                        game.lua.table_from({"class": cls, "spec": spec, "list": "pve"}), True
                    )
                    for r in shown.values():
                        if r.kind == "item":
                            self.assertIsNone(r.gap)
                    named = {c.id for c in ns.Outfits.Changes(before.tierOffer, choice).values()}
                    worn = lambda slots: {p.id for s in ns.SLOTS.values() for p in slots[s].best.values()}
                    self.assertEqual(named, worn(after) - worn(before))
        self.assertTrue(styles)

    def test_outfits_stay_on_offer_with_pvp_rewards(self):
        game = Game(outfits=True)
        ns = game.ns
        ns.SetPhase(ns, 1)
        ns.SetOption(ns, "availableNow", True)
        ns.SetOption(ns, "listAlts", True)
        ns.Browser.Open()
        window, state = ns.Browser.window, ns.Browser.state
        menu = window.outfits
        beside = 0

        def items():
            return [r for r in window.rowData.values() if r.kind == "item"]

        for side in "ah":
            for cls in ns.CLASSES.values():
                for spec in ns.Index.SpecOrder(cls).values():
                    if cls == "PRIEST" and spec < 3:
                        continue
                    state["class"], state.spec, state.list = cls, spec, "pve"
                    ns.SetPvPRewards(ns, "pve", False)
                    ns.SetSide(ns, "h" if side == "a" else "a")
                    ns.SetSide(ns, side)
                    had = standard(ns, cls, spec).tierOffer
                    before = bool(had and had.set)
                    ns.SetPvPRewards(ns, "pve", True)
                    with self.subTest(cls=cls, spec=spec, side=side):
                        # A PvP reward can be what makes an outfit worth a card, never the reverse.
                        self.assertGreaterEqual(menu.IsShown(menu), before)
                        if not menu.IsShown(menu):
                            continue
                        offer = menu.offer
                        listed_first = {(r.slot, r.id) for r in items() if r.bis}
                        shown = [b for b in menu.cards.values() if b.IsShown(b)]
                        values = [b.card.value for b in shown]
                        if offer.worn:
                            beside += 1
                            # The list with PvP rewards was not measured: first, with no rank.
                            self.assertEqual(
                                values, ["standard"] + ["set"] * bool(offer.set) + ["plain"]
                            )
                            self.assertEqual(
                                [b.card.value for b in shown if b.card.best],
                                ["set"] * bool(offer.set),
                            )
                            self.assertIsNone(card(menu, "plain").card.gain)
                            self.assertEqual("set" in values, bool(offer.set))
                            if offer.set:
                                self.assertEqual(
                                    card(menu, "set").card.gainNote, ns.L.CARD_VS_PLAIN
                                )
                            self.assertIn(
                                ns.L.TIER_COMPARE_BESIDE,
                                tooltip(game, card(menu, "plain")),
                            )
                        for value in [v for v in values if v != "standard"]:
                            game.stub.run(card(menu, value), "OnClick")
                            slots = ns.Ladders.For(cls, spec, "pve")
                            self.assertEqual(signature(ns, slots, False), offer[value])
                            listed = [(r.slot, r.id, r.suffix) for r in items()]
                            self.assertEqual(len(set(listed)), len(listed))
                            self.assertFalse(any(r.gap is not None for r in items()))
                            if offer.worn:
                                # The PvP rings of the standard list stay among the alternatives.
                                rings = {p for p in listed_first if p[0] == "finger"}
                                self.assertLessEqual(rings, {r[:2] for r in listed})
                            if "standard" in values:
                                game.stub.run(card(menu, "standard"), "OnClick")
                                best = standard(ns, cls, spec)
                                goals = {
                                    (slot, p.id)
                                    for slot in ns.SLOTS.values()
                                    for p in (best[slot].healingBest or best[slot].best).values()
                                }
                                self.assertLessEqual(
                                    goals, {(r.slot, r.id) for r in items() if r.bis}
                                )
                                if offer.worn:
                                    self.assertEqual(
                                        {(r.slot, r.id) for r in items() if r.bis}, listed_first
                                    )
        self.assertGreater(beside, 0)

    def test_lists_under_the_cards_have_no_set_label(self):
        for cls, spec, choice, worn, single in (
            ("WARLOCK", 2, "set", 280887, 278615),
            ("WARLOCK", 2, "plain", 278615, 280887),
            ("PRIEST", 2, "standard", 280918, 278247),
            ("PRIEST", 2, "staff", 280918, 278247),
        ):
            with self.subTest(cls=cls, choice=choice):
                game = Game(cls=cls, spec=(cls, spec), outfits=True)
                ns = game.ns
                ns.SetPhase(ns, 1)
                ns.SetSide(ns, "a")
                ns.Browser.Open()
                window = ns.Browser.window
                game.stub.run(card(window.outfits, choice), "OnClick")
                for alts in (False, True):
                    ns.SetOption(ns, "listAlts", alts)
                    labels = {
                        row.data.id: strip_colors(row.rank.GetText(row.rank) or "")
                        for row in window.rows.values()
                        if row.IsShown(row) and row.data and row.data.kind == "item"
                    }
                    self.assertFalse(
                        {ns.L.RANK_BIS_SET, ns.L.RANK_BIS_STANDALONE}
                        & set(labels.values())
                    )
                    self.assertEqual(labels[worn], ns.L.RANK_BIS)
                    if single:
                        self.assertEqual(single in labels, alts)
                # The pre-raid list has no cards: its labels still tell the set pieces.
                ns.SetPhase(ns, 0)
                if cls == "PRIEST":
                    self.assertIn(
                        "set",
                        [r.bisContext for r in window.rowData.values()],
                    )

    def test_crafted_alternatives_stay_within_the_artisan_limit(self):
        """A crafted piece stays an alternative where the outfit's other slots leave room for it, and only there."""
        game = Game(outfits=True)
        ns = game.ns
        ns.SetPhase(ns, 1)
        crafts = set(ns.data.tierCrafts.keys())
        # The sets are complete with raid pieces: one is given a crafted one, which must hide the others.
        plan = ns.data.tierOutfits["pve:MAGE:3:a"].both
        self.assertIn("280451", plan.set)
        twin = next(i for i in crafts if ns.Items.Name(i) == ns.Items.Name(280451))
        plan.set = plan.set.replace("280451", str(twin))
        kept = hidden = 0
        for side in "ah":
            ns.SetSide(ns, side)
            for cls in ns.CLASSES.values():
                for spec in ns.Ladders.Decode(cls).order.values():
                    slots = ns.Ladders.For(cls, spec, "pve")
                    if not slots.tierChoice:
                        continue
                    before = standard(ns, cls, spec)
                    worn = {s: {p.id for p in slots[s].best.values()} & crafts for s in ns.SLOTS.values()}
                    for slot in ("head", "shoulder", "chest", "wrist", "hands", "waist", "legs", "feet"):
                        room = not any(worn[s] for s in worn if s != slot)
                        alts = {p.id for p in slots[slot].alts.values()} & crafts
                        listed = {p.id for g in ("best", "alts") for p in before[slot][g].values()} & crafts
                        with self.subTest(cls=cls, spec=spec, side=side, slot=slot):
                            if room:
                                kept += len(alts)
                            else:
                                self.assertFalse(alts)
                                hidden += len(listed)
        self.assertGreater(kept, 0)
        self.assertGreater(hidden, 0)
        ns.SetSide(ns, "a")
        shoulders = ns.Ladders.For("WARLOCK", 1, "pve").shoulder
        # The set's own shoulders are worn; the crafted ones of the same name are the alternative.
        self.assertIn(273942, [p.id for p in shoulders.alts.values()])

    def test_every_tab_opens_on_the_default_outfits(self):
        game = Game(outfits=True)
        ns = game.ns
        ns.SetPhase(ns, 1)
        ns.Browser.Open()
        window, state = ns.Browser.window, ns.Browser.state
        worn = set()
        for rewards in (False, True):
            ns.SetPvPRewards(ns, "pve", rewards)
            for cls in ns.CLASSES.values():
                for spec in ns.Ladders.Decode(cls).order.values():
                    state["class"], state.spec, state.list = cls, spec, "pve"
                    worn.add(ns.Ladders.For(cls, spec, "pve").tierChoice)
                    for button in window.tabs.buttons.values():
                        with self.subTest(cls=cls, spec=spec, rewards=rewards):
                            game.stub.run(button, "OnClick")
        self.assertEqual(worn, {None, "plain", "set"})

    def test_set_card_takes_the_name_the_game_gives(self):
        names = (
            "GetItemSetInfo=function(id) if id==2104 then return 'Wildstalker' end end "
            "local info=GetItemInfo GetItemInfo=function(id) local r={info(id)} "
            "if id==280898 and known then r[1]='Helm' r[16]=2104 end "
            "return table.unpack(r,1,16) end"
        )
        game = Game(cls="HUNTER", spec=("HUNTER", 1), saved=names, outfits=True)
        ns = game.ns
        ns.SetPhase(ns, 1)
        ns.SetSide(ns, "a")
        ns.Browser.Open()
        menu = ns.Browser.window.outfits
        self.assertEqual(card(menu, "set").card.name, ns.L.RANK_BIS_SET)
        game.lua.globals().known = True
        game.stub.fire("GET_ITEM_INFO_RECEIVED", 280898)
        game.stub.runTimers()
        self.assertEqual(card(menu, "set").card.name, "Wildstalker")

    def test_cards_of_every_outfit(self):
        """One card per outfit that changes the list, with a gain of the sign the data has."""
        game = Game(outfits=True)
        ns = game.ns
        ns.SetPhase(ns, 1)
        game.lua.execute(
            "C_QuestLog={IsQuestFlaggedCompleted=function(q) return q==96411 and unlock end}"
        )
        ns.Browser.Open()
        state, menu = ns.Browser.state, ns.Browser.window.outfits
        seen = set()
        for row in rows():
            cls, n, side = row["Profil"].split("-")
            if row["Scénario"] == "melee":
                continue
            aoe = row["Scénario"] == "aoe"
            ns.char.aoe = aoe
            game.lua.globals().unlock = row["Plafond artisan"] == "2"
            state["class"], state.spec, state.list = cls, int(n), "pve"
            ns.SetSide(ns, "h" if side == "a" else "a")
            ns.SetSide(ns, side)
            with self.subTest(profile=row["Profil"], aoe=aoe):
                expected = ["standard"]
                if row["Choix"] != "standard":
                    if row["Choix"] == "set" and row["Tenue"] != row["Référence"]:
                        expected.append("set")
                    if row["Hors set"] != row["Référence"]:
                        expected.append("plain")
                data = ns.data.tierOutfits[
                    f"{'aoe' if aoe else 'pve'}:{cls}:{n}:{side}"
                ]
                plan = data and (data.both or data[int(row["Plafond artisan"])])
                replaced = bool(plan and superseded(plan))
                if replaced:
                    expected.remove("standard")
                if len(expected) == 1:
                    self.assertFalse(menu.IsShown(menu))
                    if replaced:
                        # No choice left: the list wears the off-set outfit, with no label.
                        items = [r for r in ns.Browser.window.rowData.values() if r.kind == "item"]
                        self.assertTrue(items)
                        self.assertFalse(any(r.bisContext for r in items))
                        worn = {int(p.split("~")[0]) for p in plan.plain.split(",")} - {0}
                        self.assertEqual({r.id for r in items if r.bis}, worn)
                    continue
                self.assertTrue(menu.IsShown(menu))
                shown = [b for b in menu.cards.values() if b.IsShown(b)]
                offer = menu.offer
                gains = {"standard": 0, "set": offer.gain, "plain": offer.plainGain}
                ranked = sorted(expected, key=lambda v: -gains[v])
                healer = offer.kind in ("holy", "resto")
                self.assertEqual(selected(menu), ["standard" if healer else ranked[0]])
                self.assertEqual([b.card.value for b in shown], ranked)
                self.assertGreater(gains[ranked[0]], gains[ranked[1]])
                self.assertEqual(
                    [b.card.value for b in shown if b.best.IsShown(b.best)], ranked[:1]
                )
                self.assertIn(ns.L.CARD_BEST_TIP, tooltip(game, shown[0]))
                for button in shown:
                    value = button.card.value
                    text = tooltip(game, button)
                    if value == "standard":
                        self.assertEqual(
                            bool(button.card.included), offer.set == offer.ref
                        )
                        continue
                    gain = offer.gain if value == "set" else offer.plainGain
                    source = offer.ref
                    if replaced:
                        gain -= offer.plainGain
                        source = offer.plain if value == "set" else offer.set
                        if gain:
                            self.assertEqual(ns.L.CARD_VS_PLAIN in text or offer.kind == "tank", True)
                    self.assertEqual(button.card.gain is not None, gain != 0)
                    if gain:
                        self.assertEqual(button.card.better, gain > 0)
                    # By slot: the order of two rings or trinkets is no change.
                    changed = [
                        int(new.split("~")[0])
                        for first, last in [(n, n + 1) for n in (*range(10), 14, 15, 16)]
                        + [(10, 12), (12, 14)]
                        for new in offer[value].split(",")[first:last]
                        if new != "0" and new not in source.split(",")[first:last]
                    ]
                    self.assertTrue(changed)
                    for item in changed:
                        self.assertIn(ns.Items.Name(item), text)
                    seen.add(value)
        self.assertEqual(seen, {"set", "plain"})


if __name__ == "__main__":
    unittest.main()
