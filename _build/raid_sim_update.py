"""Prepare and resume the December 11 paired raid comparisons on the updated Forever engine."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import subprocess
import time

import raid_sim_campaign as batch
import raid_sim_selection as selection


REVISION = "9a96feab5829b3d4a6e62441902de39b2b4b1259"
DATABASE = "11631521dcb5fb2dff8b3e910459eef170fb9b96f9bfe566162cdfdf7e77f843"
ENGINE = batch.BUILD / "cache/wowsims-9a96feab"
WORK = batch.BUILD / "cache/raid-phase1-20261211-9a96feab"


def load_plan(work):
    plan = batch.read(work / "plan.json.gz")
    signature = hashlib.sha256(batch.encode({k: v for k, v in plan.items() if k != "signature"})).hexdigest()
    if plan["revision"] != REVISION or plan["signature"] != signature:
        raise ValueError("Incorrect plan signature or revision")
    return plan


def setup_worker(work):
    global folder, plan, baselines
    folder = work
    plan = load_plan(work)
    baselines = {(j["profile"], j["mob"]): j for j in plan["jobs"] if j["kind"] == "baseline"}


def checkpoint(stage, job, n):
    path = batch.job_path(folder, stage, job)
    row = batch.read(path)
    if (row["signature"], row["job"], row["profile"], row["iterations"]) != (
            plan["signature"], job["id"], job["profile"], n):
        raise ValueError(f"Stale checkpoint {path}")
    return row


@lru_cache(maxsize=256)
def baseline(profile, mob, stage):
    n = 8 if stage == "pilot" else plan["iterations"]
    row = checkpoint(stage, baselines[profile, mob], n)
    if row["state"] != "measured":
        return None, row.get("reason", row["state"])
    return batch.check_result(row["native"], plan["profiles"][profile], n), None


def simulate(stage, job_id):
    job = plan["jobs"][job_id]
    profile, mob = job["profile"], job["mob"]
    path = batch.job_path(folder, stage, job)
    n = 8 if stage == "pilot" else plan["iterations"]
    if path.exists():
        cached = checkpoint(stage, job, n)
        if cached["state"] != "error" or "native" in cached:
            return cached["state"]
    row = dict(signature=plan["signature"], iterations=n, job=job_id, profile=profile)
    reason = job.get("blocked")
    reference = None
    if not reason and stage != "pilot":
        _, reason = baseline(profile, 0, "pilot")
        if reason:
            reason = "Profile pilot: " + reason
        elif job["kind"] != "baseline":
            reference, reason = baseline(profile, mob, "results")
            if reason:
                reason = "Matching baseline: " + reason
    if reason:
        row.update(state="blocked", reason=reason)
    else:
        try:
            if stage == "results" and job["kind"] != "baseline" and not job["set"]:
                base_job = baselines[profile, mob]
                same = checkpoint(stage, base_job, n)
                expected = hashlib.sha256(batch.encode(batch.request_for(plan, job, n))).hexdigest()
                if same["requestSha256"] != expected:
                    raise ValueError("Empty substitution differs from the reference request")
                evidence = dict(native=same["native"], requestSha256=expected, samples=reference,
                                sameInputBaseline=base_job["id"])
            else:
                evidence = batch.execute(folder, plan, job, n)
            samples = evidence.pop("samples")
            row.update(evidence, state="partial" if job["issues"] else "measured",
                       issues=job["issues"], metrics=batch.comparisons(samples, reference or samples))
        except batch.InvalidMeasurement as err:
            row.update(err.evidence, state="error", reason=str(err))
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as err:
            raise RuntimeError(f"Job {job_id}, {profile}: {err}") from err
    batch.save(path, row)
    return row["state"]


def process_group(pool, work, plan, stage, jobs, counts, total):
    futures = {pool.submit(simulate, stage, j["id"]): j["id"] for j in jobs}
    last = 0
    for task in as_completed(futures):
        counts[task.result()] += 1
        now = time.monotonic()
        if now - last >= 20:
            batch.report(work, plan, stage, counts, futures[task], "running", total)
            print(f"{stage} {sum(counts.values())}/{total}: {dict(counts)}", flush=True)
            last = now


def run(work, workers):
    plan = load_plan(work)
    if batch.digest(Path(plan["engine"])) != plan["engineSha256"]:
        raise ValueError("The engine differs from the prepared plan")
    needed = set(selection.load(work, plan)["jobs"])
    bases = [j for j in plan["jobs"] if j["id"] in needed and j["kind"] == "baseline"]
    pilots = [j for j in bases if not j["mob"]]
    candidates = [j for j in plan["jobs"] if j["id"] in needed and j["kind"] != "baseline"]
    with ProcessPoolExecutor(max_workers=workers, initializer=setup_worker, initargs=(work,)) as pool:
        for stage, groups in (("pilot", [pilots]), ("results", [bases, candidates])):
            counts = Counter()
            total = sum(len(group) for group in groups)
            for group in groups:
                process_group(pool, work, plan, stage, group, counts, total)
            batch.report(work, plan, stage, counts, None, "processed", total)
            print(f"{stage} completed: {dict(counts)}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "select", "run"))
    parser.add_argument("--work", type=Path, default=WORK)
    parser.add_argument("--workers", type=int, default=min(12, os.cpu_count() or 1))
    args = parser.parse_args()
    with batch.locked(args.work):
        if args.command == "prepare":
            args.engine = ENGINE / ("wowsimcli.exe" if os.name == "nt" else "wowsimcli")
            args.native_db = ENGINE / "db.json"
            args.forever_db = batch.BUILD / "cache/ForeverDB"
            args.iterations = 2000
            batch.prepare(args.work, args, revision=REVISION, native_sha=DATABASE, added_on="2026-12-11")
        elif args.command == "select":
            selection.select(args.work, load_plan(args.work))
        else:
            run(args.work, args.workers)


if __name__ == "__main__":
    main()
