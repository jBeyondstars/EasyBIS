"""Reproduce the Shadow Priest comparison of mutually exclusive Onyxia rewards.

    python _build/raid_shadow_neck_rings.py --cached-only --check-release

The study starts from the signed non-Warrior campaign and its final Alliance priest
outfit. The default run resumes the pinned WoWSims checkpoints and fills any gaps.
Only the campaign cache is written. --check-release compares the result with the
questCheck embedded in corrections/raid_shadow_necks.json.
"""

from argparse import ArgumentParser
from copy import deepcopy
from math import comb
from statistics import NormalDist

import raid_dps_equiv_nonwar as m
import raid_dps_equiv_nonwar_rings as rings


WORK = m.WORK / "joint-shadow-necks"
PENDANT, SIGNET, WARDEN = 18404, 18403, 275982
NECKS = (19426, 18691, 23125, 22403)
EXTRA_NECKS = (278453, 12929, 18317, 22149, 14558, 278546, 12103)
LOOKS = [(800, 475100000), (4000, 475104000), (12000, 475112000), (48000, 475130000)]
EXTRA_BLOCK = (4000, 532510000)
SCREEN_ALPHA, FINAL_ALPHA, EXTRA_ALPHA = 0.05, 0.04, 0.01


def describe(gear):
    return [gear[index]["id"] for index in (1, 10, 11)]


def critical(alpha, tests):
    return NormalDist().inv_cdf(1 - alpha / (2 * tests))


def flush(bench, cached_only):
    if cached_only:
        for request_hash in bench.pending:
            if not (bench.folder / (request_hash + ".json.gz")).is_file():
                raise FileNotFoundError(f"Missing WoWSims checkpoint {request_hash}")
    bench.flush()


def candidates(name, reference, db, native):
    if (
        reference[0]["id"] != 280924
        or reference[1] != {"id": PENDANT, "enchant": 8218}
        or reference[5].get("randomSuffix") != 13062
    ):
        raise ValueError(f"{name}: unexpected starting outfit")
    pool, first = {}, {m.joint.signature(reference)}
    for neck in (PENDANT, *NECKS):
        equipped = deepcopy(reference)
        equipped[1]["id"] = neck
        pairs, ring_pool, _ = rings.menu(name, equipped, db, native)
        if SIGNET not in {p["id"] for p in ring_pool} or any(
            native[p["id"]].get("itemEffects") for p in ring_pool
        ):
            raise ValueError(f"{name}: ring menu or activation model changed")
        for key, gear in pairs.items():
            _, left, right = describe(gear)
            signet = SIGNET in (left, right)
            worn_pair = gear[10:12] == reference[10:12]
            if signet and neck == PENDANT:
                raise ValueError("An outfit contains both rewards of the Onyxia quest")
            if neck == PENDANT or signet or worn_pair:
                pool[key] = gear
                if worn_pair or (signet and WARDEN in (left, right)):
                    first.add(key)
    return pool, first


def prepare():
    source = m.neutral.close.source_plan(m.WORK)
    native = {
        i["id"]: i for i in m.batch.read(m.focus.update.ENGINE / "db.json")["items"]
    }
    db = m.tier.fdb.load(m.batch.BUILD / "cache/ForeverDB")
    plan = dict(
        engine=m.CURRENT_SHA256,
        revision=m.CURRENT_REVISION,
        parent=source["signature"],
        looks=LOOKS,
        profiles={},
    )
    pools, first = {}, {}
    for side in "ah":
        name = "PRIEST-3-" + side
        reference = (
            m.batch.read(m.WORK / "priest-final.json")["winner"]
            if side == "a"
            else source["profiles"][name]["reference"]
        )
        pools[name], first[name] = candidates(name, reference, db, native)
        plan["profiles"][name] = dict(
            reference=reference,
            configs={k: describe(g) for k, g in pools[name].items()},
        )
    plan["signature"] = m.tier.digest(plan)
    m.batch.save(WORK / "plan.json", plan)
    return plan, pools, first


