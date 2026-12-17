"""Third look at the outfits of tier_pvp.py: keep only the changes that earn their place. Writes only to the cache.

A change stays when it is worth more than 1 DPS, and when it still loses nothing with the rates read in combat
logs cut in half. Changes leave one at a time, the worst first; what remains meets the published outfit again on
fights never used before. Give profile names to share the work between processes, then --join their results.
"""

import sys

import tier_campaign as t
import tier_pvp
import tier_review as review
from raid_fix_stats import sim

import raid_fix_trials as rt

ROOT = tier_pvp.ROOT
GROUPS = [(p,) for p in (*range(10), 16)] + [(10, 11), (12, 13), (14, 15)]
SEED, CHECK = 161605, 161606


def duel(parent, name, trials, count, seed, mob=0, half=False):
    kept = review.N, review.SEED
    review.N, review.SEED = count, seed
    try:
        return review.duel(parent, name, trials, mob, half)
    finally:
        review.N, review.SEED = kept


def trim(parent, name, old, new, avoid=()):
    """avoid: pieces of the old outfit that must not come back."""
    gear, dropped = list(new), []
    while True:
        undone = []
        for places in GROUPS:
            trial = list(gear)
            for p in places:
                trial[p] = old[p]
            ids = lambda g: sorted(g[p].get("id", 0) for p in places)
            if ids(trial) != ids(gear) and not set(ids(trial)) & set(avoid) and tier_pvp.legal(trial, name[-1], 2):
                undone.append((places, trial))
        if not undone:
            return gear, dropped, []
        trials = [("new", gear)] + undone
        full = [-g for g, _ in duel(parent, name, trials, 4000, SEED)[1:]]
        half = [-g for g, _ in duel(parent, name, trials, 4000, SEED, half=True)[1:]]
        worth = [dict(places=places, full=f, half=h) for (places, _), f, h in zip(undone, full, half, strict=True)]
        bad = [(min(w["full"] - 1, w["half"]), i) for i, w in enumerate(worth) if w["full"] <= 1 or w["half"] <= 0]
        if not bad:
            return gear, dropped, worth
        _, i = min(bad)
        dropped.append(dict(worth[i], item=[gear[p].get("id", 0) for p in worth[i]["places"]]))
        gear = undone[i][1]


def main():
    wanted = sys.argv[1:]
    parts = ROOT / "trimmed"
    if wanted == ["--join"]:
        order = {(c["mode"], c["name"]): n for n, c in enumerate(sim.pack.read(ROOT / "review.json"))}
        rows = [r for path in parts.glob("*.json") for r in sim.pack.read(path)]
        if sorted((r["mode"], r["name"]) for r in rows) != sorted(order):
            raise ValueError("some outfits are missing or trimmed twice")
        t.save(ROOT / "trimmed.json", sorted(rows, key=lambda r: order[r["mode"], r["name"]]))
        return
    target = parts / (wanted[0] + ".json") if wanted else ROOT / "trimmed.json"
    parent = rt.setup()[0]
    names, result, seen = sim.ns.Items, [], {}
    # The raid piece of a set keeps its place over the crafted one, which a player may wear only once.
    crafts = {i for i in t.catalog(sim.db) if sim.db.items[i]["limit"] == "ArtisansTier"}
    label = lambda gear, places: " + ".join(names.Name(gear[p]["id"]) for p in places if gear[p].get("id"))
    for case in sim.pack.read(ROOT / "review.json"):
        name, mode = case["name"], case["mode"]
        if wanted and name not in wanted:
            continue
        rows = sim.pack.read(ROOT / mode / "final" / (name + ".json"))["final"]
        old, new = (max((rows[k] for k in keys if k in rows), key=lambda r: r["gain"])["gear"]
                    for keys in (review.OLD, review.NEW))
        key = name, t.ids(old), t.ids(new)
        if key not in seen:
            gear, dropped, worth = trim(parent, name, old, new, crafts)
            pair = [("old", old), ("trimmed", gear), ("found", new)]
            fights = duel(parent, name, pair, 8000, CHECK)
            seen[key] = dict(
                old=old, gear=gear, gain=fights[1][0], se=fights[1][1], found=fights[2][0],
                half=duel(parent, name, pair, 8000, CHECK, half=True)[1],
                mobs={k: duel(parent, name, pair[:2], 4000, CHECK, mob)[1] for k, mob in review.MOBS.items()},
                dropped=[dict(d, name=label(new, d["places"])) for d in dropped],
                changes=[dict(w, old=label(old, w["places"]), new=label(gear, w["places"])) for w in worth])
        row = dict(mode=mode, name=name, **seen[key])
        result.append(row)
        worst = min(row["mobs"].items(), key=lambda m: m[1][0])
        print(mode[:3], name, f"{row['gain']:+.1f}±{row['se']:.1f} (found {row['found']:+.1f}) half {row['half'][0]:+.1f}",
              f"worst {worst[0]} {worst[1][0]:+.1f} | dropped", [d["name"] for d in row["dropped"]], "| kept",
              "; ".join(f"{c['old']} -> {c['new']} {c['full']:+.1f}/{c['half']:+.1f}" for c in row["changes"]), flush=True)
        t.save(target, result)


if __name__ == "__main__":
    main()
