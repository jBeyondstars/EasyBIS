"""Export same-outfit comparisons for the December 11 raid discoveries."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import replace
import gzip
import hashlib
import json
from pathlib import Path
import tempfile

from raid_measured import (DIRECTORY, UPDATE_CLI, UPDATE_DB, UPDATE_FILENAME, UPDATE_PLAN,
                          UPDATE_REVISION, UPDATE_SELECTION, UPDATE_SWING)
from raid_role_measured import (Trial, comparable_pairs, load, native_trial, single_swap,
                               swing_result, swing_trial, unresolved, validate_samples)
from raid_sim_campaign import BUILD, encode, review
from raid_sim_profiles import SLOTS, player


SWING_PROFILES = {f"{cls}-3-{side}" for cls in ("DRUID", "SHAMAN") for side in "ah"}
# Release identifier, eight assets, injury scenario, duration and seed, independent of the gear.
SWING_PROTOCOL = "92c6347ed783ed9cf00faf2596af0350ac7813d4ee12adc75e406ff98d72cdb1"


def signed_digest(data):
    return hashlib.sha256(encode({k: v for k, v in data.items() if k != "signature"})).hexdigest()


def selection_jobs(plan, selection):
    if (signed_digest(plan) != plan["signature"] or plan["signature"] != UPDATE_PLAN or plan["revision"] != UPDATE_REVISION
            or plan["engineSha256"] != UPDATE_CLI or plan["nativeSha256"] != UPDATE_DB or plan["iterations"] != 2000):
        raise ValueError("Unverified raid campaign")
    if not set(plan["targets"]) <= set(plan["direct"]) or len(set(plan["targets"])) != len(plan["targets"]):
        raise ValueError("Invalid raid discovery targets")
    if (signed_digest(selection) != selection["signature"] or selection["signature"] != UPDATE_SELECTION
            or selection["parentPlan"] != plan["signature"] or selection["targets"] != plan["targets"]):
        raise ValueError("Unverified raid job selection")
    selected, existing = set(selection["jobs"]), set(selection["extraCompleted"])
    planned = {j["id"] for j in plan["jobs"]}
    targets = set(plan["targets"])
    if (len(planned) != len(plan["jobs"]) or len(selected) != len(selection["jobs"])
            or len(existing) != len(selection["extraCompleted"]) or not selected.isdisjoint(existing)
            or not (selected | existing) <= planned
            or not {j["id"] for j in plan["jobs"] if j["item"] in targets} <= selected):
        raise ValueError("Invalid job coverage for the signed raid selection")
    return selected, existing


def verify_inputs(plan, selection, evidence):
    selected, existing = selection_jobs(plan, selection)
    if (evidence["plan"] != plan["signature"] or evidence["engine"] != plan["engineSha256"]
            or evidence["iterations"] != plan["iterations"] or evidence["checkedJobs"] != len(evidence["rows"])):
        raise ValueError("Incomplete or mismatched raid campaign")
    proofs = {r["job"]: r for r in evidence["rows"]}
    if len(proofs) != len(evidence["rows"]) or set(proofs) != selected | existing:
        raise ValueError("Raid evidence differs from the exact selected and completed jobs")
    for j in plan["jobs"]:
        if j["id"] not in proofs:
            continue
        r = proofs[j["id"]]
        if (r["profile"], r["kind"], r["slotIndex"], r["item"], r["mob"], r["appliedGearChanges"]) != (
                j["profile"], j["kind"], j["pos"], j["item"], j["mob"], j["set"]):
            raise ValueError(f"Raid audit differs from job {j['id']}")
    return proofs


def review_selection(work):
    plan = load(work / "plan.json.gz")
    selection = load(work / "selection.json")
    selected, existing = selection_jobs(plan, selection)
    required = selected | existing
    jobs = [j for j in plan["jobs"] if j["id"] in required]
    missing = [j["id"] for j in jobs if not (work / "results" / j["profile"] / f"{j['id']}.json.gz").is_file()]
    if missing:
        raise ValueError(f"{len(missing)} selected native checkpoints still missing (first: {missing[0]})")
    review(work, {**plan, "jobs": jobs}, BUILD / "cache/ForeverDB")
    verify_inputs(plan, selection, load(work / "evidence.json.gz"))


def comparisons(trials, targets):
    """Keep distinct positions, enchants, set partners and metrics on their own scale."""
    cohorts = defaultdict(list)
    for trial in trials:
        cohorts[trial.context].append(trial)
    # The addon distinguishes the fixed companion. If two outfits for that companion
    # contain the same candidate, it cannot show which of those trials a rank describes.
    by_companion = defaultdict(Counter)
    for context, rows in cohorts.items():
        by_companion[context[-1]].update({t.item for t in rows})
    ranked = defaultdict(lambda: {"items": [], "edges": []})
    for context, rows in cohorts.items():
        partner = context[-1]
        rows = [t for t in rows if by_companion[partner][t.item] == 1]
        if len(rows) < 2 or not any(t.item in targets for t in rows):
            continue
        if len({t.item for t in rows}) != len(rows):
            raise ValueError("Repeated candidate within the same measured outfit")
        # All comparisons here are new measurements, including retested Phase 1 controls.
        group = ranked[partner]
        group["items"].extend(t.item for t in rows)
        group["edges"].extend(comparable_pairs(rows))
        if partner:
            group["companion"] = partner
    for group in ranked.values():
        group["items"].sort()
    return list(ranked.values())


def swing_reference(folder, profile, gear, n):
    row = load(folder / profile / "reference.json")
    if (row["profile"] != profile or row["nativeEquipment"] != gear or row["request"]["gear"] != [p.get("id", 0) for p in gear]
            or row["request"]["enchants"] != row["weaponEnchant"]["applied"]
            or row["weaponEnchant"]["native"] != gear[14].get("enchant", 0) or row["issues"] != row["weaponEnchant"]["issues"]
            or not row["healBySpell"] or not row["model"]["activeSpells"]):
        raise ValueError(f"Invalid Restoration reference: {profile}")
    validate_samples(row["samples"], n)
    control = row["controlPlus100Healing"]
    if (control["after"]["hps"] <= control["before"]["hps"]
            or control["after"]["healingPower"] - control["before"]["healingPower"] != 100):
        raise ValueError(f"Inactive Restoration healing control: {profile}")
    return row


def export(work, swing, native_file):
    plan = load(work / "plan.json.gz")
    selection = load(work / "selection.json")
    proofs = verify_inputs(plan, selection, load(work / "evidence.json.gz"))
    selected = set(selection["jobs"])
    swing_jobs = {j["id"] for j in plan["jobs"] if j["id"] in selected and not j["mob"]
                  and j["profile"] in SWING_PROFILES and j["kind"] != "baseline"}
    native_bytes = native_file.read_bytes()
    if hashlib.sha256(native_bytes.replace(b"\r\n", b"\n")).hexdigest() != plan["nativeSha256"]:
        raise ValueError("Native database differs from the scheduled campaign")
    native = {i["id"]: i for i in json.loads(native_bytes)["items"]}
    # A fully hydrated Forever item may be absent from the bundled native database.
    for item, (record, _) in plan["hydration"].items():
        native.setdefault(int(item), record)
    manifest = load(swing / "manifest.json")
    status = load(swing / "status.json")
    if (status["state"] != "complete" or status["references"] != len(SWING_PROFILES)
            or status["complete"] + status["skipped"] != status["total"]
            or not (status["total"] == manifest["cases"] == len(swing_jobs))):
        raise ValueError("Restoration comparisons are still incomplete")
    protocol = {k: manifest[k] for k in ("release", "assets", "scenario", "duration", "seed")}
    if (hashlib.sha256(encode(protocol)).hexdigest() != SWING_PROTOCOL or manifest["signature"] != UPDATE_SWING
            or manifest["selection"] != selection["signature"]
            or manifest["pilot"] or set(manifest["targets"]) != set(plan["targets"]) or manifest["nativePlan"] != plan["signature"]
            or manifest["nativeRevision"] != UPDATE_REVISION or manifest["iterations"] != plan["iterations"]
            or manifest["planSha256"] != hashlib.sha256(gzip.decompress((work / "plan.json.gz").read_bytes())).hexdigest()
            or set(manifest["profiles"]) != SWING_PROFILES):
        raise ValueError("Unverified Swing Timer trial protocol")

    targets, raid_items = set(plan["targets"]), set(plan["direct"])
    profiles, protocols, coverage = {}, {}, {}
    jobs = defaultdict(list)
    for job in plan["jobs"]:
        if job["id"] in proofs:
            jobs[job["profile"]].append(job)
        if job["id"] in swing_jobs and not (swing / job["profile"] / "items" / f"{job['id']}.json").is_file():
            raise ValueError(f"Missing selected Restoration result {job['id']}")
    for profile, detail in sorted(plan["profiles"].items()):
        role = detail["role"]
        restoration = profile in SWING_PROFILES
        protocols[profile] = "effectiveHps" if restoration else {"dps": "dps", "healer": "grossHps", "tank": "tank"}[role]
        equipment = player(detail["request"])["equipment"]["items"]
        generic = [j for j in jobs[profile] if j["kind"] == "baseline" and not j["mob"]]
        if len(generic) != 1:
            raise ValueError(f"Expected one generic baseline for {profile}")
        baseline = generic[0]
        ref = swing_reference(swing, profile, equipment, plan["iterations"]) if restoration else None
        by_slot = defaultdict(list)
        counts = Counter()
        exclusions = defaultdict(Counter)
        positions = {j["pos"] for j in jobs[profile] if j["item"] in targets and not j["mob"]}
        for job in jobs[profile]:
            if job["kind"] == "baseline":
                continue
            item, pos = job["item"], job["pos"]
            if pos not in positions and item not in targets:
                continue
            if restoration and job["id"] not in swing_jobs:
                if item in targets:
                    exclusions[str(item)]["outside the generic Restoration scenario"] += 1
                continue
            context = single_swap(job, equipment, native, role)
            point = swing_result(job, swing / profile) if restoration else None
            reason = None
            if restoration and point.get("skipped"):
                reason = "Restoration engine declined the substitution: " + point["skipped"]
            elif restoration and point["issues"]:
                reason = ", ".join(point["issues"])
            elif job["mob"]:
                reason = "only measured against the specified creature type"
            elif role == "healer" and pos in (14, 15):
                reason = "healer weapon configurations retain separate throughput and regeneration choices"
            elif context is None:
                reason = "restricted slot, paired weapon, creature, Artisan limit, or compound swap"
            elif restoration and ref.get("issues"):
                reason = "unmodelled reference: " + ", ".join(ref["issues"])
            elif restoration:
                trial = swing_trial(job, swing / profile, ref, native[item], row=point)
                if trial is None:
                    reason = "unmodelled, ineligible or unmatched Restoration substitution"
            else:
                proof = proofs[job["id"]]
                trial = native_trial(plan, job, work, proof, native)
                if trial is None:
                    reason = ", ".join(proof["notes"]) or proof.get("reason") or proof["state"]
            if reason:
                if item in targets:
                    exclusions[str(item)][reason] += 1
                continue
            trial.context = (pos, *context)
            trial.kind = "launch" if item in raid_items else "control"
            by_slot[SLOTS[pos]].append(trial)
            if item in targets:
                counts[item] += 1

        for pos, piece in enumerate(equipment):
            item = piece.get("id")
            slot = SLOTS[pos]
            if not by_slot[slot]:
                continue
            row = native.get(item, {})
            job = {**baseline, "pos": pos, "item": item}
            context = single_swap(job, equipment, native, role)
            if (context is None or row.get("itemEffects") or row.get("setId") or row.get("randomSuffixOptions")
                    or any(t.item == item and t.context == (pos, *context) for t in by_slot[slot])):
                continue
            if restoration:
                if ref.get("issues") or row["name"] in {name for name, _ in unresolved(ref["model"])[0]}:
                    continue
                baseline_trial = Trial(baseline["id"], item, "control", {"hps": ref["samples"]}, (), 0, ())
            else:
                baseline_trial = native_trial(plan, baseline, work, proofs[baseline["id"]], native, as_item=item)
                if baseline_trial is None:
                    continue
            by_slot[slot].append(replace(baseline_trial, context=(pos, *context)))
        slots = {slot: comparisons(trials, targets) for slot, trials in by_slot.items()}
        profiles[profile] = {slot: groups for slot, groups in slots.items() if groups}
        accounted = counts + Counter({int(item): sum(reasons.values()) for item, reasons in exclusions.items()})
        scheduled = Counter(j["item"] for j in jobs[profile] if j["item"] in targets)
        if accounted != scheduled:
            raise ValueError(f"Incomplete substitution coverage for {profile}")
        coverage[profile] = {"acceptedTargets": dict(sorted(counts.items())), "excludedTargets": dict(exclusions)}
    return {"revision": UPDATE_REVISION, "plan": plan["signature"], "selection": selection["signature"],
            "requiredJobs": len(selected), "previouslyCompletedControls": len(selection["extraCompleted"]),
            "reviewedNativeJobs": len(proofs), "restorationJobs": len(swing_jobs), "iterations": plan["iterations"],
            "engineSha256": plan["engineSha256"], "nativeSha256": plan["nativeSha256"],
            "swingManifest": manifest["signature"], "swingProtocol": SWING_PROTOCOL, "targets": sorted(targets),
            "unmatchedTargets": plan["unmatchedTargets"], "protocols": protocols,
            "differenceFormat": "winner minus loser, simultaneous 95% CI half-width within the matched outfit",
            "coverage": coverage, "profiles": profiles}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--review", action="store_true", help="Review exactly the signed selection and archived controls")
    parser.add_argument("--native-db", type=Path)
    parser.add_argument("--swing", type=Path)
    parser.add_argument("--out", type=Path, default=DIRECTORY / UPDATE_FILENAME)
    args = parser.parse_args()
    if args.review:
        review_selection(args.work)
        return
    if not args.native_db or not args.swing:
        parser.error("--native-db and --swing are required for export")
    data = export(args.work, args.swing, args.native_db)
    with tempfile.NamedTemporaryFile(dir=args.out.parent, mode="w", encoding="utf-8", newline="\n", delete=False) as out:
        tmp = Path(out.name)
        json.dump(data, out, indent=1, ensure_ascii=False, allow_nan=False)
        out.write("\n")
    tmp.replace(args.out)


if __name__ == "__main__":
    main()
