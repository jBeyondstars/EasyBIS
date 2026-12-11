"""Resolve the remaining fully modelled DPS rings and cloak on the final phase-one outfits."""

from collections import Counter
from copy import deepcopy
from itertools import product
from math import isclose, isfinite
from pathlib import Path
from statistics import fmean

import raid_dps_focus as focus
import raid_dps_focus_review as previous
import raid_dps_joint as joint
import raid_dps_tier as tier
import raid_dps_tier_finalists as armor
from raid_sim_profiles import gear_problem


WORK = focus.batch.BUILD / "cache/raid-dps-close-20261211"
EXPORT = focus.batch.BUILD / "corrections/raid_dps_close.json"
AGGREGATE = EXPORT.with_name("raid_dps_outfits.json")
FINALISTS = EXPORT.with_name("raid_dps_tier_finalists.json")
PROFILES = {f"{spec}-{side}" for side in "ah" for spec in ("HUNTER-1", "ROGUE-2", "ROGUE-3", "SHAMAN-1")}


def source_plan(folder):
    p = focus.batch.read(folder / "plan.json.gz")
    if tier.digest({k: v for k, v in p.items() if k != "signature"}) != p["signature"]:
        raise ValueError(f"Unverified plan {folder}")
    return p


def final_reference(name, initial, routes, finalists):
    base = deepcopy(initial)
    stamps = set()
    seen = set()
    while True:
        current = tier.variants(base)
        if current in seen:
            break
        seen.add(current)
        links = [
            r
            for r in routes
            if r["profile"] == name
            and tuple(zip(r["reference"], r.get("referenceSuffixes", [0] * 17), strict=True)) == current
        ]
        if not links:
            break
        if len(links) != 1:
            raise ValueError("Multiple transitions on the same outfit")
        route = links[0]
        after = tuple(zip(route["winner"], route.get("winnerSuffixes", [0] * 17), strict=True))
        if after == current:
            stamps.update(route["positions"])
            break
        if name not in finalists["sources"]["live"]["profiles"]:
            raise ValueError(f"No native gear with signed enchants for {name}")
        source = finalists["sources"]["live"]["profiles"][name]
        if name.startswith("SHAMAN-1-"):
            gear = deepcopy(initial)
            gear[0]["id"] = 280963
            if source["singleSwapChecks"]["0"]["case"] != joint.signature(gear):
                raise ValueError("Unverified single-helm substitution")
        else:
            [key] = source["groups"]["0"]["survivors"]
            gear = source["gear"][key]
        if tier.variants(gear) != after:
            raise ValueError("Native signed gear does not match the final UI")
        base = deepcopy(gear)
        stamps = set(route["positions"])
    return base, sorted(stamps)


