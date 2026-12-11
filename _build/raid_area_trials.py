"""Paired, terrain-specific December 11 trials. Results are local to the stated area."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
from statistics import NormalDist

import raid_sim_campaign as batch
from raid_measured import UPDATE_CLI, UPDATE_DB, UPDATE_PLAN, UPDATE_REVISION
from raid_role_measured import single_swap
from raid_sim_profiles import player
from raid_sim_update import WORK as PARENT

WORK = batch.BUILD / "cache/raid-area-20261211-9a96feab"
AREAS = {278268: (2, {"4": 18, "5": 6}, "PALADIN-1-a"),
         278433: (7, {"14": 12, "15": 12}, "WARRIOR-2-a")}
SWING = {f"{cls}-3-{side}" for cls in ("DRUID", "SHAMAN") for side in "ah"}


def signature(data):
    return hashlib.sha256(batch.encode(data)).hexdigest()


def prepare(parent, native):
    groups, runs = [], set()
    available = defaultdict(list)
    for job in parent["jobs"]:
        if not job["mob"] and job["pos"] >= 0 and not job.get("blocked") and not job["issues"]:
            available[job["profile"], job["pos"]].append(job)
    for number, (area, stats, _) in AREAS.items():
        record, issues = parent["hydration"][str(number)]
        if issues or record["scalingOptions"]["0"]["areaStats"] != [{"areaType": area, "stats": stats}]:
            raise ValueError(f"Unverified area effect on {number}")
        # single_swap normally rejects area bonuses for the generic ranking. In this experiment
        # the matching terrain is fixed and its exact native bonus was verified above.
        compare = native.copy()
        compare[number] = deepcopy(record)
        del compare[number]["scalingOptions"]["0"]["areaStats"]
        for (profile, pos), candidates in available.items():
            trial = next((j for j in candidates if j["item"] == number), None)
            if not trial or profile in SWING:
                continue
            details = parent["profiles"][profile]
            equipment = player(details["request"])["equipment"]["items"]
            target = single_swap(trial, equipment, compare, details["role"])
            if target is None:
                raise ValueError(f"No valid single-item substitution: {profile} {pos} {number}")
            options = [j for j in candidates if j["item"] != number
                       and not native[j["item"]].get("randomSuffixOptions")
                       and single_swap(j, equipment, native, details["role"]) == target]
            # Prefer the live pre-raid reference and other fully modelled pre-raid controls.
            options.sort(key=lambda j: (j["kind"] != "control", j["item"] != equipment[pos].get("id"), j["id"]))
            controls = options[:2]
            if len(controls) != 2:
                raise ValueError(f"Missing comparison gear: {profile} {pos} {number}")
            groups.append(dict(profile=profile, position=pos, item=number, area=area,
                               companion=target[-1], enchant=target[0], candidate=trial["id"],
                               controls=[j["id"] for j in controls]))
            runs.update((area, j["id"]) for j in [trial, *controls])
    if Counter(g["item"] for g in groups) != {278268: 14, 278433: 112}:
        raise ValueError("The reviewed coverage no longer matches the parent plan")
    manifest = dict(parent=parent["signature"], revision=parent["revision"], engineSha256=parent["engineSha256"],
                    nativeSha256=parent["nativeSha256"], iterations=2000, seed=batch.SEED,
                    swingExcluded=sorted(SWING), areas={i: {"areaType": a, "stats": s} for i, (a, s, _) in AREAS.items()},
                    groups=groups, runs=sorted(runs))
    # JSON object keys and tuples must round-trip before hashing.
    manifest = json.loads(batch.encode(manifest))
    manifest["signature"] = signature(manifest)
    return manifest


def area_plan(parent, job, area, extra=None):
    detail = deepcopy(parent["profiles"][job["profile"]])
    req = detail["request"]
    req["encounter"]["areaTypes"] = [area] if area else []
    if extra:
        stats = player(req).setdefault("bonusStats", {}).setdefault("stats", [])
        stats.extend([0] * max(0, 40 - len(stats)))
        for stat, value in extra.items():
            stats[int(stat)] += value
    return {**parent, "profiles": {job["profile"]: detail}}


def prove_activation(work, parent, manifest, n=8):
    evidence = {}
    for number, (area, stats, profile) in AREAS.items():
        group = next(g for g in manifest["groups"] if g["item"] == number and g["profile"] == profile)
        job = parent["jobs"][group["candidate"]]
        probes = {}
        for label, place, extra in (("neutral", 0, None), ("nativeArea", area, None), ("flatControl", 0, stats)):
            if label == "nativeArea" and n == 2000:
                # This exact scenario already ran as part of the equipment comparisons.
                proof = batch.read(result_path(work, area, job["id"]))
                native_samples, _ = validate_checkpoint(work, parent, manifest, area, job["id"])
                probes[label] = {"requestSha256": proof["requestSha256"], "samples": native_samples}
            else:
                run = batch.execute(work, area_plan(parent, job, place, extra), job, n)
                probes[label] = {"requestSha256": run["requestSha256"], "samples": run["samples"]}
        neutral, active, flat = (probes[k]["samples"] for k in ("neutral", "nativeArea", "flatControl"))
        changes = [abs(a - b) for k in active for a, b in zip(active[k], neutral[k], strict=True)]
        if not max(changes) > 0 or any(not math.isclose(a, b, abs_tol=1e-8, rel_tol=1e-10)
                                      for k in active for a, b in zip(active[k], flat[k], strict=True)):
            raise ValueError(f"The native area and independent stat control did not agree for {number}")
        evidence[str(number)] = {"profile": profile, "position": job["pos"], "bonus": stats, "runs": probes}
    name = "activation-2000.json.gz" if n == 2000 else "activation.json"
    batch.save(work / name, {"signature": manifest["signature"], "iterations": n, "items": evidence})


def result_path(work, area, job_id):
    return work / "results" / str(area) / f"{job_id}.json.gz"


def samples(row, parent, job):
    raw = row["native"]
    values = batch.check_result(raw, parent["profiles"][job["profile"]], 2000)
    if "dtps" in values:
        unit = raw["raidMetrics"]["parties"][0]["players"][0]
        values["tmi"] = unit["tmi"]["allValues"]
        if len(values["tmi"]) != 2000 or not all(map(math.isfinite, values["tmi"])):
            raise ValueError("Invalid tank smoothness samples")
    return values


def measure(work, parent, manifest, area, job_id):
    path = result_path(work, area, job_id)
    job = parent["jobs"][job_id]
    identity = {"signature": manifest["signature"], "job": job_id, "area": area, "iterations": 2000}
    if path.exists():
        validate_checkpoint(work, parent, manifest, area, job_id)
        return
    run = batch.execute(work, area_plan(parent, job, area), job, 2000)
    row = {**identity, "requestSha256": run["requestSha256"], "native": run["native"]}
    samples(row, parent, job)
    batch.save(path, row)


def validate_checkpoint(work, parent, manifest, area, job_id):
    job = parent["jobs"][job_id]
    path = result_path(work, area, job_id)
    row = batch.read(path)
    expected_hash = signature(batch.request_for(area_plan(parent, job, area), job, 2000))
    if (row["signature"], row["job"], row["area"], row["iterations"], row["requestSha256"]) != (
            manifest["signature"], job_id, area, 2000, expected_hash):
        raise ValueError(f"Stale area checkpoint: {path}")
    values = samples(row, parent, job)
    unit = row["native"]["raidMetrics"]["parties"][0]["players"][0]
    deaths = unit.get("chanceOfDeath") if "dtps" in values else None
    if "dtps" in values and (deaths is None or not 0 <= deaths <= 1):
        raise ValueError(f"Invalid chance of death: {path}")
    return values, deaths


def summarize(work, parent, manifest):
    comparisons = []
    for group in manifest["groups"]:
        target, target_deaths = validate_checkpoint(work, parent, manifest, group["area"], group["candidate"])
        controls = []
        for j in group["controls"]:
            control, control_deaths = validate_checkpoint(work, parent, manifest, group["area"], j)
            item = {"job": j, "item": parent["jobs"][j]["item"], "metrics": batch.comparisons(target, control)}
            if target_deaths is not None:
                item.update(targetChanceOfDeath=target_deaths, controlChanceOfDeath=control_deaths)
            controls.append(item)
        comparisons.append({**group, "comparisons": controls})
    tests = sum(len(c["metrics"]) for g in comparisons for c in g["comparisons"])
    critical = NormalDist().inv_cdf(1 - 0.05 / (2 * tests))
    for group in comparisons:
        for control in group["comparisons"]:
            for value in control["metrics"].values():
                value["simultaneous95HalfWidth"] = critical * value["pairedSE"]
    batch.save(work / "report.json", dict(signature=manifest["signature"], groups=comparisons,
                                         iterations=2000, seed=batch.SEED, swingExcluded=sorted(SWING),
                                         pairedMetricTests=tests, bonferroniCriticalValue=critical))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args()
    with batch.locked(WORK):
        (WORK / ".gitignore").write_text("*\n", encoding="ascii")
        parent = batch.read(PARENT / "plan.json.gz")
        db = Path(parent["engine"]).parent / "db.json"
        if (signature({k: v for k, v in parent.items() if k != "signature"}) != UPDATE_PLAN
                or parent["signature"] != UPDATE_PLAN or parent["revision"] != UPDATE_REVISION
                or batch.digest(Path(parent["engine"])) != UPDATE_CLI or batch.digest(db) != UPDATE_DB):
            raise ValueError("The signed parent or the simulator has changed")
        manifest = prepare(parent, {i["id"]: i for i in batch.read(db)["items"]})
        path = WORK / "plan.json"
        if path.exists() and batch.read(path) != manifest:
            raise ValueError("The existing terrain manifest has changed")
        batch.save(path, manifest)
        prove_activation(WORK, parent, manifest)
        if args.report_only:
            prove_activation(WORK, parent, manifest, 2000)
            summarize(WORK, parent, manifest)
            return
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(measure, WORK, parent, manifest, a, j) for a, j in manifest["runs"]]
            for count, future in enumerate(as_completed(futures), 1):
                future.result()
                if count % 12 == 0 or count == len(futures):
                    print(f"{count}/{len(futures)} terrain checks", flush=True)
        prove_activation(WORK, parent, manifest, 2000)
        summarize(WORK, parent, manifest)


if __name__ == "__main__":
    main()
