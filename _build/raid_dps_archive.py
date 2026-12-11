"""Reanalyse paired DPS samples from the completed December 10 campaign."""
import argparse
from collections import Counter, defaultdict
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
from statistics import NormalDist, fmean
import tempfile

import raid_measured as measured
from raid_measured_update import comparisons, signed_digest
from raid_role_measured import load, native_trial, paired_interval, single_swap
from raid_sim_campaign import ENGINE_DIR, SEED, WORK
from raid_sim_profiles import SLOTS, player


def verify_archive(plan, evidence):
    if (signed_digest(plan) != measured.PLAN or plan["signature"] != measured.PLAN
            or plan["revision"] != measured.VERIFIED_REVISION or plan["engineSha256"] != measured.ARCHIVE_CLI
            or plan["nativeSha256"] != measured.ARCHIVE_DB or plan["iterations"] != 2000
            or evidence["plan"] != plan["signature"] or evidence["engine"] != plan["engineSha256"]
            or evidence["iterations"] != plan["iterations"] or evidence["checkedJobs"] != len(plan["jobs"])):
        raise ValueError("Unverified December 10 campaign or incomplete audit")
    proofs = {r["job"]: r for r in evidence["rows"]}
    if (len(proofs) != len(evidence["rows"]) or len(proofs) != len(plan["jobs"])
            or set(proofs) != {j["id"] for j in plan["jobs"]}):
        raise ValueError("Missing or repeated archived DPS job")
    for j in plan["jobs"]:
        r = proofs[j["id"]]
        if (r["profile"], r["kind"], r["slotIndex"], r["item"], r["mob"], r["appliedGearChanges"]) != (
                j["profile"], j["kind"], j["pos"], j["item"], j["mob"], j["set"]):
            raise ValueError(f"Incorrect identity for archived DPS job {j['id']}")
    return proofs


def check_pairing(trial, reference, proof):
    """Reproduce the archived paired error to verify combat order against the shared baseline."""
    same = {"rel_tol": 1e-8, "abs_tol": 1e-8}
    delta, error = paired_interval(trial.samples["dps"], reference.samples["dps"], 1.)
    if not math.isclose(delta, proof["delta"], **same) or not math.isclose(error, proof["pairedSE"], **same):
        raise ValueError(f"Archived combat pairing differs from the original audit for job {trial.job}")


def fury_ranged_scenarios(plan, proofs, work, native):
    """Keep the creature-specific knives out of the unconditional comparison graph."""
    bow, knives = 278666, 278260
    conditional = native[knives]["scalingOptions"]["0"]["mobTypeStats"]
    if conditional != [{"mobTypes": [8], "stats": {"14": 9, "15": 9}}] or native[bow].get("mobTypes"):
        raise ValueError("Unexpected target bonus on the Fury ranged weapons")
    profiles = ("WARRIOR-2-a", "WARRIOR-2-h")
    jobs = [j for j in plan["jobs"] if j["profile"] in profiles and j["pos"] in (-1, 16) and j["mob"] in (0, 8)]
    families = Counter((j["profile"], j["mob"]) for j in jobs)
    comparisons_tested = sum(math.comb(n, 2) for n in families.values())
    critical = NormalDist().inv_cdf(1 - .05 / (2 * comparisons_tested))
    result = {}
    for profile in profiles:
        gear = player(plan["profiles"][profile]["request"])["equipment"]["items"]
        rows = []
        for mob in (0, 8):
            tasks = [j for j in jobs if j["profile"] == profile and j["mob"] == mob]
            baseline, = [j for j in tasks if j["kind"] == "baseline"]
            trials = {}
            for j in [baseline, *(t for t in tasks if t["item"] in (bow, knives))]:
                proof = proofs[j["id"]]
                expected_notes = ["Applies only to the recorded creature type"] if mob else []
                if (proof["state"] != "measured" or proof["notes"] != expected_notes
                        or proof["requiresReview"] != bool(expected_notes) or j["issues"] or j.get("blocked")
                        or j.get("artisanSlots", 1) != 1):
                    raise ValueError(f"Unverified ranged context for {j['id']}")
                if j is not baseline:
                    replacement = j["set"].get("16", {})
                    if (set(j["set"]) != {"16"} or replacement.get("id") != j["item"] or set(replacement) - {"id", "enchant"}
                            or replacement.get("enchant") != gear[16].get("enchant")):
                        raise ValueError(f"Ranged loadout differs from its single-slot substitution: {j['id']}")
                # The only review note allowed above is the exact creature we are reporting.
                trial = native_trial(plan, j, work, {**proof, "requiresReview": False}, native,
                                     as_item=gear[16]["id"] if j is baseline else None)
                if j is baseline:
                    reference = trial
                else:
                    check_pairing(trial, reference, proof["metrics"]["dps"])
                    trials[j["item"]] = trial
            row = {"mob": mob, "baselineJob": baseline["id"], "trials": [
                {"item": t.item, "job": t.job, "dps": fmean(t.samples["dps"])} for t in trials.values()]}
            if set(trials) == {bow, knives}:
                delta, radius = paired_interval(trials[bow].samples["dps"], trials[knives].samples["dps"], critical)
                row["bowMinusKnives"] = [round(delta, 6), round(radius, 6)]
            else:
                row["unmeasuredItems"] = sorted({bow, knives} - trials.keys())
            rows.append(row)
        result[profile] = rows
    return {"slot": "ranged", "status": "excluded", "reason": "Bloodthirst (23894) was never cast by the archived Fury rotation.",
            "mobTypes": {"0": "neutral", "8": "undead"}, "simultaneousTests": comparisons_tested, "profiles": result}