def make_plan(parent, initial, aggregate, finalists, focus_export, aggregate_digest=None):
    db = tier.fdb.load(focus.batch.BUILD / "cache/ForeverDB")
    native = {i["id"]: i for i in focus.batch.read(Path(parent["engine"]).parent / "db.json")["items"]}
    groups = []
    for name in sorted(PROFILES):
        source = initial["profiles"][name]
        gear, stamps = final_reference(name, source, aggregate["outfits"], finalists)
        for slot in ["finger", "back"] if name == "HUNTER-1-h" else ["finger"]:
            rows = focus_export["decisions"][name][slot]
            if not any(r["status"] == "undecided" for r in rows) or any(
                r.get("issues") or r.get("sharedIssues") for r in rows
            ):
                raise ValueError(f"Expected a fully-modelled narrow focus comparison: {name} {slot}")
            original = [g for g in initial["groups"] if g["profile"] == name and g["slot"] == slot]
            controls = next(r for r in original if r["condition"] == ["generic", 0])
            positions = controls["positions"]
            trials = {}
            for rival in controls["rows"]:
                trial = joint.transplant(gear, initial["cases"][rival["case"]]["gear"], positions)
                if gear_problem(trial, db, name[-1]):
                    raise ValueError(f"Illegal combination {name} {rival}")
                issues = tier.issue_index(parent, native, {p["id"] for p in trial if p})
                if previous.audit_issues(issues, native):
                    raise ValueError(f"Unverified effects in final outfit: {name} {issues}")
                trials[joint.signature(trial)] = trial
            if joint.signature(gear) not in trials:
                raise ValueError(f"Current outfit omitted for {name} {slot}")
            condition_axes = {tuple(r["condition"]) for r in original}
            mobs = {0} | {v for k, v in condition_axes if k == "mob"}
            areas = {0} | {v for k, v in condition_axes if k == "area"}
            # The Combat four-piece and the rogue's equipped weapon gain AP against Humanoids.
            if name.startswith("ROGUE"):
                mobs.add(6)
            if name.startswith("SHAMAN"):
                mobs.add(1)  # fixed Tangleclaw in the final Elemental outfit
            if name == "HUNTER-1-h":
                areas.add(7)  # cloak and rings must also be compared together in Haunted terrain
            groups.append(
                dict(
                    profile=name,
                    slot=slot,
                    reference=gear,
                    positions=positions,
                    priorMarks=stamps,
                    trials=trials,
                    scenarios=list(product(sorted(mobs), sorted(areas), [0])),
                )
            )
    out = dict(
        revision=parent["revision"],
        parent=parent["signature"],
        focus=initial["signature"],
        engine=parent["engineSha256"],
        aggregate=aggregate_digest or tier.digest(aggregate),
        finalists=tier.digest(finalists),
        looks=joint.LOOKS,
        groups=groups,
    )
    out["signature"] = tier.digest(out)
    return out


class Bench(joint.Bench):
    def __init__(self, parent, workers):
        self.parent, self.workers, self.cache, self.origins, self.lookup = parent, workers, {}, Counter(), {}
        for folder in (focus.WORK, focus.WORK / "extra", focus.WORK / "confirmation"):
            p = source_plan(folder)
            if p["parent"] != parent["signature"] or p["engine"] != parent["engineSha256"]:
                raise ValueError("Invalid shared trial engine")
            for key, case in p["cases"].items():
                if case["profile"] not in PROFILES:
                    continue
                req = focus.make_request(
                    parent, case["profile"], case["gear"], case["condition"], p["iterations"], p.get("seed")
                )
                self.lookup[tier.digest(req)] = (folder / "results" / (key + ".json.gz"), p["signature"])

    def point(self, args):
        key, (name, req) = args
        n = req["simOptions"]["iterations"]
        row = None
        for folder in (WORK / "samples", tier.WORK / "live/samples", tier.WORK / "challengers/samples"):
            path = folder / (key + ".json.gz")
            if path.is_file():
                row = focus.batch.read(path)
                origin = (
                    "campaign"
                    if folder == WORK / "samples"
                    else folder.relative_to(focus.batch.BUILD / "cache").as_posix()
                )
                break
        if row is None and key in self.lookup:
            path, sig = self.lookup[key]
            old = focus.batch.read(path)
            if old["plan"] != sig or old["request"] != key or old["state"] != "measured":
                raise ValueError(f"Unverified earlier measurement {key}")
            values = focus.batch.check_result(old["native"], self.parent["profiles"][name], n)["dps"]
            row = dict(requestSha256=key, iterations=n, samples=values, mean=fmean(values))
            origin = "focus"
        if row is None:
            row = tier.simulate(req, self.parent, name, WORK)
            focus.batch.save(WORK / "samples" / (key + ".json.gz"), row)
            origin = "campaign"
        if (
            row["requestSha256"] != key
            or row["iterations"] != n
            or len(row["samples"]) != n
            or not all(map(isfinite, row["samples"]))
            or not isclose(row["mean"], fmean(row["samples"]), rel_tol=1e-10)
        ):
            raise ValueError(f"Invalid DPS checkpoint {key}")
        return key, (row["samples"], origin)


def agreed(rows):
    keys = {r["winner"] for r in rows}
    return next(iter(keys)) if len(keys) == 1 and all(r["resolved"] for r in rows) else None


