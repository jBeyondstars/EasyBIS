"""Phase 1 raid outfits with the PvP rewards allowed. Writes only to the cache: nothing is published.

The first campaign (tier_campaign.py) left the PvP rewards out. With them the standard list wears other
pieces, so each profile first gets its own reference, then the same armor search around it. The control runs
that same search without the rewards: only the difference between the two is worth of the PvP pieces.
"""

import argparse
import itertools
import json
import time

import raid_fix_trials as rt
import tier_campaign as t
from raid_fix_stats import WORK, sim
from raid_fix_wave2 import LIVE

focus = rt.focus
ROOT = WORK / "pvp-rewards-wave2"
SEEDS = {"screen": 161601, "confirm": 161602, "final": 161603}
SEARCH = t.gather


def slots_of(cls, spec, rewards):
    sim.ns.SetPvPRewards(sim.ns, "pve", rewards)
    return sim.ns.Ladders.For(cls, spec, "pve")


def legal(gear, side, cap=1):
    worn = [g["id"] for g in gear if g]
    return (
        not t.gear_problem(gear, sim.db, side, cap)
        and all(i in sim.native for i in worn)
        and all(not a or not b or a != b for a, b in (t.ids(gear)[10:12], t.ids(gear)[12:14]))
    )


def outfit(base, signature):
    """One of the published outfits, on the enchants of the reference it was measured with."""
    return t.equip(base, {p: int(s.split("~")[0]) for p, s in enumerate(signature.split(",")) if p in t.ARMOR})


def prepare(context, key, side, rewards):
    """The profile, its two standard lists and every one-group change the lists allowed suggest."""
    cls, spec = key.split()[0], sim.rules.dungeon_specializations(sim.db)[key]
    sim.ns.SetSide(sim.ns, side)
    sim.ns.SetPvPRewards(sim.ns, "pve", False)
    name, p, rotation, cases = rt.options(context, key, side, "raid")
    effects = {}
    for e in sim.ns.Enchants.For(cls, spec, 1).values():
        found = sim.enchants.get(e.ids[1], ())
        if len(found) == 1:
            effects[e.key] = next(iter(found))

    def piece(pick, pos):
        return focus.item_piece(pick, pos, sim.db, effects, context[2])

    tables = [slots_of(cls, spec, rewards) for rewards in (False, True)]
    listed = [piece(focus.assigned(pos, tables[1]), pos) for pos in range(17)]
    changes = {}
    for group in (*focus.SLOTS[:10], "finger", "trinket", "weapons", "ranged"):
        places = focus.GROUPS.get(group) or (focus.SLOTS.index(group),)
        for table in tables if rewards else tables[:1]:
            for choice in focus.variants(group, table, sim.db, name):
                parts = {pos: piece(pick, pos) for pos, pick in zip(places, choice, strict=True)}
                changes.setdefault((group, json.dumps(parts, sort_keys=True)), (group, parts))
    sim.ns.SetPvPRewards(sim.ns, "pve", rewards)   # the armor search reads the list again
    return name, p, rotation, cases[0][1], listed, list(changes.values())


def reference(compare, starts, changes, side):
    """Climb from both lists: the best change of each group, then all of them together, twice."""
    found = {}
    for start in starts:
        gear = start
        for turn in range(2):
            trials = [("base", gear)]
            for group, parts in changes:
                trial = gear.copy()
                for pos, part in parts.items():
                    trial[pos] = part
                if trial != gear and legal(trial, side):
                    trials.append((group, trial))
            best = {}
            for row in compare(trials, 128, SEEDS["screen"] + turn)[1:]:
                if row["gain"] > max(1, 2 * row["se"], best.get(row["group"], {}).get("gain", 0)):
                    best[row["group"]] = row
            if not best:
                break
            ranked = sorted(best.values(), key=lambda r: -r["gain"])
            options = [("base", gear)] + [(r["group"], r["gear"]) for r in ranked]
            for count in range(2, len(ranked) + 1):
                joint = gear.copy()
                for row in ranked[:count]:
                    for pos, (old, new) in enumerate(zip(gear, row["gear"], strict=True)):
                        if old != new:
                            joint[pos] = new
                if legal(joint, side):
                    options.append(("joint", joint))
            rows = compare(options, 512, SEEDS["confirm"] + turn)
            winner = max(rows, key=lambda r: r["gain"])
            if winner["gain"] <= max(1, 3 * winner["se"]):
                break
            gear = winner["gear"]
        found.setdefault(t.ids(gear), gear)
    return list(found.values())


