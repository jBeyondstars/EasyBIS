"""Re-evaluate complete Warlock ring pairs after identifying the faction quest rewards."""

from copy import deepcopy
from itertools import combinations_with_replacement
from math import comb
from statistics import NormalDist

import raid_dps_equiv_nonwar as m


def inventory(name, ref, db, native):
    fingerprint = m.tier.digest([name, ref, "full-sixteen-and-penetration-v1"])
    snapshot = m.WORK / "ring-menus" / (fingerprint + ".json")
    if snapshot.is_file():
        doc = m.batch.read(snapshot)
        if (
            doc["reference"] != ref
            or doc["profile"] != name
            or doc["proof"] != m.tier.digest([doc["pool"], doc["lowerRanked"]])
        ):
            raise ValueError("Frozen ring eligibility changed")
        return doc["pool"], {int(k): v for k, v in doc["lowerRanked"].items()}
    cls, spec, side = name.split("-")
    flt = (side, False, False, 1, False, None)
    entries = m.ladders.full_ladder(db, cls, int(spec), "pve", "finger")
    generic = m.ladders.visible(entries, flt)
    fixed = m.ladders.visible(entries, flt, ref[11]["id"])
    pool = {}
    low = {}
    for rows in [generic, fixed]:
        ranked = [e for e in rows if e.can_be_best and e.shown(side) in native]
        if not ranked:
            continue
        threshold = ranked[min(15, len(ranked) - 1)].score
        for e in ranked:
            i = e.shown(side)
            piece = {"id": i, **({"randomSuffix": e.suffix} if e.suffix else {})}
            penetration = (
                native[i]
                .get("scalingOptions", {})
                .get("0", {})
                .get("stats", {})
                .get("12", 0)
            )
            if e.score >= threshold or penetration or piece in ref[10:12]:
                pool[m.joint.signature([piece])] = piece
            else:
                low.setdefault(i, e.score)
    for item in ref[10:12]:
        pool[m.joint.signature([item])] = item
    selected = list(pool.values())
    low = {str(k): v for k, v in low.items() if k not in {p["id"] for p in selected}}
    m.batch.save(
        snapshot,
        dict(
            profile=name,
            reference=ref,
            pool=selected,
            lowerRanked=low,
            proof=m.tier.digest([selected, low]),
        ),
    )
    return selected, {int(k): v for k, v in low.items()}


def menu(name, ref, db, native):
    pool, low = inventory(name, ref, db, native)
    side = name[-1]
    quest, excluded = (12543, 12548) if side == "a" else (12545, 12544)
    if excluded in m.focus.ids(ref) or quest not in [p["id"] for p in pool]:
        raise ValueError(f"{name}: faction quest cannot supply its ring")
    expected = "4363" if side == "a" else "4004"
    if not any(row[:2] == ["q", expected] for row in db.items[quest]["sources"]):
        raise ValueError("Unverified faction quest")
    trials = {}
    for a, b in combinations_with_replacement(pool, 2):
        ids = [a["id"], b["id"]]
        if quest in ids and (excluded in ids or ids.count(quest) > 1):
            continue
        # Onyxia's head grants a choice of one ring, necklace or trinket. In
        # particular the equipped Shadow Priest pendant rules out the signet.
        if 18403 in ids and any(
            p.get("id") in (18404, 18406) for p in [*ref[:10], *ref[12:]]
        ):
            continue
        if ids[0] == ids[1] and (
            set(db.items[ids[0]]["groups"]) <= {"Q", "q", "o"}
            or native[ids[0]].get("unique")
        ):
            continue
        # A plain stat ring has no activation order. Preserve the worn placement wherever
        # possible; no simulated pair is replaced by another order in the emitted outfit.
        pair = min(
            ([a, b], [b, a]),
            key=lambda v: (
                sum(x != y for x, y in zip(v, ref[10:12])),
                v[0] != ref[10],
                v[0]["id"],
            ),
        )
        gear = deepcopy(ref)
        gear[10:12] = pair
        if m.valid_gear(gear, db, native, side):
            trials[m.joint.signature(gear)] = gear
    return trials, pool, low


