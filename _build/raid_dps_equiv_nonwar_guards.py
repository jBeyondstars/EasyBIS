"""Revalidate existing measured armor, rings and gloves on a changed combat outfit."""

from copy import deepcopy
from itertools import combinations
from math import comb
from statistics import NormalDist

import raid_dps_equiv_nonwar as m
import raid_dps_equiv_nonwar_rings as rings


def compare(name, ref, trial_groups, bench, family_count, label):
    seen = {}
    report = {}
    root = m.joint.signature(ref)
    for key, (positions, trials) in trial_groups.items():
        if root not in trials:
            raise ValueError(f"{name}: worn set missing from guard {key}")
        z = NormalDist().inv_cdf(
            1 - 0.025 / (2 * family_count * len(m.LOOKS) * comb(len(trials), 2))
        )
        # At most one comparison against the real candidate per rival. The larger
        # all-pairs correction also protects later comparisons between two finalists.
        seen[key] = (set(trials), {k: {} for k in trials}, z)
        report[key] = dict(
            positions=positions,
            critical=z,
            trials={k: m.focus.ids(g) for k, g in trials.items()},
        )
    for j in range(len(m.LOOKS)):
        if not any(todo for todo, _, _ in seen.values()):
            break
        for key, (todo, req, _) in seen.items():
            trials = trial_groups[key][1]
            for k in todo:
                for block in m.LOOKS[: j + 1]:
                    if block[1] not in req[k]:
                        req[k][block[1]] = bench.queue(name, trials[k], block)
        print(label, "guard look", j + 1, "requests", len(bench.pending), flush=True)
        bench.flush()
        for key, (active, req, z) in seen.items():
            if not active:
                continue
            positions, trials = trial_groups[key]
            cmp = {k: m.paired(root, k, req, bench, z) for k in trials if k != root}
            marks = []
            next_trials = set()
            unresolved = {}
            for pos in positions:
                item = ref[pos]
                rivals = [
                    k
                    for k, g in trials.items()
                    if (item not in g[10:12] if pos in (10, 11) else item != g[pos])
                ]
                if not rivals:
                    continue
                if all(cmp[k]["upper"] < 0 for k in rivals):
                    marks.append(pos)
                elif not any(cmp[k]["lower"] > 0 for k in rivals):
                    subset = [k for k in rivals if cmp[k]["upper"] >= 0]
                    next_trials.update(subset)
                    unresolved[str(pos)] = subset
            active.clear()
            if next_trials:
                active.update({root, *next_trials})
            report[key].update(
                requests=req, comparisons=cmp, confirmed=marks, unresolved=unresolved
            )
    return report


def armor_options(name, base, db, native, source):
    rec = source["profiles"][name]
    trials = {}
    for donor in rec["trials"].values():
        g = m.joint.transplant(base, donor, m.tier.POSITIONS)
        if m.valid_gear(g, db, native, name[-1]):
            trials[m.joint.signature(g)] = g
    fields = set(rec["targets"]) | {
        i for i in m.tier.POSITIONS if rec["reference"][i] != base[i]
    }
    for p in fields:
        for item in m.tier.menu_for(rec, p):
            g = m.tier.equip(base, {p: item})
            if m.valid_gear(g, db, native, name[-1]):
                trials[m.joint.signature(g)] = g
    trials[m.joint.signature(base)] = base
    return trials