def run(context, key, side, cap, rewards, known=()):
    start = time.monotonic()
    sim.ns.RankCap = lambda *_: cap
    sim.ns.SetOption(sim.ns, "availableNow", False)
    sim.ns.SetOption(sim.ns, "availableNow", True)
    name, p, rotation, measured, listed, changes = prepare(context, key, side, rewards)

    def compare(trials, count, seed):
        for label, gear in trials:
            if not legal(gear, side, 2):
                raise ValueError((name, label, t.ids(gear)))
        return rt.compare(context[0], name, "raid", p, rotation, side, trials, count, seed)

    if not legal(listed, side):
        raise ValueError((name, "standard list with PvP rewards", t.ids(listed)))
    # More pieces allowed cannot make a worse outfit: the search also starts from what the control found (known).
    peaks = reference(compare, [measured, listed, *known] if rewards else [measured], changes, side)
    # The standard list is the zero of every gain below.
    rows = compare([("listed", listed)] + [("peak", g) for g in peaks], 2000, SEEDS["confirm"] + 9)
    peak = max(rows[1:], key=lambda r: r["gain"])["gear"]

    cls, spec, _ = name.split("-")
    old = sim.ns.data.tierOutfits[f"pve:{cls}:{spec}:{side}"]
    old = old and (old.both or old[1])
    candidates = {}
    for gear in [measured] + ([outfit(measured, old.plain)] if old else []):
        for pos in t.ARMOR:
            candidates.setdefault(pos, []).append(gear[pos]["id"])

    def gather(db, cls, spec, side, mode, base, tiers):
        options, dungeon = SEARCH(db, cls, spec, side, mode, base, tiers)
        for pos, (plain, sets, dungeons) in options.items():
            extra = [i for i in candidates[pos] if i not in tiers and i not in dungeon and "r" not in db.items[i]["flags"]
                     and not db.items[i].get("limit")]
            options[pos] = (list(dict.fromkeys(plain + extra)), sets, dungeons)
        return options, dungeon

    folder = ROOT / (f"cap-{cap}" if rewards else f"control-{cap}")
    t.ROOT, t.gather, kept = folder, gather, (t.ROOT, t.gather, rt.options)
    rt.options = lambda *_: (name, p, rotation, [("base", peak)])
    try:
        t.run(context, key, side, "raid", t.catalog(sim.db))
    finally:
        t.ROOT, t.gather, rt.options = kept
    study = sim.pack.read(folder / "raid" / (name + ".json"))
    tiers = t.catalog(sim.db)

    def worn(row):
        return t.equip(peak, {pos: row["ids"][pos] for pos in t.ARMOR})

    finalists = {"listed": listed, "measured": measured, "peak": peak}
    if old:
        finalists["old plain"] = outfit(measured, old.plain)
        if old.set:
            finalists["old set"] = outfit(measured, old.set)
    solo = {int(k): v for k, v in study["solo"].items()}
    finalists["plain"] = t.equip(peak, solo)
    for craft in (1, 2):
        rows = [r for r in study["final"] if r["features"][2] <= craft]
        finalists[f"best {craft}"] = worn(max(rows, key=lambda r: r["gain"]))
    for number, gear in enumerate(known):
        finalists[f"control {number + 1}"] = gear
    unique = {}
    for label, gear in finalists.items():
        unique.setdefault(json.dumps(gear, sort_keys=True), (label, gear))
    rows = compare(list(unique.values()), 8000, SEEDS["final"])
    by_gear = {json.dumps(r["gear"], sort_keys=True): r for r in rows}
    result = {}
    for label, gear in finalists.items():
        row = by_gear[json.dumps(gear, sort_keys=True)]
        result[label] = dict(gear=gear, gain=row["gain"], se=row["se"],
                             tier=sum(i in tiers for i in t.ids(gear)))
    t.save(folder / "final" / (name + ".json"), dict(name=name, cap=cap, changes=len(changes), final=result))
    print(name, "cap" if rewards else "control", cap, round(time.monotonic() - start, 1), "s",
          {k: f"{v['gain']:+.1f}±{v['se']:.1f} ({v['tier']} T1)" for k, v in result.items()}, flush=True)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("keys", nargs="*", help='profiles such as "MAGE 3"; all the raid DPS ones by default')
    cli.add_argument("--side", default="ah")
    cli.add_argument("--cap", type=int, nargs="+", required=True, help="the PvP rank the week allows")
    cli.add_argument("--control", action="store_true", help="run the same search without the rewards too")
    args = cli.parse_args()
    context = rt.setup()
    sim.WORK = LIVE   # the engine with both item hotfixes
    for cap in args.cap:
        for key in args.keys or sorted(context[1]):
            for side in args.side:
                known = ()
                if args.control:
                    found = run(context, key, side, cap, False)
                    known = [found["best 1"]["gear"], found["peak"]["gear"], found["plain"]["gear"]]
                run(context, key, side, cap, True, known)


if __name__ == "__main__":
    main()