def export(work, native_file):
    plan = load(work / "plan.json.gz")
    proofs = verify_archive(plan, load(work / "evidence.json.gz"))
    raw = native_file.read_bytes()
    if hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() != plan["nativeSha256"]:
        raise ValueError("Archived simulator database does not match the measurements")
    native = {i["id"]: i for i in json.loads(raw)["items"]}
    for item, (record, _) in plan["hydration"].items():
        native.setdefault(int(item), record)
    launches = set(plan["direct"])
    profiles = {}
    counts = Counter()
    by_profile = defaultdict(list)
    for job in plan["jobs"]:
        if plan["profiles"][job["profile"]]["role"] == "dps" and not job["mob"]:
            by_profile[job["profile"]].append(job)

    for profile, jobs in sorted(by_profile.items()):
        gear = player(plan["profiles"][profile]["request"])["equipment"]["items"]
        baseline, = [j for j in jobs if j["kind"] == "baseline"]
        reference = native_trial(plan, baseline, work, proofs[baseline["id"]], native, as_item=gear[0]["id"])
        if reference is None:
            raise ValueError(f"Missing archived DPS baseline for {profile}")
        by_slot = defaultdict(list)
        for job in jobs:
            if job["kind"] == "baseline" or job["issues"]:
                continue
            proof = proofs[job["id"]]
            context = single_swap(job, gear, native, "dps")
            if context is None or proof["notes"]:
                continue
            trial = native_trial(plan, job, work, proof, native)
            if trial is None:
                continue
            check_pairing(trial, reference, proof["metrics"]["dps"])
            trial.context = (job["pos"], *context)
            trial.kind = "launch" if job["item"] in launches else "control"
            by_slot[SLOTS[job["pos"]]].append(trial)
            counts["candidateTrials"] += 1
        # A reference can also be the control item at this exact position. It
        # shares the request and all other equipment with its substitutions.
        for pos, piece in enumerate(gear):
            item = piece.get("id")
            slot = SLOTS[pos]
            row = native.get(item, {})
            if (not by_slot[slot] or not row or row.get("setId") or row.get("itemEffects")
                    or row.get("randomSuffixOptions")):
                continue
            context = single_swap({**baseline, "pos": pos, "item": item}, gear, native, "dps")
            if context is None or any(t.item == item and t.context == (pos, *context) for t in by_slot[slot]):
                continue
            by_slot[slot].append(replace(reference, item=item, context=(pos, *context)))
            counts["referenceControls"] += 1
        groups = {slot: comparisons(trials, launches) for slot, trials in by_slot.items()}
        profiles[profile] = {slot: [g for g in groups[slot] if g["edges"]]
                             for slot in groups if any(g["edges"] for g in groups[slot])}
        counts["comparisons"] += sum(len(g["edges"]) for groups in profiles[profile].values() for g in groups)
    return {"revision": plan["revision"], "plan": plan["signature"], "engineSha256": plan["engineSha256"],
            "nativeSha256": plan["nativeSha256"], "iterations": plan["iterations"], "seed": SEED,
            "protocol": measured.ARCHIVE_PROTOCOL, "reviewedJobs": len(proofs), "counts": dict(counts),
            "unusableProfiles": sorted(measured.INACTIVE_ROTATIONS[plan["signature"]]),
            "conditionalFury": fury_ranged_scenarios(plan, proofs, work, native), "profiles": profiles}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=WORK)
    parser.add_argument("--native-db", type=Path, default=ENGINE_DIR / "db.json")
    parser.add_argument("--out", type=Path, default=measured.DIRECTORY / measured.ARCHIVE_FILENAME)
    args = parser.parse_args()
    data = export(args.work, args.native_db)
    with tempfile.NamedTemporaryFile(dir=args.out.parent, mode="w", encoding="utf-8", newline="\n", delete=False) as out:
        temp = Path(out.name)
        json.dump(data, out, indent=1, allow_nan=False)
        out.write("\n")
    temp.replace(args.out)
    print(f"{data['counts']} from {len(data['profiles'])} DPS profiles: {args.out}")


if __name__ == "__main__":
    main()