def compare_to_worn(name, profile, requests, bench, cutoff):
    root = m.joint.signature(profile["reference"])
    comparisons = {
        key: m.paired(root, key, requests, bench, cutoff)
        for key in requests
        if key != root and requests[key]
    }
    signets = [key for key in comparisons if SIGNET in profile["configs"][key][1:]]
    best = max(signets, key=lambda key: comparisons[key]["delta"])
    return dict(
        reference=describe(profile["reference"]),
        critical=cutoff,
        comparisons=comparisons,
        requests=requests,
        bestSignet={"gear": profile["configs"][best], **comparisons[best]},
    )


def screen(plan, pools, first, bench, cached_only):
    tests = len(LOOKS) * sum(comb(len(pool), 2) for pool in pools.values())
    cutoff = critical(SCREEN_ALPHA, tests)
    requests = {name: {key: {} for key in pool} for name, pool in pools.items()}
    active = {name: set(pool) for name, pool in pools.items()}
    # The preliminary output reads a subset of the first block, using the same seeds.
    for stage in ["first", *range(len(LOOKS))]:
        block = LOOKS[0 if stage == "first" else stage]
        for name, keys in (first if stage == "first" else active).items():
            for key in keys:
                requests[name][key][block[1]] = bench.queue(
                    name, pools[name][key], block
                )
        flush(bench, cached_only)
        state = {}
        for name, profile in plan["profiles"].items():
            state[name] = row = compare_to_worn(
                name, profile, requests[name], bench, cutoff
            )
            if stage != "first":
                root = m.joint.signature(profile["reference"])
                # Elimination always compares to the original, actually equipped outfit.
                active[name] = {root} | {
                    key
                    for key in active[name]
                    if key != root and row["comparisons"][key]["upper"] >= -1
                }
        m.batch.save(
            WORK / f"stage-{stage}.json", dict(plan=plan["signature"], profiles=state)
        )
        if stage != "first" and all(len(keys) == 1 for keys in active.values()):
            break
    return stage, tests


def extension(plan, bench, cached_only):
    cutoff = critical(EXTRA_ALPHA, len(EXTRA_NECKS) * len(plan["profiles"]))
    result = dict(
        parentPlan=plan["signature"],
        engine=m.CURRENT_SHA256,
        chance=EXTRA_ALPHA,
        critical=cutoff,
        block=EXTRA_BLOCK,
        profiles={},
    )
    for name, profile in plan["profiles"].items():
        ref = profile["reference"]
        requests = {0: {EXTRA_BLOCK[1]: bench.queue(name, ref, EXTRA_BLOCK)}}
        for neck in EXTRA_NECKS:
            gear = deepcopy(ref)
            gear[1]["id"] = neck
            gear[10:12] = [{"id": WARDEN}, {"id": SIGNET}]
            requests[neck] = {EXTRA_BLOCK[1]: bench.queue(name, gear, EXTRA_BLOCK)}
        result["profiles"][name] = dict(requests=requests, reference=m.focus.ids(ref))
    flush(bench, cached_only)
    for profile in result["profiles"].values():
        requests = profile["requests"]
        profile["comparisons"] = {
            neck: m.paired(0, neck, requests, bench, cutoff) for neck in EXTRA_NECKS
        }
    result["signature"] = m.tier.digest(result)
    m.batch.save(WORK / "extra.json", result)


def paired_results(profile, state, bench, screen_cutoff, final_cutoff):
    reference = m.joint.signature(profile["reference"])
    requests = {
        key: {int(seed): digest for seed, digest in blocks.items()}
        for key, blocks in state["requests"].items()
    }
    if (
        set(state["comparisons"]) != set(profile["configs"]) - {reference}
        or state["critical"] != screen_cutoff
    ):
        raise ValueError("Incomplete or inconsistent primary screen")
    signets, worn_neck = [], []
    for key, previous in state["comparisons"].items():
        if m.paired(reference, key, requests, bench, screen_cutoff) != previous:
            raise ValueError(
                f"Archived comparison does not match the paired samples for {key}"
            )
        gear = profile["configs"][key]
        comparison = m.paired(reference, key, requests, bench, final_cutoff)
        row = dict(
            gear=gear,
            delta=comparison["delta"],
            lower=comparison["lower"],
            upper=comparison["upper"],
            n=comparison["n"],
            pairedRequests=requests[key],
        )
        if SIGNET in gear[1:]:
            signets.append(row)
        elif gear[0] == PENDANT:
            worn_neck.append(row)
    for rows in (signets, worn_neck):
        rows.sort(key=lambda r: -r["delta"])
    return signets, worn_neck, requests[reference]


