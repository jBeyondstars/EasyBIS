"""Audit the fixed-outfit trials and certify only a full, actually measured outfit."""
import argparse
from collections import defaultdict
from functools import lru_cache
import math
from operator import itemgetter
from pathlib import Path
from statistics import NormalDist, fmean, stdev

import fdb
import raid_dps_focus as focus
from raid_sim_profiles import gear_problem


batch = focus.batch
BONFERRONI_ALPHA = .01
EXTRA_SEED = 19841227
EXTRA_ITERATIONS = 6000
MAX_EXTRA_CASES = 90
MODEL_AUDIT = {
    # 1249110 is registered with NewSimpleStatActive and onUseStatBuff uses the encounter's area multiplier.
    249469: (1249110,),
    # Only the ally heal in 1315849 is absent; the caster heal is registered and neither heals as damage.
    280065: (1315849,),
}
TIER_SETS = {row["set"] for row in focus.raid_tier_quests.read()["rewards"].values()}


def paired(a, b, critical):
    differences = [x - y for x, y in zip(a, b, strict=True)]
    delta = fmean(differences)
    se = stdev(differences) / math.sqrt(len(differences))
    return {"delta": delta, "pairedSE": se, "lower": delta - critical * se}


def activation(unit, number, spells):
    owned = set(spells)
    return sum(t.get("casts", 0) for a in unit["actions"]
               if a["id"].get("itemId") == number or a["id"].get("spellId") in owned for t in a["targets"])


class Proof:
    def __init__(self, work, parent):
        self.work = work
        self.parent = parent
        self.plan = batch.read(work / "plan.json.gz")
        if (focus.sha({k: v for k, v in self.plan.items() if k != "signature"}) != self.plan["signature"]
                or self.plan["parent"] != parent["signature"] or self.plan["iterations"] not in (focus.ITERATIONS, EXTRA_ITERATIONS)
                or self.plan["model"] != batch.digest(Path(focus.correction.__file__))):
            raise ValueError(f"Unverified plan {work}")
        self.checked = set()
        self.hashes = {}

    @lru_cache(maxsize=180)
    def trial(self, key):
        case = self.plan["cases"][key]
        if focus.sha(case) != key:
            raise ValueError("Invalid case digest")
        path = self.work / "results" / (key + ".json.gz")
        row = batch.read(path)
        n = self.plan["iterations"]
        req = focus.make_request(self.parent, case["profile"], case["gear"], case["condition"], n, self.plan.get("seed"),
                                 bool(self.plan.get("warriorRotation")))
        if row["plan"] != self.plan["signature"] or row["request"] != focus.sha(req):
            raise ValueError(f"Result does not match the final request: {key}")
        self.checked.add(key)
        self.hashes[key] = row["request"]
        if row["state"] == "unavailable":
            return None, {}, row["reason"]
        if row["state"] != "measured":
            raise ValueError(f"Unexpected result state for {key}")
        samples = batch.check_result(row["native"], self.parent["profiles"][case["profile"]], n)["dps"]
        if not math.isclose(fmean(samples), row["mean"], abs_tol=1e-8):
            raise ValueError(f"Corrupt DPS summary: {key}")
        unit = row["native"]["raidMetrics"]["parties"][0]["players"][0]
        uses = {str(i): activation(unit, i, effects) for i, effects in MODEL_AUDIT.items()
                if i in focus.ids(case["gear"])}
        return samples, uses, None


def audit_issues(issues, native):
    kept = {}
    for item, messages in issues.items():
        number = int(item)
        buffs = tuple(e["buffId"] for e in native[number].get("itemEffects", ()))
        if number in MODEL_AUDIT and buffs == MODEL_AUDIT[number]:
            continue
        kept[item] = messages
    return kept


