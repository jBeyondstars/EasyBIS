"""Targeted Shadow Priest neck comparisons on the fixed, phase-one neutral raid outfits."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from math import comb
from statistics import NormalDist

import ladders
import raid_dps_soulrip as soul

m = soul.m
WORK = m.batch.BUILD / "cache/raid-shadow-necks-20261211"
STAGES = [(700, 986030001), (12000, 986060001), (50000, 986100001)]
REWARDS = {18403, 18404, 18406}
NAMES = ("PRIEST-3-a", "PRIEST-3-h")
# Require damaging casts of all three core spells on these level-60 Shadow rotations.
SIGNATURES = {18807, 10947, 10894}


def gear_for(plan, supplementary, name):
    base = deepcopy(plan["profiles"][name]["reference"])
    for row in supplementary["outfits"]:
        if row["profile"] != name:
            continue
        if row["reference"] != m.focus.ids(base):
            raise ValueError("The Shadow outfit no longer matches the parent plan")
        for i, ident in enumerate(row["winner"]):
            if ident != base[i].get("id", 0):
                base[i]["id"] = ident
            base[i].pop("randomSuffix", None)
            if suffix := row.get("winnerSuffixes", [0] * 17)[i]:
                base[i]["randomSuffix"] = suffix
    return base


def legal(gear):
    return sum(p.get("id") in REWARDS for p in gear) <= 1


def menu(db, natives, native_db, name):
    side = name[-1]
    pool = ladders.visible(
        ladders.full_ladder(db, "PRIEST", 3, "pve", "neck"),
        (side, False, False, 1, False, None),
    )
    choices = {
        (e.shown(side), e.suffix or 0)
        for e in pool
        if e.can_be_best and (not e.random or e.suffix)
    }
    choices.update({(278504, 0), (22403, 0), (18404, 0), (18691, 0), (18728, 0)})
    missing = sorted(i for i, s in choices if i not in natives)
    choices = {(i, s) for i, s in choices if i in natives}
    # All random necklaces in the native DB share one suffix pool and no base stats.
    # The Prismatic Pendant has the largest suffix budget: test every roll that increases
    # a Shadow spell stat, intellect, spirit or mana regeneration on this one.
    rolled = [
        i
        for i in natives.values()
        if i.get("type") == 2 and i.get("randomSuffixOptions")
    ]
    strong = natives[12048]
    opts = set(strong["randomSuffixOptions"])
    common = strong["scalingOptions"]["0"]["randPropPoints"]
    if any(
        set(i["randomSuffixOptions"]) != opts
        or i["scalingOptions"]["0"].get("stats")
        or i["scalingOptions"]["0"]["randPropPoints"] > common
        for i in rolled
    ):
        raise ValueError("Review native necklace suffix options/weights")
    ss = {s["id"]: s for s in native_db["randomSuffixes"]}
    shadow = {s for s in ss if ss[s]["name"] == "of Shadow Wrath"}
    if shadow & opts:
        raise ValueError("A Shadow Wrath enchant is now obtainable on necklaces")
    for su in sorted(opts):
        if any(ss[su]["stats"][j] for j in (3, 5, 11, 13, 17, 18, 31)):
            choices.add((12048, su))
    return choices, missing, sorted(shadow)


def run(workers=10):
    WORK.mkdir(exist_ok=True, parents=True)
    plan = m.batch.read(m.WORK / "plan.json.gz")
    supp = m.batch.read(m.EXPORT)
    parent = m.tier.read_parent()
    native_db = m.batch.read(m.focus.update.ENGINE / "db.json")
    natives = {x["id"]: x for x in native_db["items"]}
    db = m.focus.fdb.load(m.batch.BUILD / "cache/ForeverDB")
    actual_sha = m.batch.digest(m.CURRENT)
    engine = dict(parent, engine=str(m.CURRENT))
    candidates = {}
    profiles = {}
    for name in NAMES:
        base = gear_for(plan, supp, name)
        pool, missing, shadow = menu(db, natives, native_db, name)
        trials = {}
        for ident, suffix in sorted(pool):
            trial = deepcopy(base)
            trial[1]["id"] = ident
            if suffix:
                trial[1]["randomSuffix"] = suffix
            if legal(trial):
                trials[f"{ident}~{suffix}"] = trial
        profiles[name] = dict(
            reference=base,
            missing=missing,
            unavailableShadowWrath=shadow,
            trials=trials,
        )
        candidates[name] = set(trials)
    requests = {n: {} for n in NAMES}
    results = {}
    for stage, (n, seed) in enumerate(STAGES):
        jobs = [(name, k) for name, ids in candidates.items() for k in sorted(ids)]

        def sim(job):
            name, k = job
            gear = profiles[name]["trials"][k]
            req = m.focus.make_request(parent, name, gear, ("generic", 0), n, seed)
            sha = m.tier.digest(req)
            f = WORK / (m.tier.digest((actual_sha, sha)) + ".json.gz")
            if not f.exists():
                m.batch.save(f, m.tier.simulate(req, engine, name, WORK))
            row = m.batch.read(f)
            if (
                row["requestSha256"] != sha
                or row["iterations"] != n
                or len(row["samples"]) != n
            ):
                raise ValueError("Incomplete simulation samples")
            active = [
                (i, x)
                for i, x in row["actions"].items()
                if x > 0 and int(i) in SIGNATURES
            ]
            if {int(spell) for spell, _ in active} != SIGNATURES:
                raise ValueError(f"{name} missing Shadow rotation: {row['actions']}")
            return name, k, sha, row

        with ThreadPoolExecutor(max_workers=workers) as pool:
            for name, k, sha, row in pool.map(sim, jobs):
                requests[name].setdefault(k, {})[stage] = sha
                results[sha] = row
        for name in NAMES:
            active = candidates[name]
            if len(active) <= 1:
                continue
            count = len(profiles[name]["trials"])
            z = NormalDist().inv_cdf(1 - 0.05 / (2 * len(STAGES) * comb(count, 2)))

            def pair(a, b):
                used = sorted(requests[name][a].keys() & requests[name][b].keys())
                av = [v for i in used for v in results[requests[name][a][i]]["samples"]]
                bv = [v for i in used for v in results[requests[name][b][i]]["samples"]]
                diff = m.joint.review.paired(av, bv, z)
                return dict(
                    delta=diff["delta"],
                    lower=diff["lower"],
                    upper=diff["delta"] + z * diff["pairedSE"],
                    n=len(av),
                )

            win = max(active, key=lambda k: results[requests[name][k][stage]]["mean"])
            cmp = {k: pair(win, k) for k in requests[name] if k != win}
            candidates[name] = {win} | {
                k for k, v in cmp.items() if v["lower"] <= 1 and k in active
            }
            print(
                name,
                stage + 1,
                "winner",
                win,
                [
                    (k, round(v["delta"], 3), round(v["lower"], 3))
                    for k, v in sorted(cmp.items(), key=lambda kv: kv[1]["delta"])[:7]
                ],
                flush=True,
            )
            data = dict(
                reference=profiles[name]["reference"],
                best=win,
                comparisons=cmp,
                critical=z,
                requests=requests[name],
                missing=profiles[name]["missing"],
                nTrials=count,
                actions=results[requests[name][win][stage]]["actions"],
            )
            m.batch.save(WORK / (name + ".json"), data)
        if all(len(c) <= 1 for c in candidates.values()):
            break
    return profiles


if __name__ == "__main__":
    run()