def published_result(plan, stage, tests, bench):
    state = m.batch.read(WORK / f"stage-{stage}.json")
    extra = m.batch.read(WORK / "extra.json")
    signature = extra.pop("signature")
    if (
        state["plan"] != plan["signature"]
        or signature != m.tier.digest(extra)
        or extra["parentPlan"] != plan["signature"]
        or extra["chance"] != EXTRA_ALPHA
    ):
        raise ValueError("Mismatched primary and supplementary study")
    final_cutoff = critical(FINAL_ALPHA, tests)
    result = dict(
        plan=plan["signature"],
        engine=m.CURRENT_SHA256,
        revision=m.CURRENT_REVISION,
        alpha=0.05,
        mainAlpha=FINAL_ALPHA,
        extraAlpha=EXTRA_ALPHA,
        extraSignature=signature,
        margin=1,
        critical=final_cutoff,
        lastLook=stage,
        blocks=LOOKS[: stage + 1],
        profiles={},
    )
    for name, profile in plan["profiles"].items():
        ref = profile["reference"]
        src = state["profiles"][name]
        signets, onyx, base_requests = paired_results(
            profile, src, bench, critical(SCREEN_ALPHA, tests), final_cutoff
        )
        ext = extra["profiles"][name]
        if ext["reference"] != m.focus.ids(ref):
            raise ValueError(f"{name}: supplementary neck changes the reference")
        ext_requests = {
            int(key): {int(seed): digest for seed, digest in blocks.items()}
            for key, blocks in ext["requests"].items()
        }
        additional = []
        for key, prior in ext["comparisons"].items():
            if m.paired(0, int(key), ext_requests, bench, extra["critical"]) != prior:
                raise ValueError(
                    f"{name}: supplementary samples do not reproduce necklace {key}"
                )
            additional.append(dict(gear=[int(key), WARDEN, SIGNET], **prior))
        all_signets = signets + additional
        result["profiles"][name] = dict(
            reference=m.focus.ids(ref),
            referenceSuffixes=[i.get("randomSuffix", 0) for i in ref],
            referenceEquipment=ref,
            referenceRequests=base_requests,
            configs=len(profile["configs"]),
            signetOptions=len(signets),
            wornNeckPairs=1 + len(onyx),
            dismissed=all(i["upper"] < 0 for i in all_signets),
            equivalenceBandDismissed=all(i["upper"] < -1 for i in all_signets),
            equippedNeckRingsBest=all(i["upper"] < 0 for i in onyx),
            bestSignet=max(all_signets, key=lambda i: i["delta"]),
            maximumSignetUpper=max(i["upper"] for i in all_signets),
            bestWornNeckChallenger=onyx[0],
            maximumWornNeckChallengerUpper=max(i["upper"] for i in onyx),
            closeSignets=[v for v in all_signets if v["upper"] >= -1],
            complementaryNecks=additional,
            complementaryRequests=ext_requests,
            wornNeckContenders=[v for v in onyx if v["upper"] >= -1],
            bestSignetPerNeck={
                str(neck): next(v for v in signets if v["gear"][0] == neck)
                for neck in NECKS
            },
        )
    result["signature"] = m.tier.digest(result)
    m.batch.save(WORK / "report.json", result)
    return result["signature"]


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cached-only",
        action="store_true",
        help="Fail if a requested sample must be simulated.",
    )
    parser.add_argument(
        "--check-release",
        action="store_true",
        help="Check the published result field by field.",
    )
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    args = parser.parse_args()
    with m.batch.locked(WORK):
        plan, pools, first = prepare()
        bench = m.CurrentBench(m.tier.read_parent(), [], args.workers)
        stage, tests = screen(plan, pools, first, bench, args.cached_only)
        extension(plan, bench, args.cached_only)
        signature = published_result(plan, stage, tests, bench)
        if args.check_release:
            published = m.batch.read(m.EXPORT.with_name("raid_shadow_necks.json"))
            if m.batch.read(WORK / "report.json") != published["questCheck"]:
                raise ValueError(
                    "Results differ from the published Shadow Priest quest study"
                )
        print(f"{signature} ({len(bench.cache)} distinct requests)")


if __name__ == "__main__":
    main()
