"""Test true single-slot equivalences on a verified final ring pair using simultaneous bounds."""

from itertools import combinations
from math import comb
from statistics import NormalDist

import raid_dps_equiv_nonwar as m
import raid_dps_equiv_nonwar_rings as rings


def classify(geared, trials, root, contrast, rr, bench, critical):
    if any(c["lower"] > 1 for c in contrast.values()):
        return [], [], {}, set()
    near = {k for k, c in contrast.items() if c["upper"] >= -1}
    one = {k for k in near if sum(x != y for x, y in zip(geared, trials[k])) == 1}
    hopeful = {k for k in one if contrast[k]["lower"] < 1 and contrast[k]["upper"] > -1}
    plausible = {k for k in near if contrast[k]["upper"] >= 0}
    requested = set()
    confirmed = []
    for k in sorted(hopeful):
        ci = contrast[k]
        if not m.equiv.equivalence(ci):
            requested.update((root, k))
            continue
        safe = True
        for other in near - {k}:
            # If both CIs are simultaneous, disjoint ordered bounds also prove dominance.
            if contrast[other]["upper"] < ci["lower"]:
                continue
            direct = m.paired(k, other, rr, bench, critical)
            if direct["upper"] < 0:
                continue
            if other in plausible and not m.equiv.equivalence(contrast[other]):
                safe = False
                requested.update((root, k, other))
            elif not m.equiv.equivalence(direct):
                safe = False
                requested.update((root, k, other))
        if safe:
            confirmed.append(k)
    finals = confirmed
    possible = sorted(hopeful - set(confirmed))
    excluded = {k: c for k, c in contrast.items() if k not in near}
    joint = all(
        m.equiv.equivalence(m.paired(a, b, rr, bench, critical))
        for a, b in combinations(confirmed, 2)
    )
    if not joint:
        requested.update(confirmed)
        finals = []
    return finals, possible, excluded, requested


def verify(name, geared, trials, bench, limit=None):
    root = m.joint.signature(geared)
    if root not in trials:
        raise ValueError(f"{name}: worn ring order missing")
    critical = NormalDist().inv_cdf(
        1 - 0.0125 / (2 * len(m.LOOKS) * comb(len(trials), 2))
    )
    rr = {k: {} for k in trials}
    todo = set(trials)
    finals = []
    contrast = {}
    possible = []
    excluded = {}
    for j in range(limit or len(m.LOOKS)):
        if not todo:
            break
        rings.advance(bench, name, trials, rr, todo, j)
        bench.flush()
        contrast = {
            k: m.paired(root, k, rr, bench, critical) for k in trials if k != root
        }
        finals, possible, excluded, requested = classify(
            geared, trials, root, contrast, rr, bench, critical
        )
        todo = requested
        if not todo:
            break
    # Changing the equipped pair also reorders the two positions for some legal
    # competitors. Resolve threats to the equipped pair in that exact ordering,
    # even when a different finalist already beat that competitor directly.
    for j in range(1, limit or len(m.LOOKS)):
        threats = {
            k
            for k, ci in contrast.items()
            if ci["upper"] >= -1 and not m.equiv.equivalence(ci)
        }
        short = {k for k in threats if m.LOOKS[j][1] not in rr[k]}
        if not short:
            continue
        rings.advance(bench, name, trials, rr, short | {root}, j)
        bench.flush()
        for k in short:
            contrast[k] = m.paired(root, k, rr, bench, critical)
    finals, possible, excluded, _ = classify(
        geared, trials, root, contrast, rr, bench, critical
    )
    if any(v["upper"] >= 0 and not m.equiv.equivalence(v) for v in contrast.values()):
        finals = []
    records = []
    for pos in (10, 11):
        opts = []
        for k in finals:
            if trials[k][pos] == geared[pos] or trials[k][21 - pos] != geared[21 - pos]:
                continue
            ci = contrast[k]
            item = trials[k][pos]
            opts.append(
                dict(
                    id=item["id"],
                    suffix=item.get("randomSuffix", 0),
                    **{a: ci[a] for a in ("delta", "lower", "upper", "n")},
                )
            )
        if opts:
            records.append(
                dict(
                    profile=name,
                    reference=m.focus.ids(geared),
                    referenceSuffixes=[i.get("randomSuffix", 0) for i in geared],
                    position=pos,
                    primary=geared[pos]["id"],
                    primarySuffix=geared[pos].get("randomSuffix", 0),
                    companion=geared[21 - pos]["id"],
                    companionSuffix=geared[21 - pos].get("randomSuffix", 0),
                    alternatives=sorted(opts, key=lambda x: (x["id"], x["suffix"])),
                )
            )
    return dict(
        records=records,
        pairs={key: gear[10:12] for key, gear in trials.items()},
        critical=critical,
        compared=len(trials),
        requests=rr,
        comparisons=contrast,
        unresolved=possible,
        excluded=len(excluded),
        finalists=finals,
        reference=root,
    )


def run(kind, workers, only=None):
    warm = kind in ("warlock-pilot", "warlock-candidate")
    wanted = (
        m.batch.read(
            m.WORK / ("warlock-guard-pilot.json" if warm else "warlock-guard.json")
        )
        if kind in ("warlock", "warlock-pilot", "warlock-candidate")
        else {"PRIEST-3-a": m.batch.read(m.WORK / "priest-final.json")}
    )
    parent = m.tier.read_parent()
    native = {
        x["id"]: x for x in m.batch.read(m.focus.update.ENGINE / "db.json")["items"]
    }
    db = m.tier.fdb.load(m.batch.BUILD / "cache/ForeverDB")
    bench = m.CurrentBench(parent, [], workers)
    results = {}
    for name, p in wanted.items():
        if only and name != only:
            continue
        gear = p["winner"]
        trials, _, _ = rings.menu(name, gear, db, native)
        limit = (
            1
            if kind == "warlock-pilot"
            else len(m.LOOKS) - 1
            if kind == "warlock-candidate"
            else None
        )
        results[name] = verify(name, gear, trials, bench, limit)
        print(
            name,
            len(results[name]["records"]),
            "equivalent positions",
            len(trials),
            "ring pairs",
            flush=True,
        )
    m.batch.save(
        m.WORK / (kind + ("-" + only if only else "") + "-equivalent.json"), results
    )


if __name__ == "__main__":
    from argparse import ArgumentParser

    cli = ArgumentParser(description=__doc__)
    cli.add_argument(
        "family", choices=("priest", "warlock", "warlock-pilot", "warlock-candidate")
    )
    cli.add_argument("--workers", type=int, default=5)
    cli.add_argument(
        "--only", help="Verify one final profile and store its separate checkpoint"
    )
    opt = cli.parse_args()
    with m.batch.locked(
        m.WORK / (opt.family + ("-" + opt.only if opt.only else "") + "-finalists")
    ):
        run(opt.family, opt.workers, opt.only)
