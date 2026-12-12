"""Paired Phase 1 main-hand trials on the final Warrior outfits."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from statistics import fmean, stdev, NormalDist
from math import sqrt
import raid_dps_equiv_warrior_destiny as wd
import raid_dps_outfits as fits
import raid_dps_weapon_sensitivity as ws

m = ws.m
WORK = m.batch.BUILD / "cache/warrior-main-20261212"
EXPORT = m.batch.BUILD / "corrections/warrior_main_20261212.json"
CANDIDATES = {
    1: (
        647,
        12592,
        278614,
        278217,
        278661,
        280206,
        278669,
        278202,
        278228,
        278477,
        278427,
        278991,
        13348,
        13982,
    ),
    2: (278555, 22384, 278222, 278447, 278227, 280207, 278218, 11684),
}


def run(candidates, output, n=4000, seed=121276431):
    WORK.mkdir(exist_ok=True)
    parent = m.tier.read_parent()
    engine = dict(parent, engine=str(m.CURRENT))
    sha = m.batch.digest(m.CURRENT)
    plan = m.batch.read(ws.warrior.WORK / "plan.json.gz")
    report = dict(revision=m.CURRENT_REVISION, engine=sha, n=n, seed=seed, profiles={})
    critical = NormalDist().inv_cdf(
        1 - 0.05 / (4 * sum(len(v) * (len(v) - 1) // 2 for v in candidates.values()))
    )
    report["critical"] = critical
    jobs = []
    for spec, items in candidates.items():
        for side in "ah":
            name = f"WARRIOR-{spec}-{side}"
            ref = next(
                t.reference
                for t in fits.equivalences()["WARRIOR", spec]
                if t.side == side and t.reference[14][0] == items[0]
            )
            gear = (
                m.batch.read(wd.ROOT / (name + "-wrist") / "review.json")["gear"]
                if spec == 1
                else deepcopy(plan["profiles"][name]["reference"])
            )
            for part, (item, suffix) in zip(gear, ref, strict=True):
                if part.get("id", 0) != item:
                    assert spec == 2 and item == 278616
                    part["id"] = item
                assert part.get("randomSuffix", 0) == suffix
            report["profiles"][name] = dict(gear=gear, rows={})
            jobs.extend((name, item) for item in items)

    def simulate(job):
        name, item = job
        gear = deepcopy(report["profiles"][name]["gear"])
        gear[14]["id"] = item
        req = wd.eq.joint.challengers.make_request(parent, name, gear, 0, 0, 0, n, seed)
        key = m.tier.digest(req)
        path = WORK / (m.tier.digest([sha, key]) + ".json.gz")
        if not path.exists():
            m.batch.save(
                path, m.tier.simulate(req, engine, name, WORK, warrior_rotation=True)
            )
        row = m.batch.read(path)
        assert row["requestSha256"] == key and len(row["samples"]) == n
        print(name, item, round(row["mean"], 2), flush=True)
        return job, row

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(pool.map(simulate, jobs))
    for (name, item), row in results.items():
        profile = report["profiles"][name]
        base = results[name, profile["gear"][14]["id"]]
        diff = [a - b for a, b in zip(row["samples"], base["samples"], strict=True)]
        profile["rows"][item] = dict(
            delta=fmean(diff),
            width=critical * stdev(diff) / sqrt(n),
            mean=row["mean"],
            request=row["requestSha256"],
        )
    m.batch.save(output, report)


def compare_outfits():
    """Verify the new starting outfit directly against the proposed final one."""
    parent = m.tier.read_parent()
    engine = dict(parent, engine=str(m.CURRENT))
    sha = m.batch.digest(m.CURRENT)
    plan = m.batch.read(ws.warrior.WORK / "plan.json.gz")
    n, seed = 6000, 121276433
    first = m.batch.read(EXPORT)
    result = dict(n=n, seed=seed, engine=sha, revision=m.CURRENT_REVISION, outfits=[])
    archive = m.batch.read(fits.FILE)["outfits"]

    def trial(name):
        spec = int(name.split("-")[1])
        trials = [r for r in archive if r["profile"] == name]
        ref = next(
            r["reference"][:]
            for r in trials
            if not any(t["winner"] == r["reference"] for t in trials)
        )
        ref[14] = 647 if spec == 1 else 22384
        before = deepcopy(plan["profiles"][name]["reference"])
        for piece, item in zip(before, ref, strict=True):
            if item:
                piece["id"] = item
        after = deepcopy(first["profiles"][name]["gear"])
        after[14]["id"] = ref[14]
        winner = [i.get("id", 0) for i in after]

        def sim(gear):
            req = wd.eq.joint.challengers.make_request(
                parent, name, gear, 0, 0, 0, n, seed
            )
            return m.tier.simulate(req, engine, name, WORK, warrior_rotation=True)

        old, new = sim(before), sim(after)
        diffs = [b - a for a, b in zip(old["samples"], new["samples"], strict=True)]
        delta = fmean(diffs)
        width = NormalDist().inv_cdf(1 - 0.05 / 8) * stdev(diffs) / sqrt(n)
        print(name, delta, width, flush=True)
        changed = [i for i in range(17) if ref[i] != winner[i]]
        return dict(
            profile=name,
            reference=ref,
            winner=winner,
            positions=sorted(changed + [14]),
            delta=delta,
            width=width,
            requests=[old["requestSha256"], new["requestSha256"]],
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        result["outfits"] = list(pool.map(trial, sorted(first["profiles"])))
    m.batch.save(EXPORT.with_name("warrior_outfits_20261212.json"), result)


def confirm_waist():
    """Only keep the previous belt tie if it also holds with Persuader."""
    parent = m.tier.read_parent()
    engine = dict(parent, engine=str(m.CURRENT))
    confirm = m.batch.read(EXPORT.with_name("warrior_fury_confirm_20261212.json"))
    n, seed, sha = 64000, 121276434, confirm["engine"]
    assert m.batch.digest(m.CURRENT) == sha

    def compare(name):
        trial = confirm["profiles"][name]
        gear = deepcopy(trial["gear"])
        gear[14]["id"] = 22384
        ref = wd.eq.joint.challengers.make_request(
            parent, name, deepcopy(gear), 0, 0, 0, n, seed
        )
        base = m.tier.simulate(ref, engine, name, WORK, warrior_rotation=True)
        gear[7]["id"] = 279497
        req = wd.eq.joint.challengers.make_request(parent, name, gear, 0, 0, 0, n, seed)
        other = m.tier.simulate(req, engine, name, WORK, warrior_rotation=True)
        diff = [b - a for a, b in zip(base["samples"], other["samples"], strict=True)]
        width = NormalDist().inv_cdf(1 - 0.05 / 8) * stdev(diff) / sqrt(n)
        print(name, fmean(diff), width, flush=True)
        return name, dict(
            id=279497,
            delta=fmean(diff),
            lower=fmean(diff) - width,
            upper=fmean(diff) + width,
            n=n,
            seed=seed,
            referenceRequest=base["requestSha256"],
            request=other["requestSha256"],
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        result = dict(pool.map(compare, confirm["profiles"]))
    m.batch.save(EXPORT.with_name("warrior_waist_20261212.json"), result)


if __name__ == "__main__":
    run(CANDIDATES, EXPORT)
    run(
        {2: (278555, 22384, 11684, 278222, 278218)},
        EXPORT.with_name("warrior_fury_confirm_20261212.json"),
        16000,
        121276432,
    )
    compare_outfits()
    confirm_waist()