def paladin(plan, parent, db, native, workers):
    name = "PALADIN-3-h"
    original = plan["profiles"][name]["reference"]
    prior = m.batch.read(m.retribution.EXPORT)
    source = m.neutral.close.source_plan(m.tier.WORK / "live")
    archive = m.neutral.close.source_plan(m.focus.WORK)
    best_ids = {
        tuple(c["gears"][c["result"]["winner"]])
        for c in prior["profiles"][name]["checks"]
        if c["slot"] == "tier"
    }
    [ids] = best_ids
    rec = source["profiles"][name]
    gear = next(
        (v for v in rec["trials"].values() if m.focus.ids(v) == list(ids)), None
    )
    if gear is None:
        gear = deepcopy(original)
        for pos, i in enumerate(ids):
            if m.focus.ids(original)[pos] != i:
                if pos not in m.tier.POSITIONS or any(
                    v[pos].get("randomSuffix") for v in rec["trials"].values()
                ):
                    raise ValueError(
                        "Unexpected suffix or changed position for the Paladin armor finalist"
                    )
                gear[pos]["id"] = i
    tier = armor_options(name, gear, db, native, source)
    rings = {}
    gloves = {}
    for group in archive["groups"]:
        if (
            group["profile"] != name
            or group["condition"] != ["generic", 0]
            or group["slot"] not in ("hands", "finger")
        ):
            continue
        out = gloves if group["slot"] == "hands" else rings
        for row in group["rows"]:
            g = m.joint.transplant(
                gear, archive["cases"][row["case"]]["gear"], group["positions"]
            )
            if m.valid_gear(g, db, native, "h"):
                out[m.joint.signature(g)] = g
    # Keep every displayed boot and the next ten eligible alternatives, including scores tied at the boundary.
    for slot, pos, out in (
        ("feet", 9, tier),
        ("hands", 6, gloves),
        ("finger", 10, rings),
    ):
        rows = m.ladders.visible(
            m.ladders.full_ladder(db, "PALADIN", 3, "pve", slot),
            ("h", False, False, 1, False, None),
        )
        clean = [e for e in rows if e.can_be_best and e.shown("h") in native]
        boundary = clean[min(len(clean), 16 if pos == 9 else 7) - 1].score
        pool = [
            {"id": e.shown("h"), **({"randomSuffix": e.suffix} if e.suffix else {})}
            for e in clean
            if e.score >= boundary
        ]
        options = (
            ({10: a, 11: b} for a, b in combinations(pool, 2))
            if pos == 10
            else ({pos: p} for p in pool)
        )
        for change in options:
            g = m.tier.equip(gear, change)
            if m.valid_gear(g, db, native, "h"):
                out[m.joint.signature(g)] = g
        out[m.joint.signature(gear)] = gear
    ids = {
        p["id"]
        for g in [*tier.values(), *rings.values(), *gloves.values()]
        for p in g
        if p
    }
    issues = m.joint.review.audit_issues(
        m.tier.issue_index(parent, native, ids), native
    )
    if set(issues) - {"280206", "867"}:
        raise ValueError(f"Unverified Paladin item effect: {issues}")
    groups = {
        "armor": ([2, 4, 9], tier),
        "finger": ([10, 11], rings),
        "hands": ([6], gloves),
    }
    info = dict(
        reference=original,
        winner=gear,
        rates={},
        archive=m.tier.digest(prior),
        outsideHandModel=issues.get("867"),
    )
    for rate in m.retribution.RATES:
        bench = m.HammerBench(parent, workers, rate)
        out = compare(
            name,
            gear,
            groups,
            bench,
            len(groups) * len(m.retribution.RATES),
            f"hammer {rate}",
        )
        info["rates"][str(rate)] = out
        m.batch.save(m.WORK / "hammer-guard-progress.json", info)
    m.batch.save(m.WORK / "hammer-guard.json", info)


def extra_boot(parent, workers):
    """Independent confirmation for the single tier-boot rival still crossing zero."""
    plan = m.neutral.close.source_plan(m.WORK)
    name = "PALADIN-3-h"
    initial = plan["profiles"][name]["reference"]
    lead = deepcopy(initial)
    lead[2]["id"], lead[4]["id"], lead[9]["id"] = 280929, 280928, 14616
    rival = deepcopy(lead)
    rival[9]["id"] = 280926
    block = (96000, 398700000)
    if any(
        max(block[1], seed) < min(block[1] + block[0], seed + n) for n, seed in m.LOOKS
    ):
        raise ValueError("Independent validation seed overlaps the screening data")
    critical = NormalDist().inv_cdf(1 - 0.025 / (2 * len(m.retribution.RATES)))
    out = {}
    from concurrent.futures import ThreadPoolExecutor

    def run_rate(rate):
        bench = m.HammerBench(parent, workers, rate)
        requests = {
            k: {block[1]: bench.queue(name, g, block)}
            for k, g in (("primary", lead), ("alternative", rival))
        }
        bench.flush()
        return str(rate), dict(
            requests=requests,
            comparison=m.paired("primary", "alternative", requests, bench, critical),
        )

    with ThreadPoolExecutor(max_workers=min(3, workers)) as pool:
        for rate, result in pool.map(run_rate, m.retribution.RATES):
            out[rate] = result
    m.batch.save(
        m.WORK / "hammer-boot-confirmation.json",
        dict(
            winner=lead,
            control=rival,
            alpha=0.025,
            critical=critical,
            seed=block[1],
            iterations=block[0],
            rates=out,
        ),
    )