def incumbent_rings(config, contexts, bench, worn=None):
    """Keep an individual ring only if the worn pair is competitive and beats every pair without it."""
    expected = {tuple(s) for s in config["scenarios"]}
    if len(contexts) != len(expected) or {tuple(row["scenario"]) for row in contexts} != expected:
        raise ValueError("Incomplete environmental coverage for a single ring")
    worn = config["reference"] if worn is None else worn
    key = joint.signature(worn)
    findings = {p: [] for p in config["positions"]}
    for context in contexts:
        measured = context["requests"]
        differences = {}
        for rival, trial in config["trials"].items():
            if rival == key:
                continue
            blocks = sorted(measured[key].keys() & measured[rival].keys(), key=int)
            if not blocks:
                raise ValueError("No paired observations for the displayed rings")
            ref = [x for block in blocks for x in bench.cache[measured[key][block]]]
            alt = [x for block in blocks for x in bench.cache[measured[rival][block]]]
            diff = previous.paired(ref, alt, context["critical"])
            differences[rival] = {**diff, "n": len(ref), "items": [trial[p]["id"] for p in config["positions"]]}
        if any(d["delta"] + context["critical"] * d["pairedSE"] < 0 for d in differences.values()):
            return [], {"status": "incumbentPairLost"}
        for pos in config["positions"]:
            without = [v for v in differences.values() if worn[pos]["id"] not in v["items"]]
            if not without:
                raise ValueError("No pair competes with the individual worn ring")
            findings[pos].append(
                dict(scenario=context["scenario"], weakest=min(without, key=lambda v: v["lower"]))
            )
    validated = [p for p, rows in findings.items() if rows and all(v["weakest"]["lower"] > 0 for v in rows)]
    return validated, {"status": "checked", "comparisons": findings}


def single_ring_swap(config, contexts, bench):
    base = config["reference"]
    worn = {base[i]["id"] for i in config["positions"]}
    qualified = []
    for key, gear in config["trials"].items():
        ring_ids = {gear[i]["id"] for i in config["positions"]}
        added = ring_ids - worn
        if len(added) != 1 or len(worn - ring_ids) != 1:
            continue
        changed = [p for p in config["positions"] if base[p] != gear[p]]
        pos = next(i for i in config["positions"] if gear[i]["id"] in added)
        proven, checks = incumbent_rings(config, contexts, bench, gear)
        if pos in proven:
            qualified.append((len(changed), gear, pos, checks))
    # Prefer keeping the incumbent partner in its already displayed slot, but only
    # use a permutation that was actually worn. Equal displacement is inconclusive.
    if not qualified:
        return None
    shortest = min(q[0] for q in qualified)
    preferred = [q[1:] for q in qualified if q[0] == shortest]
    return preferred[0] if len(preferred) == 1 else None


def checked_routes(plan, initial, archived):
    path = WORK / "input-routes.json"
    if path.is_file():
        routes = focus.batch.read(path)
    elif archived and archived.get("plan") == plan["signature"] and "inputRoutes" in archived:
        routes = archived["inputRoutes"]
        if tier.digest(routes) != archived["aggregateRoutes"]:
            raise ValueError("Invalid frozen aggregate routes")
    else:
        routes = focus.batch.read(AGGREGATE)["outfits"]
    finalists = focus.batch.read(FINALISTS)
    if tier.digest(finalists) != plan["finalists"]:
        raise ValueError("The signed armor finalist evidence changed")
    for group in plan["groups"]:
        name = group["profile"]
        gear, marks = final_reference(name, initial["profiles"][name], routes, finalists)
        if gear != group["reference"] or marks != group["priorMarks"]:
            raise ValueError(f"{name}: aggregate reference or certified positions changed")
    if not path.is_file():
        focus.batch.save(path, routes)
    return routes


