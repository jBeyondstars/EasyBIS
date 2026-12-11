"""Screen both ordered Beast Mastery trinket slots on the actual dry, neutral loadouts."""
from argparse import ArgumentParser
from copy import deepcopy
from itertools import permutations
from statistics import NormalDist

import fdb
import ladders
import raid_dps_equiv_nonwar as m
import raid_dps_neutral_hunter as hunter


THREAD, PRISM = 278939, 278304
EXPORT = m.batch.BUILD / "corrections/raid_bm_trinkets.json"


def compare(parent, profiles, workers):
    db = fdb.load(m.batch.BUILD / "cache/ForeverDB")
    focus_plan = m.neutral.close.source_plan(m.focus.WORK)
    results = {}
    for side in "ah":
        name = "HUNTER-1-" + side
        profile = profiles[name]
        base = profile["reference"]
        menu = [e["id"] for e in profile["slots"]["13"]]
        if base[13]["id"] != THREAD or len(set(menu)) != 7:
            raise ValueError(f"{name}: current equipment differs from the seven-item comparison")
        bench = m.CurrentBench(parent, {name}, workers)
        look = 4000, 199100831
        requests = {}
        for pair in permutations(menu, 2):
            gear = deepcopy(base)
            gear[12:14] = [{"id": i} for i in pair]
            requests[pair] = bench.queue(name, gear, look)
        bench.flush()
        samples = {pair: bench.cache[key] for pair, key in requests.items()}
        reference = tuple(e["id"] for e in base[12:14])
        critical = NormalDist().inv_cdf(1 - 0.05 / (2 * 2 * (len(samples) - 1)))
        rivals = []
        for pair, sample in samples.items():
            trial = m.joint.review.paired(sample, samples[reference], critical)
            rivals.append(dict(pair=pair, request=requests[pair], delta=trial["delta"],
                               lower=trial["lower"], upper=trial["delta"] + critical * trial["pairedSE"]))
        # Include the next entries beyond the addon's displayed alternatives. Some of
        # their effects are unmodelled, so the resulting rank remains provisional.
        full = ladders.full_ladder(db, "HUNTER", 1, "pve", "trinket")
        eligible = ladders.visible(full, (side, False, False, 1, False, None))
        expanded = list(dict.fromkeys([*menu, *(e.shown(side) for e in eligible if e.score >= 5 or e.shown(side) == 19991)]))
        guard = {}
        for pair in permutations(expanded, 2):
            if pair[0] != 13965 and pair[1] != 13965:
                continue
            gear = deepcopy(base)
            gear[12:14] = [{"id": i} for i in pair]
            guard[pair] = bench.queue(name, gear, look)
        bench.flush()
        guarded = []
        for pair, key in guard.items():
            trial = m.joint.review.paired(bench.cache[key], samples[reference], critical)
            guarded.append(dict(pair=pair, request=key, delta=trial["delta"], lower=trial["lower"],
                                upper=trial["delta"] + critical * trial["pairedSE"]))
        revised = deepcopy(base)
        revised[13] = {"id": PRISM}
        groups = {slot: m.neutral.focus_menu(focus_plan, name, slot, revised) for slot in ("back", "legs", "finger")}
        if side == "h":
            groups["ranged"] = hunter.with_weapons(revised, hunter.MENU)
        prior = {}
        for slot, trials in groups.items():
            opts = {k: bench.queue(name, gear, (2000, 144509331)) for k, gear in trials.items()}
            base_key = bench.queue(name, revised, (2000, 144509331))
            bench.flush()
            z = NormalDist().inv_cdf(1 - 0.05 / (2 * len(opts) * 7))
            prior[slot] = []
            for k, key in opts.items():
                trial = m.joint.review.paired(bench.cache[key], bench.cache[base_key], z)
                prior[slot].append(dict(equipment=m.focus.ids(trials[k]), request=key,
                                        delta=trial["delta"], lower=trial["lower"],
                                        upper=trial["delta"] + z * trial["pairedSE"]))
        results[name] = dict(reference=m.focus.ids(base), referenceSuffixes=[e.get("randomSuffix", 0) for e in base],
                             referencePair=reference, menu=menu, extendedMenu=expanded,
                             seed=look[1], iterations=look[0], critical=critical,
                             rivals=sorted(rivals, key=lambda x: -x["delta"]),
                             extendedWithBlackhand=sorted(guarded, key=lambda x: -x["delta"]),
                             priorOutfitRechecks=prior)
    return results


if __name__ == "__main__":
    args = ArgumentParser(description=__doc__)
    args.add_argument("--workers", type=int, default=3)
    options = args.parse_args()
    parent = m.tier.read_parent()
    plan = m.batch.read(m.WORK / "plan.json.gz")
    report = dict(revision=parent["revision"], engineRevision=m.CURRENT_REVISION,
                  engine=m.batch.digest(m.CURRENT), plan=plan["signature"],
                  model="Native Prism with its uncalibrated damage component omitted; actual raid dynamite retained.",
                  profiles=compare(parent, plan["profiles"], options.workers))
    report["outfits"] = []
    for name, result in report["profiles"].items():
        guard = result["extendedWithBlackhand"]
        tested = next(row for row in guard if row["pair"] == (13965, PRISM))
        if tested["lower"] <= 1 or guard[0]["pair"] not in ((13965, PRISM), (PRISM, 13965)):
            raise ValueError(f"{name}: the proposed pair must beat The Hanging Thread and lead the expanded comparison")
        ref = result["reference"]
        winner = ref.copy()
        winner[13] = PRISM
        # Retract proofs signed on the old trinkets. Unknown server proc scaling and
        # unmodelled trinket competitors preclude an unconditional winner.
        prior = [3, 8, 10, 11] if name.endswith("-a") else [3, 8, 10, 11, 16]
        report["outfits"].append(dict(profile=name, reference=ref, winner=winner,
                                      referenceSuffixes=result["referenceSuffixes"],
                                      winnerSuffixes=result["referenceSuffixes"], positions=[],
                                      provisional=sorted([*prior, 13])))
    m.batch.save(EXPORT, report)
    for name, profile in report["profiles"].items():
        print(name, [(r["pair"], round(r["delta"], 2)) for r in profile["rivals"][:8]])
