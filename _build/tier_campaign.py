"""Phase 1 T1 campaign: compare legal armor combinations on the installed weapon/rotation."""

from collections import Counter
from itertools import combinations
import json
import sys
import time

import raid_fix_trials as rt
from raid_fix_stats import WORK, sim
import audited_gear as ag
from raid_sim_profiles import SLOTS, gear_problem

ROOT = WORK / "all-sets"
ARMOR = tuple(SLOTS.index(k) for k in ag.ARMOR)
INV = {1: 0, 3: 2, 5: 4, 20: 4, 9: 5, 10: 6, 6: 7, 7: 8, 8: 9}
SETS = {
    "MAGE": 2098,
    "ROGUE": 2099,
    "WARLOCK": 2100,
    "HUNTER": 2101,
    "WARRIOR": 2102,
    "PRIEST": 2105,
    "PALADIN": 2106,
    "SHAMAN": 2111,
    "DRUID": 2114,
}
SPECIAL = {
    ("DRUID", 2): 2113,
    ("DRUID", 3): 2112,
    ("DRUID", 4): 2115,
    ("PRIEST", 1): 2104,
    ("PRIEST", 2): 2104,
    ("SHAMAN", 2): 2110,
    ("SHAMAN", 3): 2109,
    ("PALADIN", 1): 2107,
    ("PALADIN", 2): 2108,
    ("WARRIOR", 3): 2103,
}


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")


def catalog(db):
    native = sim.pack.read(WORK / "db.json")["items"]
    tiers = {
        i["id"]: i["setId"]
        for i in native
        if 2098 <= i.get("setId", 0) <= 2115 and i["id"] in db.items
    }
    if Counter(tiers.values()) != Counter({i: 10 for i in range(2098, 2116)}):
        raise ValueError("Check confirmed tier rewards and craft limits")
    return tiers


def ids(gear):
    return tuple(i.get("id", 0) for i in gear)


def with_raid_pieces(db, tiers, gear):
    """The same outfit with the raid piece of each crafted set piece."""
    crafted = {i for i in tiers if db.items[i]["limit"] == "ArtisansTier"}
    place = lambda i: (tiers[i], INV[db.gear[i]["inv"]])
    raid = {place(i): i for i in tiers if i not in crafted}
    return equip(gear, {place(i)[1]: raid[place(i)] for i in ids(gear) if i in crafted})


def equip(base, change):
    result = base.copy()
    for pos, i in change.items():
        if base[pos].get("id") == i:
            continue
        result[pos] = {k: v for k, v in base[pos].items() if k != "randomSuffix"}
        result[pos]["id"] = i
    return result


def gather(db, cls, spec, side, mode, base, tiers):
    target = SPECIAL.get((cls, spec), SETS[cls])
    dungeon = {
        i
        for i, g in ag.SET_OF.items()
        if ag.DUNGEON_OWNERS.get(g) == cls and i in db.items
    }
    options = {}
    raid = sim.ns.Ladders.For(cls, spec, "pve")
    aoe = sim.ns.Rows.AoeList(cls, spec)
    for pos in ARMOR:
        k = SLOTS[pos]
        block = aoe[k] if mode == "aoe" else None
        live = [p.id for p in raid[k].alts.values() if not p.option and not p.suffix]
        if block:
            live = [block[n][1] for n in range(1, len(block) + 1)] + live
        live = list(dict.fromkeys([base[pos]["id"]] + live))

        def valid(i):
            return (
                i in sim.native
                and i in db.items
                and db.items[i]["side"] in ("", side, None)
                and not db.items[i].get("limit")
                and (
                    "r" not in db.items[i]["flags"]
                    or (i == base[pos]["id"] and base[pos].get("randomSuffix"))
                )
            )

        plain = [i for i in live if i not in tiers and i not in dungeon and valid(i)][
            :4
        ]
        if not plain:
            raise ValueError((cls, spec, k, live))
        sets = [
            i for i, g in tiers.items() if g == target and INV[db.gear[i]["inv"]] == pos
        ]
        dungeons = sorted(
            i for i in dungeon if valid(i) and INV[db.gear[i]["inv"]] == pos
        )
        options[pos] = (plain, sets, dungeons)
    return options, dungeon