def recheck_tier(name, gear, prior, scenes, bench):
    """Run the closest previous armor contests first, then all covered controls if they pass."""
    _, plan, audit, earlier = armor.load_source("live")
    rec = plan["profiles"][name]
    original = armor.tested_gears(rec, audit["profiles"][name], earlier["profiles"][name])
    all_controls = {}
    for old in original.values():
        trial = joint.transplant(gear, old, tier.POSITIONS)
        all_controls[joint.signature(trial)] = trial
    if name.startswith("SHAMAN"):
        # The prior certification was only a helm swap with the other armor fixed.
        all_controls = {
            k: v for k, v in all_controls.items() if all(v[i] == gear[i] for i in tier.POSITIONS if i != 0)
        }
    goal = joint.signature(gear)
    if goal not in all_controls or any(not any(v[i] != gear[i] for v in all_controls.values()) for i in prior):
        return {"status": "incompleteArmorControls"}
    evidence = focus.batch.read(FINALISTS)["sources"]["live"]["profiles"][name]
    near = {goal: gear}
    for old in evidence["gear"].values():
        trial = joint.transplant(gear, old, tier.POSITIONS)
        if joint.signature(trial) in all_controls:
            near[joint.signature(trial)] = trial
    result = {"priorMarks": prior, "trials": {k: focus.ids(v) for k, v in all_controls.items()}}
    # Water can strengthen Stillwater Striders when the armor is changed. Evaluate
    # both the native +1% effect and the tooltip rating sensitivity.
    wet = [0, 14, 15] if any(v[9].get("id") == 278930 for v in all_controls.values()) else [0]
    scenarios = sorted({(m, a, w) for m, a, _ in scenes for w in wet})
    for stage, controls in (("closest", near), ("all", all_controls)):
        if len(controls) < 2:
            continue
        rows = joint.compare(name, controls, scenarios, bench)
        result[stage] = rows
        if agreed(rows) != goal:
            result["status"] = "lostOrUnresolvedArmorControl"
            return result
    result["status"] = "confirmed"
    return result


def recheck_hunter(name, proposed, positions, bench):
    source = source_plan(focus.WORK)
    results = {}
    for slot in sorted({focus.SLOTS[i] for i in positions}):
        source_groups = [g for g in source["groups"] if g["profile"] == name and g["slot"] == slot]
        base = next((g for g in source_groups if g["condition"] == ["generic", 0]), None)
        if not base:
            return {"status": "missingHunterControls", "slot": slot}
        trials = {}
        for rival in base["rows"]:
            gear = joint.transplant(proposed, source["cases"][rival["case"]]["gear"], base["positions"])
            trials[joint.signature(gear)] = gear
        if joint.signature(proposed) not in trials:
            return {"status": "missingProposedOutfit", "slot": slot}
        contexts = {(0, 0, 0), (0, 7, 0)}
        for group in source_groups:
            kind, value = group["condition"]
            if kind == "mob":
                contexts.update({(value, 0, 0), (value, 7, 0)})
            elif kind == "area":
                contexts.add((0, value, 0))
            elif kind != "generic":
                return {"status": "uncoveredHunterCondition", "slot": slot, "condition": group["condition"]}
        rows = joint.compare(name, trials, sorted(contexts), bench)
        results[slot] = rows
        if agreed(rows) != joint.signature(proposed):
            return {"status": "lostOrUnresolvedHunterControl", "checks": results}
    return {"status": "confirmed", "checks": results}


