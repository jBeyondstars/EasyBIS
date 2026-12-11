"""Resolve the displayed Feral footwear against every non-T1 alternative, including water."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from functools import partial
from math import comb
from statistics import NormalDist, fmean
import sys

import raid_dps_focus as focus
import raid_dps_focus_review as review
import raid_dps_tier as tier
import raid_dps_water as water


WORK = focus.WORK / "feral-feet"
CONDITIONS = (("generic", 0), ("area", 1))


def dry_samples(parent, plan, args):
    profile, condition, item, extra = args
    gear = deepcopy(plan["profiles"][profile])
    gear[9]["id"] = item
    n, seed = (review.EXTRA_ITERATIONS, review.EXTRA_SEED) if extra else (focus.ITERATIONS, focus.batch.SEED)
    case = dict(profile=profile, gear=gear, condition=condition)
    key = focus.sha(case)
    req = focus.make_request(parent, profile, gear, condition, n, seed)
    request_hash = focus.sha(req)
    if not extra and key in plan["cases"]:
        proof = focus.batch.read(focus.WORK / "results" / (key + ".json.gz"))
        if proof["plan"] != plan["signature"] or proof["request"] != request_hash:
            raise ValueError(f"Stale dry comparison {key}")
        return focus.batch.check_result(proof["native"], parent["profiles"][profile], n)["dps"], request_hash
    path = WORK / (request_hash + ".json.gz")
    if not path.exists():
        focus.batch.save(path, tier.simulate(req, parent, profile, WORK))
    result = focus.batch.read(path)
    if result["requestSha256"] != request_hash or len(result["samples"]) != n:
        raise ValueError("Invalid native footwear result")
    return result["samples"], request_hash


def main():
    sys.path.insert(0, str(focus.batch.BUILD / "tests"))
    from test_addon import Game
    parent = focus.update.load_plan(focus.update.WORK)
    plan = focus.batch.read(focus.WORK / "plan.json.gz")
    water_report = focus.batch.read(water.WORK / "report.json")
    if water_report["parent"] != plan["signature"] or water_report["revision"] != parent["revision"]:
        raise ValueError("Water and dry trials must use the same parent and engine")
    game = Game(saved="EasyBISDB={altCount=6}")
    game.ns.SetPhase(game.ns, 1)
    tier_ids = set(map(int, focus.raid_tier_quests.read()["rewards"]))
    data = {}
    with focus.batch.locked(WORK), ThreadPoolExecutor(max_workers=6) as pool:
        for side in ("a", "h"):
            profile = "DRUID-4-" + side
            game.ns.SetSide(game.ns, side)
            equipped = game.ns.Ladders.For("DRUID", 4, "pve")
            actual = [focus.assigned(pos, equipped) for pos in range(len(focus.SLOTS))]
            if [r.id if r else 0 for r in actual] != focus.ids(plan["profiles"][profile]):
                raise ValueError("The live Feral outfit no longer matches the focused plan")
            picks = focus.unique_picks(focus.list_rows(equipped.feet, "best") + focus.list_rows(equipped.feet, "alts"))
            items = [pick.id for pick in picks if pick.id not in tier_ids]
            if set(items) != {278930, 278211, 278480, 226794, 12553, 226803}:
                raise ValueError(f"Recheck Feral foliage, Feralheart set and water effects for {items}")
            critical = NormalDist().inv_cdf(1 - .01 / (2 * 2 * len(CONDITIONS) * 3 * comb(len(items), 2)))
            groups = []
            for condition in CONDITIONS:
                jobs = [(profile, condition, i, False) for i in items]
                dry = dict(zip(items, pool.map(partial(dry_samples, parent, plan), jobs)))
                high = max(items, key=lambda i:fmean(dry[i][0]))
                finalists = [i for i in items if review.paired(dry[high][0], dry[i][0], critical)["lower"] <= 0]
                extra = {}
                if len(finalists) > 1:
                    jobs = [(profile, condition, i, True) for i in finalists]
                    extra = dict(zip(finalists, pool.map(partial(dry_samples, parent, plan), jobs)))
                    high = max(finalists, key=lambda i:fmean(dry[i][0] + extra[i][0]))
                all_ratings = []
                for rating in (0, 14, 15):
                    samples = {i:s[0] for i,s in dry.items()}
                    sources = {i:s[1] for i,s in dry.items()}
                    if rating:
                        req = focus.make_request(parent, profile, plan["profiles"][profile], condition, focus.ITERATIONS)
                        wet_hash = focus.sha(water.wet_request(req, rating))
                        wet = focus.batch.read(water.WORK / (wet_hash + ".json.gz"))
                        if wet["requestSha256"] != wet_hash or len(wet["samples"]) != focus.ITERATIONS:
                            raise ValueError("Mismatched wet samples")
                        samples[water.STRIDERS], sources[water.STRIDERS] = wet["samples"], wet_hash
                    winner = max(items, key=lambda i:fmean(samples[i])) if rating else high
                    rivals = []
                    for i in items:
                        if i == winner:
                            continue
                        a, b = samples[winner], samples[i]
                        if not rating and i in extra and winner in extra:
                            a, b = a+extra[winner][0], b+extra[i][0]
                        rivals.append(dict(item=i, iterations=len(a), **review.paired(a,b,critical)))
                    all_ratings.append(dict(waterCrit=rating, winner=winner, rivals=rivals, requests=sources,
                                            significant=all(r["lower"] > 0 for r in rivals)))
                groups.append(dict(condition=condition, critical=critical, trials=all_ratings,
                                   finalists={i:v[1] for i,v in extra.items()}))
            label = {trial["winner"] for g in groups for trial in g["trials"] if trial["significant"]}
            complete = len(label)==1 and all(t["significant"] for g in groups for t in g["trials"])
            data[profile] = dict(reference=focus.ids(plan["profiles"][profile]), items=items, groups=groups,
                                 winner=next(iter(label)) if complete else None)
            print(f"{profile}: all-scenario winner {data[profile]['winner']}", flush=True)
        focus.batch.save(WORK / "review.json", dict(parent=plan["signature"], revision=parent["revision"],
                        dryIterations=focus.ITERATIONS, extraIterations=review.EXTRA_ITERATIONS,
                        extraSeed=review.EXTRA_SEED, profiles=data))


if __name__ == "__main__":
    main()
