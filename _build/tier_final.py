"""Last measures before publishing: every outfit a raid profile can show, against every standard list it can meet.

With the PvP rewards ticked, the standard list follows the rank the week allows: one measure per distinct list.
All the outfits of a profile share the same fights. Writes only to the cache; tier_publish_raid.py reads it.
"""

import sys

import raid_fix_trials as rt
import tier_campaign as t
import tier_pvp
import tier_trim
from raid_fix_stats import sim
from tier_select import rewards_listed

ROOT = tier_pvp.ROOT
CAPS = (7, 9, 10, 12, 13, 14, None)
COUNT, SEED = 8000, 161607


def signature(gear):
    return ",".join(str(g.get("id", 0)) + (f"~{g['randomSuffix']}" if g.get("randomSuffix") else "") for g in gear)


def standard_lists(context, key, side):
    """The standard list without the rewards, then with them for each rank cap."""
    ns, lists = sim.ns, {}
    for cap in CAPS:
        ns.RankCap = lambda *_, cap=cap: cap or 14
        ns.SetOption(ns, "availableNow", cap is None)   # a change of option is what clears the lists kept
        ns.SetOption(ns, "availableNow", cap is not None)
        name, _, _, measured, listed, _ = tier_pvp.prepare(context, key, side, True)
        if not tier_pvp.legal(listed, side):
            print(name, "cap", cap, "list not measurable", signature(listed), flush=True)
            continue
        lists.setdefault(signature(listed), dict(gear=listed, caps=[]))["caps"].append(cap or 0)
    return name, measured, lists


def main():
    context = rt.setup()
    ns, flagged = sim.ns, rewards_listed(sim.ns)
    chosen = sim.pack.read(ROOT / "selected.json")
    known = {k: {c: dict(v.items()) for c, v in plans.items()} for k, plans in ns.data.tierOutfits.items()}
    tiers = t.catalog(sim.db)
    sides = [(key, side) for key in (sys.argv[1:] or sorted(context[1])) for side in "ah"]
    for key, side in sides:
        name, measured, lists = standard_lists(context, key, side)
        cls, spec, _ = name.split("-")
        live = signature(measured)
        outfits = {}

        def add(label, gear):
            if gear and (raid := t.with_raid_pieces(sim.db, tiers, gear)) != gear:
                add(label + " raid", raid)
            if gear and tier_pvp.legal(gear, side, 2):
                outfits.setdefault(signature(gear), dict(gear=gear, labels=[]))["labels"].append(label)

        for cap, plan in known.get(f"pve:{cls}:{spec}:{side}", {}).items():
            if plan["ref"] != live:
                raise ValueError((name, "the standard list has moved", plan["ref"], live))
            for kind in ("plain", "set"):
                if plan.get(kind):
                    gear = tier_pvp.outfit(measured, plan[kind])
                    add(f"published {kind} {cap}", gear)
                    for state, row in chosen.get(name, {}).items():
                        if row:   # the published armor with the new weapons and jewelry
                            add(f"{state} around {kind} {cap}",
                                [gear[p] if p in t.ARMOR else row["gear"][p] for p in range(17)])
        for state, row in chosen.get(name, {}).items():
            if row:
                add(state, row["gear"])
        # What the last campaign measured here, with its weapons and jewelry (a signature only gives the armor back).
        last = ROOT / "previous" / (name + ".json")
        for row in sim.pack.read(last)["rows"] if last.exists() else ():
            if row["kind"] == "outfit":
                add("previous", row["gear"])
        worn = lambda ids: sum(i in tiers or t.ag.SET_OF.get(i) in t.ag.DUNGEON_OWNERS for i in ids)
        if outfits and all(worn(t.ids(v["gear"])) >= 2 for v in outfits.values()):
            for mode in ("control-7", "cap-7"):   # the set needs an outfit without it beside it
                found = sim.pack.read(ROOT / mode / "final" / (name + ".json"))["final"]["plain"]["gear"]
                sets = {i for i in t.ids(measured) if worn([i])}
                add(f"{mode} plain", tier_trim.trim(context[0], name, measured, found, sets)[0])
        trials = [("standard", measured)] + [("list", v["gear"]) for v in lists.values()] + [("outfit", v["gear"]) for v in outfits.values()]
        full = tier_trim.duel(context[0], name, trials, COUNT, SEED)
        half = tier_trim.duel(context[0], name, trials, COUNT, SEED, half=True)
        rows = []
        for (kind, gear), f, h in zip(trials, full, half, strict=True):
            sig, ids = signature(gear), t.ids(gear)
            rows.append(dict(
                kind=kind, sig=sig, gear=gear, gain=f[0], se=f[1], half=h[0],
                labels=outfits[sig]["labels"] if kind == "outfit" else [], caps=lists[sig]["caps"] if kind == "list" else [],
                tier=sum(i in tiers for i in ids), dungeon=sum(t.ag.SET_OF.get(i) in t.ag.DUNGEON_OWNERS for i in ids),
                crafts=sum(i in tiers and sim.db.items[i]["limit"] == "ArtisansTier" for i in ids if i),
                pvp=[i for i in ids if i in flagged]))
        t.save(ROOT / "published" / (name + ".json"), dict(name=name, rows=rows))
        print(name, "| lists", [(r["caps"], round(r["gain"], 1)) for r in rows if r["kind"] == "list"], "| outfits",
              [(r["labels"], f"{r['gain']:+.1f}/{r['half']:+.1f}", f"T{r['tier']} D{r['dungeon']} C{r['crafts']}", len(r["pvp"])) for r in rows if r["kind"] == "outfit"], flush=True)


if __name__ == "__main__":
    main()