def release(groups, plan, bench):
    metadata = {(g["profile"], g["slot"]): g for g in plan["groups"]}
    outfits = []
    for name, pieces in groups.items():
        stable = set()
        for slot, row in pieces.items():
            if row["winner"] is not None and row["winner"] == row["reference"]:
                stable.update(metadata[name, slot]["positions"])
            elif slot == "finger" and row["winner"] is None:
                positions, checks = incumbent_rings(metadata[name, slot], row["contexts"], bench)
                stable.update(positions)
                row["incumbentChecks"] = checks
                row["individualPositions"] = positions
                row["portable"] = bool(positions)
                if not positions:
                    replacement = single_ring_swap(metadata[name, slot], row["contexts"], bench)
                    if replacement:
                        gear, pos, checks = replacement
                        row["conditionalSingleWinner"] = gear
                        row["singlePosition"] = pos
                        row["singleVerification"] = checks
        changed = [
            (slot, row)
            for slot, row in pieces.items()
            if (row["winner"] and row["winner"] != row["reference"]) or row.get("conditionalSingleWinner")
        ]
        base = next(iter(pieces.values()))["reference"]
        marks = next(iter(pieces.values()))["priorMarks"]
        if changed and name.startswith("HUNTER"):
            proposed = deepcopy(base)
            certify = set(marks) | stable
            for slot, row in changed:
                positions = (
                    [row["singlePosition"]] if "singlePosition" in row else metadata[name, slot]["positions"]
                )
                proposed = joint.transplant(
                    proposed, row["winner"] or row["conditionalSingleWinner"], metadata[name, slot]["positions"]
                )
                certify.update(positions)
            proof = recheck_hunter(name, proposed, certify, bench)
            for _, row in changed:
                row["priorVerification"] = proof
                row["portable"] = proof["status"] == "confirmed"
            if proof["status"] == "confirmed":
                outfits.append(tier.projection(name, base, proposed, sorted(certify)))
                continue
        elif len(changed) == 1:
            slot, row = changed[0]
            config = metadata[name, slot]
            if name.startswith(("SHAMAN", "ROGUE")):
                new_gear = row["winner"] or row["conditionalSingleWinner"]
                positions = [row["singlePosition"]] if "singlePosition" in row else config["positions"]
                proof = recheck_tier(name, new_gear, marks, config["scenarios"], bench)
                row["priorVerification"] = proof
                if proof["status"] == "confirmed":
                    outfits.append(tier.projection(name, base, new_gear, sorted(set(marks) | set(positions))))
                    row["portable"] = True
                    continue
        if stable:
            outfits.append(tier.projection(name, base, base, sorted(set(marks) | stable)))
    return outfits


def main():
    with focus.batch.locked(WORK):
        parent = tier.read_parent()
        initial = source_plan(focus.WORK)
        plan_file = WORK / "plan.json.gz"
        archived = focus.batch.read(EXPORT) if EXPORT.is_file() else None
        if plan_file.exists():
            plan = source_plan(WORK)
        else:
            frozen = archived and "inputRoutes" in archived
            aggregate = {"outfits": archived["inputRoutes"]} if frozen else focus.batch.read(AGGREGATE)
            plan = make_plan(
                parent,
                initial,
                aggregate,
                focus.batch.read(FINALISTS),
                focus.batch.read(focus.RESULT),
                archived["aggregate"] if frozen else None,
            )
            if frozen and plan["signature"] != archived["plan"]:
                raise ValueError("Frozen equipment routes no longer reproduce the signed plan")
            focus.batch.save(plan_file, plan)
        if plan["parent"] != parent["signature"] or plan["focus"] != initial["signature"]:
            raise ValueError("Signed focus reference changed")
        input_routes = checked_routes(plan, initial, archived)
        bench = Bench(parent, 6)
        groups = {}
        for g in plan["groups"]:
            name, slot = g["profile"], g["slot"]
            result = joint.compare(name, g["trials"], g["scenarios"], bench)
            win = agreed(result)
            base = g["reference"]
            lead = g["trials"].get(win)
            # Preserve certifications from the entire original outfit. An item swap
            # changes the context for those earlier measurements.
            groups.setdefault(name, {})[slot] = dict(
                reference=base,
                winner=lead,
                priorMarks=g["priorMarks"],
                trials=g["trials"],
                contexts=result,
                portable=lead == base if lead is not None else False,
            )
            focus.batch.save(
                WORK / "progress.json",
                dict(
                    plan=plan["signature"],
                    finished=sum(map(len, groups.values())),
                    counts=dict(bench.origins),
                    current=name + " " + slot,
                ),
            )
            print(name, slot, len(g["trials"]), len(result), win, dict(bench.origins), flush=True)
        portable = release(groups, plan, bench)
        out = dict(
            revision=parent["revision"],
            plan=plan["signature"],
            outfits=portable,
            groups=groups,
            aggregate=plan["aggregate"],
            aggregateRoutes=tier.digest(input_routes),
            inputRoutes=input_routes,
            looks=joint.LOOKS,
            confidence="Paired mean DPS differences; 1% family error per group, adjusted for every pair, tested context, two tails and three possible looks.",
            comparisonScope="The ranked accessible finalists in this raid profile, with its recorded buffs, rotation, native equipment and enchants.",
            requests=len(bench.cache),
            origins=dict(bench.origins),
        )
        focus.batch.save(EXPORT, out)


if __name__ == "__main__":
    main()