def advance(bench, name, trials, requests, subset, look):
    for k in subset:
        for block in m.LOOKS[: look + 1]:
            if block[1] not in requests[k]:
                requests[k][block[1]] = bench.queue(name, trials[k], block)


def run(workers):
    plan = m.neutral.close.source_plan(m.WORK)
    parent = m.tier.read_parent()
    native = {
        x["id"]: x for x in m.batch.read(m.focus.update.ENGINE / "db.json")["items"]
    }
    db = m.tier.fdb.load(m.batch.BUILD / "cache/ForeverDB")
    bench = m.CurrentBench(parent, [], workers)
    families = {}
    report = dict(
        plan=plan["signature"],
        revision=m.CURRENT_REVISION,
        engine=bench.parent["engineSha256"],
        profiles={},
    )
    for name, cfg in plan["profiles"].items():
        if not name.startswith(("WARLOCK-2-", "WARLOCK-3-")):
            continue
        ref = cfg["reference"]
        trials, pool, low = menu(name, ref, db, native)
        issues = m.joint.review.audit_issues(
            m.tier.issue_index(parent, native, {p["id"] for p in pool}), native
        )
        if issues:
            raise ValueError(f"{name}: unverified challenger {issues}")
        if any(native[p["id"]].get("itemEffects") for p in pool):
            raise ValueError(
                "A ring has an on-use or proc: native slot order needs a separate analysis"
            )
        # Half of alpha is reserved for the subsequent armor validation if this pair changes.
        z = NormalDist().inv_cdf(1 - 0.025 / (2 * len(m.LOOKS) * comb(len(trials), 2)))
        info = report["profiles"][name] = dict(
            critical=z,
            reference=m.joint.signature(ref),
            pool=pool,
            unselectedCount=len(low),
            maximumScoreOutside=max(low.values(), default=None),
            trials={k: [g[10], g[11]] for k, g in trials.items()},
        )
        families[name] = (trials, {k: {} for k in trials}, set(trials), info)
    for j in range(len(m.LOOKS)):
        if not any(v[2] for v in families.values()):
            break
        for n, (trials, rr, active, _) in families.items():
            advance(bench, n, trials, rr, active, j)
        print(
            "Warlock complete ring pair look",
            j + 1,
            "requests",
            len(bench.pending),
            flush=True,
        )
        bench.flush()
        for n, (trials, rr, active, info) in families.items():
            if not active:
                continue
            ref = info["reference"]
            gains = {
                k: m.paired(ref, k, rr, bench, info["critical"])["delta"]
                for k in active
                if k != ref
            }
            gains[ref] = 0
            lead = max(gains, key=gains.get)
            cs = {
                k: m.paired(lead, k, rr, bench, info["critical"])
                for k in trials
                if k != lead
            }
            # Retain close challengers within the practical band, and the actual reference for direct attribution.
            close = {k for k, ci in cs.items() if ci["upper"] >= -1}
            undecided = {k for k in close if not m.equiv.equivalence(cs[k])}
            evidence = []
            for a in close:
                for b in close:
                    if a >= b:
                        continue
                    ci = m.paired(a, b, rr, bench, info["critical"])
                    if not m.equiv.equivalence(ci):
                        undecided.update((a, b))
                    evidence.append(dict(a=a, b=b, **ci))
            if ref != lead and cs[ref]["upper"] >= 0:
                undecided.add(ref)
            info.update(
                winner=lead,
                comparisons=cs,
                requests=rr,
                finalists=sorted({lead, *close}),
                nearComparisons=evidence,
                clear=not undecided,
            )
            active.clear()
            if undecided:
                active.update({lead, *close, ref})
        m.batch.save(m.WORK / "warlock-pairs-progress.json", report)
    m.batch.save(m.WORK / "warlock-pairs.json", report)


if __name__ == "__main__":
    from argparse import ArgumentParser

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=7)
    with m.batch.locked(m.WORK / "quest-pairs"):
        run(parser.parse_args().workers)