def run(context, key, side, mode, tiers):
    start = time.monotonic()
    name, p, rotation, initial = rt.options(context, key, side, mode)
    file = ROOT / mode / (name + ".json")
    cls, n, _ = name.split("-")
    base = initial[0][1]
    if file.exists() and sim.pack.read(file)["base"] == base:
        return
    opts, dungeon = gather(sim.db, cls, int(n), side, mode, base, tiers)

    def crafted(i):
        return sim.db.items[i].get("limit") == "ArtisansTier"

    def features(gear):
        items = ids(gear)
        return (
            sum(i in tiers for i in items),
            sum(i in dungeon for i in items),
            sum(crafted(i) for i in items if i),
        )

    def compare(trials, count, seed):
        for label, g in trials:
            if gear_problem(g, sim.db, side, 2):
                raise ValueError((name, label, g))
        return rt.compare(
            context[0], name, mode, p, rotation, side, trials, count, seed
        )

    # No T1 or class dungeon bonus is active during the isolated substitutions.
    blank = equip(base, {pos: plain[0] for pos, (plain, _, _) in opts.items()})
    substitutions = [("blank", blank)]
    for pos, parts in opts.items():
        for family in parts:
            for i in family:
                if i != blank[pos]["id"]:
                    substitutions.append((str(i), equip(blank, {pos: i})))
    raw = compare(substitutions, 64, 151521)
    values = {blank[pos]["id"]: 0 for pos in ARMOR}
    values.update({int(r["group"]): r["gain"] for r in raw[1:]})
    solo = {pos: max(parts[0], key=values.get) for pos, parts in opts.items()}
    plain = equip(base, solo)
    trials = {}

    def add(label, g):
        if not gear_problem(g, sim.db, side, 2):
            trials.setdefault(ids(g), (label, g))

    add("live", base)
    add("plain", plain)
    for cap in (1, 2):
        for length in range(7):
            choices = []
            for take in combinations(
                [pos for pos, (_, t, _) in opts.items() if t], length
            ):
                selected = {pos: max(opts[pos][1], key=values.get) for pos in take}
                while sum(map(crafted, selected.values())) > cap:
                    swaps = [
                        (values[i] - values[j], pos, j)
                        for pos, i in selected.items()
                        if crafted(i)
                        for j in opts[pos][1]
                        if not crafted(j)
                    ]
                    if not swaps:
                        break
                    _, pos, j = min(swaps)
                    selected[pos] = j
                if sum(map(crafted, selected.values())) > cap:
                    continue
                g = equip(plain, selected)
                add("tier", g)
                choices.append((sum(values[g[pos]["id"]] for pos in ARMOR), g))
            # For each T1 count include mixes optimized for dungeon thresholds.
            for d in (3, 4, 6, 8):
                if d + length > 8:
                    continue
                mixes = []
                for score, g in choices:
                    changes = []
                    for pos, (_, _, dd) in opts.items():
                        if dd and g[pos]["id"] not in tiers:
                            i = max(dd, key=values.get)
                            changes.append((values[i] - values[g[pos]["id"]], pos, i))
                    changes.sort(reverse=True)
                    if len(changes) >= d:
                        mixes.append(
                            (
                                score + sum(x[0] for x in changes[:d]),
                                equip(g, {pos: i for _, pos, i in changes[:d]}),
                            )
                        )
                if mixes:
                    add("mixed", max(mixes, key=lambda pair: pair[0])[1])
    screen = compare(list(trials.values()), 64, 151522)
    # Keep one finalist per T1 count, a mixed-set challenger and the previous outfit.
    shortlist = {ids(base): ("live", base), ids(plain): ("plain", plain)}
    for cap in (1, 2):
        eligible = [r for r in screen if features(r["gear"])[2] <= cap]
        for k in range(8):
            group = [
                r
                for r in eligible
                if (
                    features(r["gear"])[0] == k
                    if k < 7
                    else features(r["gear"])[1] >= 3
                )
            ]
            if group:
                winner = max(group, key=lambda r: r["gain"])
                shortlist.setdefault(
                    ids(winner["gear"]), (winner["group"], winner["gear"])
                )
    # The standard list may wear a crafted piece chosen before its raid version was known.
    raid = with_raid_pieces(sim.db, tiers, base)
    shortlist.setdefault(ids(raid), ("raid pieces", raid))
    confirm = compare(list(shortlist.values()), 512, 151523)
    review = {ids(g): (label, g) for label, g in (("live", base), ("plain", plain), ("raid pieces", raid))}
    for cap in (1, 2):
        eligible = [r for r in confirm if features(r["gear"])[2] <= cap]
        for group in (eligible, [r for r in eligible if features(r["gear"])[0] == 0]):
            if group:
                w = max(group, key=lambda r: r["gain"])
                review.setdefault(ids(w["gear"]), (w["group"], w["gear"]))
    final = compare(list(review.values()), 2000, 151524)

    def summary(row):
        return dict(
            ids=ids(row["gear"]),
            features=features(row["gear"]),
            gain=row["gain"],
            se=row["se"],
            components=row["components"],
        )

    save(
        file,
        dict(
            name=name,
            mode=mode,
            base=base,
            blank=blank,
            solo=solo,
            values=values,
            screen=list(map(summary, screen)),
            confirm=list(map(summary, confirm)),
            final=list(map(summary, final)),
        ),
    )
    print(
        mode,
        name,
        len(raw),
        len(screen),
        len(confirm),
        len(final),
        round(time.monotonic() - start, 1),
        flush=True,
    )


def main():
    context = rt.setup()
    tiers = catalog(sim.db)
    for mode in ("raid", "aoe"):
        for key in sorted(context[1]):
            for side in "ah":
                if len(sys.argv) > 1 and mode not in sys.argv[1:]:
                    continue
                run(context, key, side, mode, tiers)


if __name__ == "__main__":
    main()