def decide_group(proof, g, critical, native, extra=None):
    trials = []
    added = {}
    summary = dict(profile=g["profile"], slot=g["slot"], condition=g["condition"], positions=g["positions"],
                   targets=g["targets"], rows=[], issues=audit_issues(g["issues"], native),
                   sharedIssues=audit_issues(g["sharedIssues"], native))
    for row in g["rows"]:
        samples, uses, error = proof.trial(row["case"])
        if error:
            summary["rows"].append({**row, "error": error})
        else:
            trials.append((row, samples, fmean(samples)))
            summary["rows"].append({**row, "mean": trials[-1][2], "uses": uses})
            if extra and row["case"] in extra.plan["cases"]:
                extra_samples, _, err = extra.trial(row["case"])
                if err:
                    summary["rows"][-1]["extraError"] = err
                else:
                    added[row["case"]] = extra_samples
                    summary["rows"][-1]["extraMean"] = fmean(extra_samples)
    if len(trials) != len(g["rows"]):
        summary["status"] = "unavailable"
        return summary
    # An unpaired difference of means from two different seeds is never used to order gear.
    lead, values, _ = max(trials, key=itemgetter(2))
    if lead["case"] in added:
        lead, values, _ = max((t for t in trials if t[0]["case"] in added),
                              key=lambda t: fmean(t[1] + added[t[0]["case"]]))
    nonequivalent = [(r, s) for r, s, _ in trials if r["case"] != lead["case"]
                     and not (g["slot"] == "trinket" and sorted(r["items"]) == sorted(lead["items"]))]
    contrasts = []
    for r, samples in nonequivalent:
        paired_extra = lead["case"] in added and r["case"] in added
        a = values + added[lead["case"]] if paired_extra else values
        b = samples + added[r["case"]] if paired_extra else samples
        contrasts.append({**paired(a, b, critical), "items": r["items"], "iterations": len(a)})
    summary.update(winner=lead["items"], winningCase=lead["case"], comparisons=contrasts, critical=critical)
    if any(native.get(i, {}).get("setId") in TIER_SETS for i in lead["items"]):
        # A pre-existing crafted homonym can carry the real T1 set in the native DB.
        summary["status"] = "tierControlOnly"
    elif summary["issues"] or summary["sharedIssues"]:
        summary["status"] = "incompleteModel"
    elif not contrasts or any(c["lower"] <= 0 for c in contrasts):
        summary["status"] = "undecided"
    else:
        summary["status"] = "significant"
    return summary


