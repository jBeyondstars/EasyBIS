"""Use independent paired combats to resolve only uncertain Tier 1 finalists."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import math
from pathlib import Path
from statistics import NormalDist, fmean

import raid_dps_tier as tier
from raid_role_measured import paired_interval


EXTRA_SEED = 27461339
EXTRA = 6000


def refine(work, output, workers):
    parent = tier.read_parent()
    plan = tier.batch.read(work / "plan.json.gz")
    audit = tier.batch.read(work / "comparisons.json.gz")
    if (audit["plan"] != plan["signature"] or plan["parent"] != parent["signature"]
            or tier.digest({k: v for k, v in plan.items() if k != "signature"}) != plan["signature"]
            or plan.get("contextOnly") or plan["seed"] == EXTRA_SEED):
        raise ValueError("Invalid source for displayed Tier 1 comparisons")
    corrected = bool(plan.get("warriorRotation"))
    dest = work / "precision"
    dest.mkdir(exist_ok=True)
    db = tier.fdb.load(tier.batch.BUILD / "cache/ForeverDB")
    native = {i["id"]: i for i in tier.batch.read(Path(parent["engine"]).parent / "db.json")["items"]}
    summaries, outfits, new_count = {}, [], 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for profile, entry in sorted(audit["profiles"].items()):
            if "winner" not in entry or entry["modelLimits"]:
                continue
            rec = plan["profiles"][profile]
            all_gears = {k: v["gear"] for k, v in entry["evidence"].items()}
            first, second = {}, {}
            # Cover either of the two planned looks and all candidate pairs, including
            # the adaptive choice of the best observed four-piece configuration.
            cap = math.prod(len(tier.menu_for(rec, pos)) for pos in tier.POSITIONS)
            critical = NormalDist().inv_cdf(1 - .05 / max(4, 2 * cap * (cap - 1)))

            def sample(k, extension):
                n = EXTRA if extension else plan["iterations"]
                req = tier.request(parent, profile, all_gears[k], n, corrected)
                if extension:
                    req["simOptions"]["randomSeed"] = str(EXTRA_SEED)
                sig = tier.digest(req)
                cache = (dest if extension else work / "samples") / (sig + ".json.gz")
                if not extension and k in entry["evidence"] and sig != entry["evidence"][k]["request"]:
                    raise ValueError(f"{profile}: baseline request changed")
                if not cache.is_file():
                    tier.batch.save(cache, tier.simulate(req, parent, profile, dest, corrected))
                row = tier.batch.read(cache)
                if (row["requestSha256"] != sig or row["iterations"] != n or len(row["samples"]) != n
                        or not math.isclose(fmean(row["samples"]), row["mean"], rel_tol=1e-10)):
                    raise ValueError(f"{profile}: invalid Tier 1 checkpoint {k}")
                return row

            for k, row in zip(all_gears, pool.map(lambda key: sample(key, False), all_gears), strict=True):
                first[k] = row
            best = entry["winner"]
            while True:
                # Verify the closest legal single-slot rivals even if the second seed
                # identifies a different best outfit than the first pass.
                new_gears = {k: gear for k, gear in tier.neighbours(all_gears[best], rec, db, profile[-1], native).items()
                             if k not in all_gears}
                all_gears.update(new_gears)
                for k, row in zip(new_gears, pool.map(lambda key: sample(key, False), new_gears), strict=True):
                    first[k] = row
                intervals = {}
                add = set()
                for rival in first.keys() - {best}:
                    extended = best in second and rival in second
                    a, b = first[best]["samples"], first[rival]["samples"]
                    if extended:
                        a, b = a + second[best]["samples"], b + second[rival]["samples"]
                    delta, radius = paired_interval(a, b, critical)
                    intervals[rival] = {"delta": delta, "halfWidth": radius, "n": len(a)}
                    if delta <= radius and not extended:
                        add.update({best, rival} - second.keys())
                keys = sorted(add)
                for k, row in zip(keys, pool.map(lambda key: sample(key, True), keys), strict=True):
                    second[k] = row
                if not keys:
                    break
                best = max(second, key=lambda k: (fmean(first[k]["samples"] + second[k]["samples"]), k))
            winner = all_gears[best]
            changed = {i for i in tier.POSITIONS if winner[i] != rec["reference"][i]}
            positions = []
            for pos in sorted(changed | set(rec["targets"])):
                rivalries = [r for k, r in intervals.items() if all_gears[k][pos] != winner[pos]]
                if rivalries and all(r["delta"] > r["halfWidth"] for r in rivalries):
                    positions.append(pos)
            limits = {i for gear in all_gears.values() for i in tier.model_limits(gear, plan["issues"])}
            valid = positions if changed <= set(positions) and not limits else []
            if valid:
                outfits.append(tier.projection(profile, rec["reference"], winner, valid))
            summaries[profile] = dict(winner=winner, valid=valid, changed=sorted(changed), critical=critical,
                rivals=intervals, modelLimits=sorted(limits), baselineRequests={k:v["requestSha256"] for k,v in first.items()},
                extraRequests={k:v["requestSha256"] for k,v in second.items()})
            new_count += len(second)
            print(f"{profile}: {len(second)} finalists, {len(first)} checked outfits, certified {valid}", flush=True)
    result = dict(revision=parent["revision"], plan=plan["signature"], extraSeed=EXTRA_SEED, extraIterations=EXTRA,
                  extraTrials=new_count, originalAudit=tier.digest(audit), profiles=summaries, outfits=outfits)
    tier.batch.save(output, result)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("work", type=Path)
    args.add_argument("out", type=Path)
    args.add_argument("--workers", type=int, default=6)
    options = args.parse_args()
    refine(options.work, options.out, options.workers)
