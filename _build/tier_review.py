"""Second look at the outfits tier_pvp.py found, before anything is published. Writes only to the cache.

Each winner meets the outfit it would replace on fresh seeds: on the neutral boss, with every effect whose
rate was read in combat logs cut in half, against each kind of creature, and with each change undone alone.
With --cases it only lists the outfits for tier_trim.py, which measures them again by itself.
"""

import sys

import raid_fix_trials as rt
import tier_campaign as t
import tier_pvp
from raid_fix_stats import sim
from raid_fix_wave2 import HALF, LIVE

ROOT = tier_pvp.ROOT
SEED = 161604
N = 4000
MOBS = {"beast": 1, "demon": 2, "dragonkin": 3, "elemental": 4, "giant": 5, "humanoid": 6, "undead": 8}
NEW = ("peak", "best 1", "plain", "control 1", "control 2", "control 3")
OLD = ("measured", "old plain", "old set")


def duel(parent, name, trials, mob=0, half=False):
    """Every trial against the first one, on the same fights."""
    requests = [rt.raid_request(parent, name, gear, N, SEED + mob) for _, gear in trials]
    for req in requests:
        if mob:
            req["encounter"]["targets"][0]["mobType"] = mob
    kept, sim.WORK = sim.WORK, HALF if half else LIVE
    try:
        rows = sim.cached("raid", requests)
    finally:
        sim.WORK = kept
    return [sim.pack.difference(r["Damage"], rows[0]["Damage"]) for r in rows]


def main():
    parent = rt.setup()[0]
    names, result = sim.ns.Items, []
    for mode in ("control-7", "cap-7"):
        for path in sorted((ROOT / mode / "final").glob("*.json")):
            data = sim.pack.read(path)
            rows, name = data["final"], data["name"]
            old, new = (max((rows[k] for k in keys if k in rows), key=lambda r: r["gain"]) for keys in (OLD, NEW))
            if new["gain"] - old["gain"] <= max(1, 3 * (new["se"] + old["se"])):
                continue
            if "--cases" in sys.argv:
                result.append(dict(mode=mode, name=name))
                continue
            trials = [("old", old["gear"]), ("new", new["gear"])]
            groups = [(p,) for p in (*range(10), 16)] + [(10, 11), (12, 13), (14, 15)]
            for places in groups:
                undone = list(new["gear"])
                for p in places:
                    undone[p] = old["gear"][p]
                ids = lambda gear: sorted(gear[p].get("id", 0) for p in places)
                if ids(undone) != ids(new["gear"]) and tier_pvp.legal(undone, name[-1], 2):
                    trials.append((places, undone))
            rows = duel(parent, name, trials)
            gain, se = rows[1]
            row = dict(mode=mode, name=name, gain=gain, se=se, half=duel(parent, name, trials[:2], half=True)[1],
                       mobs={k: duel(parent, name, trials[:2], mob)[1] for k, mob in MOBS.items()}, pieces=[])
            for (places, _), (g, e) in zip(trials[2:], rows[2:], strict=True):
                label = lambda gear: " + ".join(names.Name(gear[p]["id"]) for p in places if gear[p].get("id"))
                row["pieces"].append(dict(slot=t.SLOTS[places[0]], old=label(old["gear"]), new=label(new["gear"]),
                                          worth=gain - g, se=e + se))
            result.append(row)
            worst = min(row["mobs"].items(), key=lambda m: m[1][0])
            print(mode[:3], name, f"{gain:+.1f}±{se:.1f} | half procs {row['half'][0]:+.1f} | worst {worst[0]} {worst[1][0]:+.1f} |",
                  "; ".join(f"{p['slot']} {p['old']} -> {p['new']} {p['worth']:+.1f}" for p in row["pieces"]), flush=True)
    t.save(ROOT / "review.json", result)


if __name__ == "__main__":
    main()