def audit(proof, native, extra=None):
    cohorts = defaultdict(list)
    for g in proof.plan["groups"]:
        cohorts[g["profile"], g["slot"]].append(g)
    reviewed = defaultdict(dict)
    for (profile, slot), cohort in cohorts.items():
        pairs = sum(len(g["rows"]) * (len(g["rows"]) - 1) // 2 for g in cohort)
        # Two pre-specified possible looks (2,000 or 8,000 replicates), two tails, all candidate pairs.
        critical = NormalDist().inv_cdf(1 - BONFERRONI_ALPHA / (4 * max(pairs, 1)))
        checks = [decide_group(proof, g, critical, native, extra) for g in cohort]
        reviewed[profile][slot] = checks
    if proof.checked != set(proof.plan["cases"]):
        raise ValueError("Unreviewed case in manifest")
    return reviewed


def extra_plan(work, proof, reviewed):
    eligible = []
    for profile, slots in reviewed.items():
        for slot, checks in slots.items():
            resolved = {tuple(g["winner"]) for g in checks if g["status"] == "significant"}
            priority = slot == "ranged" and profile.startswith("WARRIOR-2-")
            if not priority and (len(resolved) > 1 or any(g["status"] in ("incompleteModel", "unavailable") for g in checks)):
                continue
            for g in checks:
                if g["status"] != "undecided":
                    continue
                rivals = [r for r in g["comparisons"] if r["lower"] <= 0]
                if (not rivals or any(r["delta"] == r["pairedSE"] == 0 for r in rivals)
                        or max(r["delta"] for r in rivals) < .02):
                    continue
                choices = {tuple(g["winner"]), *(tuple(r["items"]) for r in rivals)}
                selected = [r for r in g["rows"] if tuple(r["items"]) in choices]
                eligible.append((not priority, -max(r["delta"] / r["pairedSE"] for r in rivals if r["pairedSE"]),
                                 profile, slot, g, selected))
    old = proof.plan
    cases, groups = {}, []
    for _, _, _, _, group, selected in sorted(eligible, key=lambda row: row[:4]):
        if len(set(cases) | {r["case"] for r in selected}) > MAX_EXTRA_CASES:
            continue
        for r in selected:
            cases[r["case"]] = old["cases"][r["case"]]
        groups.append(dict(profile=group["profile"], slot=group["slot"], condition=group["condition"],
                           rows=[{"items":r["items"], "case":r["case"]} for r in selected]))
    new = {**old, "groups": groups, "cases": cases, "reuse": {}, "prior": old["signature"],
           "seed": EXTRA_SEED, "iterations": EXTRA_ITERATIONS}
    new.pop("signature")
    new["signature"] = focus.sha(new)
    path = work / "extra/plan.json.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and batch.read(path)["signature"] != new["signature"]:
        raise ValueError("Existing additional-sample plan differs")
    batch.save(path, new)
    return new


def winners(cohort):
    """Unconditional UI tags require agreement on the genuine pair in every tested scenario."""
    if not cohort or any(g["status"] != "significant" for g in cohort):
        return None
    first = cohort[0]["winner"]
    if any(g["winner"] != first for g in cohort):
        return None
    return first


def combine(proof, reviewed):
    db = fdb.load(batch.BUILD / "cache/ForeverDB")
    combined = {}
    for profile, slots in reviewed.items():
        valid = {slot: rows for slot, rows in slots.items() if winners(rows)}
        if not valid:
            continue
        base = proof.plan["profiles"][profile]
        gear = list(base)
        for rows in valid.values():
            trial = proof.plan["cases"][rows[0]["winningCase"]]["gear"]
            for pos in rows[0]["positions"]:
                gear[pos] = trial[pos]
        if gear_problem(gear, db, profile[-1]):
            continue
        combined[profile] = gear
    return combined


def confirm_plan(work, proof, reviewed, combined):
    old = proof.plan
    groups, cases = [], {}
    for g in old["groups"]:
        profile, slot = g["profile"], g["slot"]
        if profile not in combined or not winners(reviewed[profile][slot]):
            continue
        gear = combined[profile]
        if all(old["profiles"][profile][pos] == piece for pos, piece in enumerate(gear) if pos not in g["positions"]):
            continue  # The entire comparison has already run on the combined outfit.
        rows = []
        for r in g["rows"]:
            trial = list(gear)
            for pos in g["positions"]:
                trial[pos] = old["cases"][r["case"]]["gear"][pos]
            case = dict(profile=profile, gear=trial, condition=g["condition"])
            key = focus.sha(case)
            cases[key] = case
            rows.append({**r, "case": key})
        groups.append({**g, "rows": rows})
    new = {**old, "groups": groups, "cases": cases, "profiles": combined, "reuse": {},
           "prior": old["signature"], "reuseFocus": sorted(set(cases) & old["cases"].keys())}
    new.pop("signature")
    new["signature"] = focus.sha(new)
    path = work / "confirmation/plan.json.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and batch.read(path)["signature"] != new["signature"]:
        raise ValueError("Different confirmation plan already exists")
    batch.save(path, new)
    return new


def standalone(proof, profile, slots):
    """A fallback must itself be a measured outfit, including every companion."""
    reference = proof.plan["profiles"][profile]
    ranked = []
    unchanged = []
    for slot, group in slots.items():
        if not winners(group):
            continue
        neutral = next(g for g in group if g["condition"][0] == "generic")
        positions = neutral["positions"]
        case = proof.plan["cases"][neutral["winningCase"]]
        if case["gear"] == reference:
            unchanged.extend(positions)
            continue
        before = [reference[p].get("id", 0) for p in positions]
        comparison = next((r for r in neutral["comparisons"] if r["items"] == before), None)
        if comparison:
            ranked.append((comparison["lower"], positions, case["gear"]))
    if ranked:
        _, positions, gear = max(ranked, key=itemgetter(0))
        return positions, gear
    return sorted(set(unchanged)), reference


def portable(work, proof, reviewed, combined, confirmed):
    outfits = []
    pending = []
    for profile, slots in reviewed.items():
        if not proof.plan.get("warriorRotation") and profile.startswith(("WARRIOR-1-", "WARRIOR-2-")):
            continue  # These historical profiles have no damage from Mortal Strike or Bloodthirst.
        gear = combined.get(profile)
        valid = {slot for slot, trials in slots.items() if winners(trials)}
        if not gear or any(winners(rows) != winners(slots[slot])
                           for slot, rows in confirmed.get(profile, {}).items()):
            positions, gear = standalone(proof, profile, slots)
        else:
            positions = sorted({p for slot in valid for p in slots[slot][0]["positions"]})
        if positions:
            reference = proof.plan["profiles"][profile]
            # Empty off-hands are structural information, never an item to tag in the interface.
            positions = [pos for pos in positions if gear[pos].get("id")]
            if positions:
                row = dict(profile=profile, reference=focus.ids(reference), winner=focus.ids(gear), positions=positions)
                for key, pieces in (("referenceSuffixes", reference), ("winnerSuffixes", gear)):
                    suffixes = [piece.get("randomSuffix", 0) for piece in pieces]
                    if any(suffixes):
                        row[key] = suffixes
                if profile.startswith("WARRIOR-1-") and 2 in positions:
                    pending.append({**row, "tierCompetitor":280903})
                    if reference[2] == gear[2]:
                        row["positions"] = [p for p in positions if p != 2]
                    else:
                        # The combined measurement changed the shoulders. Keep another directly tested
                        # outfit on the original shoulders while the T1 comparison is pending.
                        other = {s:g for s,g in slots.items() if s != "shoulder"}
                        kept, fallback = standalone(proof, profile, other)
                        row.update(winner=focus.ids(fallback), positions=kept)
                    if not row["positions"]:
                        continue
                outfits.append(row)
    def decisions(review):
        table = {}
        for profile, slots in review.items():
            table[profile] = {}
            for slot, checks in slots.items():
                compact = []
                for g in checks:
                    row = dict(condition=g["condition"], winner=g.get("winner"), status=g["status"],
                               winningCase=g.get("winningCase"), critical=g["critical"] if "critical" in g else None,
                               tested=[{"items":r["items"],"case":r["case"],"mean":r.get("mean"),
                                        **({"extraMean":r["extraMean"]} if "extraMean" in r else {}),
                                        **({"useCasts":r["uses"]} if r.get("uses") else {})} for r in g["rows"]],
                               rivals=g.get("comparisons", []))
                    if g["issues"]:
                        row["issues"] = g["issues"]
                    if g["sharedIssues"]:
                        row["sharedIssues"] = g["sharedIssues"]
                    compact.append(row)
                table[profile][slot] = compact
        return table

    report = dict(revision=proof.plan["revision"], plan=proof.plan["signature"], parent=proof.plan["parent"],
                  engine=proof.plan["engine"], native=proof.plan["native"], iterations=focus.ITERATIONS,
                  seed=batch.SEED, threshold=BONFERRONI_ALPHA, display=proof.plan["display"],
                  assumptions="180 s stationary single boss, displayed Phase 1 enchants, ranked non-T1 alternatives; "
                              "trinket order tested. No untested global optimum or AoE claim.",
                  outfits=outfits, tierPending=pending,
                  counts=dict(cases=len(proof.plan["cases"]), cohorts=len(proof.plan["groups"])),
                  requests=proof.hashes, decisions=decisions(reviewed), verifiedCombinations=decisions(confirmed))
    feet_file = work / "feral-feet/review.json"
    if feet_file.is_file():
        feet = batch.read(feet_file)
        if feet["parent"] != proof.plan["signature"] or feet["revision"] != proof.plan["revision"]:
            raise ValueError("Mismatched Feral footwear proof")
        for profile, summary in feet["profiles"].items():
            if summary["winner"] != 278930 or any(row["profile"] == profile for row in outfits):
                continue
            ref = focus.ids(proof.plan["profiles"][profile])
            if summary["reference"] != ref or ref[9] != summary["winner"]:
                raise ValueError("Footwear proof was measured in a different outfit")
            pending.append(dict(profile=profile, reference=ref, winner=ref, positions=[9], tierCompetitor=280996))
        report["feralFootwear"] = feet
    report["invalidProfiles"] = {p:"Primary strike inactive; requires verified rotation"
                                 for p in reviewed if not proof.plan.get("warriorRotation") and
                                 p.startswith(("WARRIOR-1-", "WARRIOR-2-"))}
    if proof.plan.get("warriorRotation"):
        report["warriorRotation"] = proof.plan["warriorRotation"]
    batch.save(work / "review.json.gz", {"initial": reviewed, "confirmation": confirmed})
    return report


def verify_activity(work, report):
    import raid_dps_focus_activity as activity
    expected = {}
    for stage in (".", "extra", "confirmation"):
        path = work / stage / "plan.json.gz"
        if path.is_file():
            expected[stage] = batch.read(path)["signature"]
    path = work / "activity.json.gz"
    audited = batch.read(path) if path.is_file() else {}
    if "nonTargeted" not in audited or any(audited.get(stage, {}).get("plan") != signature
                                            for stage, signature in expected.items()):
        audited = activity.run(work)
    invalid = {profile for stage in expected for profile, summary in audited[stage]["summary"].items()
               if summary["failures"]}
    report["outfits"] = [row for row in report["outfits"] if row["profile"] not in invalid]
    for p in invalid:
        report["invalidProfiles"].setdefault(p, "Required damage actions or permanent pet inactive")
    report["activity"] = {stage: audited[stage]["summary"] for stage in expected}
    report["activityControls"] = audited["nonTargeted"]


def merge_warriors(report, correction, signature):
    if (correction["plan"] != signature or correction.get("warriorRotation") !=
            batch.digest(Path(focus.warrior_rotation.__file__)) or correction["revision"] != report["revision"]
            or correction["parent"] != report["parent"] or correction["engine"] != report["engine"]
            or correction.get("invalidProfiles") or not correction.get("activity")):
        raise ValueError("Unverified Warrior correction")
    profiles = set(correction["activity"]["."])
    if profiles != {f"WARRIOR-{index}-{side}" for side in ("a","h") for index in (1,2)}:
        raise ValueError("The four corrected Warrior profiles were not covered")
    if any(row["profile"] not in profiles for row in correction["outfits"]):
        raise ValueError("Unexpected profile in Warrior correction")
    report["outfits"] = [row for row in report["outfits"] if row["profile"] not in profiles] + correction["outfits"]
    report["tierPending"] = [row for row in report["tierPending"] if row["profile"] not in profiles] + correction["tierPending"]
    report["archivedInactiveProfiles"] = {p:report["invalidProfiles"].pop(p) for p in profiles if p in report["invalidProfiles"]}
    report["warriorCorrection"] = {k:v for k,v in correction.items() if k != "outfits"}
    report["counts"]["outfits"] = len(report["outfits"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=focus.WORK)
    parser.add_argument("--output", type=Path, default=focus.RESULT)
    parser.add_argument("--workers", type=int, default=12)
    args = parser.parse_args()
    with batch.locked(args.work):
        parent = focus.update.load_plan(focus.update.WORK)
        native = {i["id"]:i for i in batch.read(focus.update.ENGINE / "db.json")["items"]}
        proof = Proof(args.work, parent)
        reviewed = audit(proof, native)
        extra = extra_plan(args.work, proof, reviewed)
        print(f"Independent seed: {len(extra['cases'])} finalist cases, {EXTRA_ITERATIONS} additional replicates", flush=True)
        if extra["cases"]:
            folder = args.work / "extra"
            with batch.locked(folder):
                focus.run(folder, args.workers)
            extra_proof = Proof(folder, parent)
            reviewed = audit(proof, native, extra_proof)
            if extra_proof.checked != set(extra["cases"]):
                raise ValueError("Unreviewed additional measurements")
        combined = combine(proof, reviewed)
        second = confirm_plan(args.work, proof, reviewed, combined)
        print(f"Confirmation: {len(second['cases'])} cases, {len(second['reuseFocus'])} already measured", flush=True)
        confirmed = {}
        if second["cases"]:
            folder = args.work / "confirmation"
            with batch.locked(folder):
                focus.run(folder, args.workers)
            final_proof = Proof(folder, parent)
            confirmed = audit(final_proof, native)
        report = portable(args.work, proof, reviewed, combined, confirmed)
        report["confirmation"] = second["signature"]
        report["extension"] = dict(plan=extra["signature"], seed=EXTRA_SEED, iterations=EXTRA_ITERATIONS)
        if extra["cases"]:
            report["extension"]["requests"] = extra_proof.hashes
        if second["cases"]:
            report["confirmationRequests"] = final_proof.hashes
        report["counts"].update(extraCases=len(extra["cases"]), confirmationCases=len(second["cases"]), reused=len(second["reuseFocus"]),
                                outfits=len(report["outfits"]))
        verify_activity(args.work, report)
        report["counts"]["outfits"] = len(report["outfits"])
        if not proof.plan.get("warriorRotation") and (args.work / "warrior/export.json").is_file():
            corrected = batch.read(args.work / "warrior/export.json")
            merge_warriors(report, corrected, batch.read(args.work / "warrior/plan.json.gz")["signature"])
        batch.save(args.output, report)
        print(report["counts"], flush=True)


if __name__ == "__main__":
    main()