def warlocks(plan, parent, db, native, workers, pilot=False):
    proof = m.batch.read(
        m.WORK / ("warlock-pairs-progress.json" if pilot else "warlock-pairs.json")
    )
    source = m.neutral.close.source_plan(m.tier.WORK / "live")
    bench = m.CurrentBench(parent, [], workers)
    info = {}
    for name, p in proof["profiles"].items():
        ref = plan["profiles"][name]["reference"]
        win = deepcopy(ref)
        win[10:12] = p["trials"][p["winner"]]
        trials = armor_options(name, win, db, native, source)
        items = {part["id"] for g in trials.values() for part in g if part}
        issues = m.joint.review.audit_issues(
            m.tier.issue_index(parent, native, items), native
        )
        if set(issues) != {str(m.caster.BOOK)}:
            raise ValueError(f"{name}: new guard requires item model {issues}")
        info[name] = dict(
            reference=ref,
            winner=win,
            checks=compare(
                name, win, {"armor": (list(m.tier.POSITIONS), trials)}, bench, 1, name
            ),
        )
        m.batch.save(
            m.WORK
            / ("warlock-guard-pilot.json" if pilot else "warlock-guard-progress.json"),
            info,
        )
    if not pilot:
        m.batch.save(m.WORK / "warlock-guard.json", info)


def priest(plan, parent, db, native, workers, final=False):
    name = "PRIEST-3-a"
    ref = plan["profiles"][name]["reference"]
    base = deepcopy(ref)
    if base[0]["id"] != 279484 or base[4]["id"] != 280919:
        raise ValueError("Unexpected one-piece Shadow Priest starting configuration")
    base[0]["id"] = 280924
    if final:
        old = m.batch.read(m.WORK / "priest-guard.json")
        src = old["checks"]["finger"]
        pick = max(src["comparisons"], key=lambda k: src["comparisons"][k]["delta"])
        if src["comparisons"][pick]["lower"] <= 0 or old["winner"] != base:
            raise ValueError("No direct ring improvement on the verified two-piece set")
        base[10:12] = [{"id": i} for i in src["trials"][pick][10:12]]
    source = m.neutral.close.source_plan(m.tier.WORK / "live")
    gear = armor_options(name, base, db, native, source)
    ring_trials, pool, _ = rings.menu(name, base, db, native)
    issues = m.joint.review.audit_issues(
        m.tier.issue_index(
            parent,
            native,
            {p["id"] for v in [*gear.values(), *ring_trials.values()] for p in v if p},
        ),
        native,
    )
    if set(issues) != {str(m.caster.BOOK)} or any(
        native[p["id"]].get("itemEffects") for p in pool
    ):
        raise ValueError(f"{name}: unverified effects {issues}")
    bench = m.CurrentBench(parent, [], workers)
    groups = {"tier": ([0, 2, 4, 9], gear), "finger": ([10, 11], ring_trials)}
    if final:
        groups["transition"] = (
            [0],
            {m.joint.signature(ref): ref, m.joint.signature(base): base},
        )
    out = compare(
        name,
        base,
        groups,
        bench,
        len(groups),
        name,
    )
    m.batch.save(
        m.WORK / ("priest-final.json" if final else "priest-guard.json"),
        dict(reference=ref, winner=base, checks=out),
    )


if __name__ == "__main__":
    from argparse import ArgumentParser

    cli = ArgumentParser(description=__doc__)
    cli.add_argument(
        "family",
        choices=(
            "paladin",
            "paladin-boot",
            "warlock",
            "warlock-pilot",
            "priest",
            "priest-final",
        ),
    )
    cli.add_argument("--workers", type=int, default=5)
    opt = cli.parse_args()
    with m.batch.locked(m.WORK / (opt.family + "-guard")):
        p = m.neutral.close.source_plan(m.WORK)
        parent = m.tier.read_parent()
        db = m.tier.fdb.load(m.batch.BUILD / "cache/ForeverDB")
        native = {
            x["id"]: x for x in m.batch.read(m.focus.update.ENGINE / "db.json")["items"]
        }
        if opt.family == "paladin-boot":
            extra_boot(parent, opt.workers)
        elif opt.family == "warlock-pilot":
            warlocks(p, parent, db, native, opt.workers, True)
        elif opt.family == "priest-final":
            priest(p, parent, db, native, opt.workers, True)
        else:
            {"paladin": paladin, "warlock": warlocks, "priest": priest}[opt.family](
                p, parent, db, native, opt.workers
            )
