"""Count Soulrip on documented casts with observable, unambiguous projectile windows."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from math import sqrt
from pathlib import Path
import re
from statistics import NormalDist

from raid_sim_campaign import read, save


DIRECT = {"Mind Blast", "Shadow Bolt", "Shadow Word: Death", "Death Coil", "Wrack"}
PERIODIC = {"Corruption", "Mind Flay", "Siphon Life", "Shadow Word: Pain", "Devouring Plague",
            "Bane of Agony", "Bane of Doom", "Drain Life"}
OTHER_TARGETED = {"Curse of the Elements", "Curse of Weakness", "Curse of Tongues", "Vampiric Embrace",
                  "Dispel Magic", "Astral Weakness", "Emerald Weakness", "Analyzing Weaknesses"}
AREA = {"Goblin Sapper Charge", "Dense Dynamite", "SAF-T Clever Dynamite", "Hellfire", "Unstable Dream"}
WINDOWS = (1000, 1600, 2300)


def rate(k, n):
    if not n:
        return dict(procs=k, casts=n)
    z = NormalDist().inv_cdf(.975)
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return dict(procs=k, casts=n, proportion=p, lower95=max(0, c - half), upper95=min(1, c + half))


def measure(data, window):
    by = {}
    for r in data:
        casts = [(t, re.sub(r"\s+[\d.]+ sec$", "", s.strip()), target) for t, s, target in r["casts"]]
        stop = sum(v * w for v, w in zip(map(int, r["duration"].split(":")), (60000, 1000), strict=True))
        series = Counter()
        all_events = [c for c in casts if c[1] in DIRECT | PERIODIC | OTHER_TARGETED | AREA]
        matched, ambiguous = 0, 0
        for timestamp, target, _ in r["procs"]:
            hits = [c for c in all_events if c[1] in DIRECT | PERIODIC and c[2] == target and 0 <= timestamp-c[0] <= window]
            matched += bool(hits)
            ambiguous += len(hits) > 1
        for i, (t, spell, target) in enumerate(all_events):
            if not target or spell not in DIRECT | PERIODIC:
                continue
            series["broadCasts"] += 1
            if t < window or t + window > stop:
                continue
            # Use only isolated candidates. Another possible cast on any target could
            # put the item on cooldown. Untargeted AoE and ambiguous debuffs also veto a window.
            if any(j != i and abs(t - c[0]) <= window for j, c in enumerate(all_events)):
                continue
            if any(0 <= t - p[0] < 1000 for p in r["procs"]):
                continue
            events = [p for p in r["procs"] if p[1] == target and 0 <= p[0]-t <= window]
            if len(events) > 1:
                raise ValueError("Multiple projectiles in an isolated cast window")
            series["isolated"] += 1
            series["positive"] += bool(events)
        key = r["gear"]
        if key in by:
            raise ValueError("Duplicate encounter and character")
        by[key] = dict(series, report=r["report"], fight=r["fight"],
                       actor=r["source"], matched=matched, ambiguous=ambiguous,
                       impacts=len(r["procs"]), casting=r["castEvents"], procs=r["procEvents"])
    return dict(byFight=by, isolated=rate(sum(s.get("positive", 0) for s in by.values()),
                                          sum(s.get("isolated", 0) for s in by.values())),
                broadCasts=sum(s.get("broadCasts", 0) for s in by.values()),
                matched=sum(s["matched"] for s in by.values()), ambiguous=sum(s["ambiguous"] for s in by.values()))


def audit(path):
    data = read(path)
    if len(data) != 12 or sum(len(r["casts"]) for r in data) != 1416 or sum(len(r["procs"]) for r in data) != 48:
        raise ValueError("Unrecognised Soulrip report")
    return dict(item=278229, spell=1307288, cooldownMs=1000, inputSHA256=sha256(path.read_bytes()).hexdigest(),
                fights=len(data), wearers=len({r["player"] for r in data}), displayedCasts=1416, procEvents=48,
                damagingCastDefinitions=sorted(DIRECT | PERIODIC), excludedPossibleTriggers=sorted(OTHER_TARGETED | AREA),
                windows={w: measure(data, w) for w in WINDOWS},
                limits="Rank-selected encounters from five wearers. Same-target matching, projectile distance, "
                       "post-cast spell eligibility and cooldown timing are uncertain. Isolating casts selects "
                       "rotation gaps. Wilson intervals describe this conditional sample. No universal server rate.")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("input", type=Path)
    cli.add_argument("--out", type=Path, default=Path(__file__).parent / "corrections/raid_soulrip_casts.json")
    args = cli.parse_args()
    result = audit(args.input)
    save(args.out, result)
    for w, row in result["windows"].items():
        print(w, row["isolated"], row["broadCasts"], row["matched"], row["ambiguous"])
