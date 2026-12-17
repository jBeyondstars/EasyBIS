"""Recheck caster trinket pairs in both orders with explicit activation timing."""

# ruff: noqa: E402
from copy import deepcopy
from pathlib import Path
from statistics import fmean
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase1_next_outfits as check
from phase1_next_low import LOW

x = check.x
sim = x.sim
N = 4000
SEEDS = (139143, 139144)


def compare(p, s, rot, gear, pairs, root):
    sim.WORK = root
    labels = []
    sj = []
    rj = []
    for first, second in pairs:
        trial = deepcopy(gear)
        trial["items"][13] = {"id": second}
        tag, short, long = sim.tasks(p, s, rot, trial, [("trinket", first)], N)
        labels.append(tag[0])
        sj.extend(short)
        rj.extend(long)
    for req in sj:
        req["simOptions"]["randomSeed"] = str(SEEDS[0])
    for req in rj:
        req["Request"]["simOptions"]["randomSeed"] = str(SEEDS[1])
    packs = iter(sim.cached("batch", sj))
    runs = iter(sim.cached("route", rj))
    results = {}
    for pair, (_, so, ro) in zip(pairs, labels, strict=True):
        a, ai, _ = sim.select_pack(so, [next(packs) for _ in so])
        b, bi = sim.route.measure_options(ro, [next(runs) for _ in ro])
        sim.combined._route_evidence(bi, N, p.get("requiredPet"), uses_mana=True)
        if len(a) != N or len(b) != N:
            raise ValueError("Missing samples")
        results[pair] = (
            (a, b),
            dict(
                pack=ai.get("activatedWeapons", []), route=bi.get("activation", []), wave=bi.get("usePack", 0)
            ),
        )
    return results


def run(precision=False):
    archive = x.setup()
    dest = x.WORK / ("precision" if precision else "timing")
    dest.mkdir(exist_ok=True)
    for k in (
        ["MAGE 3"]
        if precision
        else [
            "MAGE 3",
            "DRUID 1",
            "WARLOCK 2",
            "WARLOCK 1",
            "MAGE 1",
            "MAGE 2",
            "SHAMAN 1",
            "PRIEST 3",
            "WARLOCK 3",
        ]
    ):
        for s in "ah":
            sim.WORK = x.WORK
            p, rot, gear, _ = sim.prepare(k, s)
            sim.profile = p
            e = sim.pack.read(x.WORK / "targeted" / (k + s + ".json"))
            old = x.old.rankings(sim.db, sim.profiles[k], archive[k]["sides"][s])
            new = x.old.rankings(sim.db, sim.profiles[k], e["record"])
            gear = {"items": check.equip(new, gear)}
            before = tuple(check.goals(old, "trinket"))
            after = tuple(check.goals(new, "trinket"))
            pairs = list(dict.fromkeys([before, after, *[(278304, i) for i in before if i != 278304]]))
            pairs = list(dict.fromkeys([*pairs, *[t[::-1] for t in pairs]]))
            if precision:
                # Freeze item order choices from the independent pilot.
                pilot = sim.pack.read(x.WORK / "timing" / (k + s + ".json"))
                pairs = [
                    tuple(
                        max(
                            (r for r in pilot["rows"] if set(r["pair"]) == set(target)),
                            key=lambda r: r["native"]["gain"],
                        )["pair"]
                    )
                    for target in [before, after]
                ]
            native = compare(p, s, rot, gear, pairs, x.WORK)
            low = {**native, **compare(p, s, rot, gear, [t for t in pairs if 278304 in t], LOW)}
            rows = []
            for pair in pairs:
                data = dict(pair=pair)
                for label, result in [("native", native), ("low", low)]:
                    a0, b0 = result[pairs[0]][0]
                    choices = [pair for pair in pairs if set(pair) == set(before)]
                    ref = max(
                        choices,
                        key=lambda q: sum(
                            fmean(arr) / fmean(base) for arr, base in zip(result[q][0], (a0, b0), strict=True)
                        ),
                    )
                    data[label] = dict(
                        **check.compare(result[pair][0], result[ref][0]),
                        reference=ref,
                        activation=result[pair][1],
                    )
                rows.append(data)
            sim.route.save(
                dest / (k + s + ".json"),
                dict(
                    key=k,
                    side=s,
                    revision=x.REVISION,
                    iterations=N,
                    seeds=SEEDS,
                    before=before,
                    after=after,
                    rows=rows,
                ),
            )
            winner = max(rows, key=lambda r: r["native"]["gain"])
            print(
                time.strftime("%H:%M:%S"),
                k,
                s,
                winner["pair"],
                round(winner["native"]["gain"], 3),
                flush=True,
            )


if __name__ == "__main__":
    precision = "--precision" in sys.argv
    if precision:
        N = 20000
        SEEDS = (139146, 139147)
    run(precision)
