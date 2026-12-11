"""Recheck caster gear on a stationary neutral boss with audited item effects."""
import argparse
from collections import Counter
from copy import deepcopy
from math import isclose, isfinite
from pathlib import Path
from statistics import fmean

import fdb
import raid_dps_close as close
import raid_dps_focus as focus
import raid_dps_focus_review as review
import raid_dps_joint as joint
import raid_dps_tier as tier
from raid_sim_profiles import gear_problem


WORK = focus.batch.BUILD / "cache/raid-dps-neutral-caster"
EXPORT = focus.batch.BUILD / "corrections/raid_dps_neutral_caster.json"
BOOK = 13353
SCENE = (0, 0, 0)
BOOK_PROFILES = ("PRIEST-3", "WARLOCK-2", "WARLOCK-3")


def book_proof(parent, native, initial, name):
    """EV-0217 calibrated the guardian of this particular item in actual combat logs."""
    row = native[BOOK]
    button, secondary = row["itemEffects"]
    if (row["scalingOptions"]["0"]["stats"] != {"2": 8, "3": 15, "11": 16, "13": 10}
            or button["buffId"] != 17490 or button["effectDurationMs"] != 60000
            or button["onUse"]["cooldownMs"] != 900000 or secondary["buffId"] != 1298517):
        raise ValueError("Book of the Dead no longer matches the verified item")
    gear = initial["profiles"][name]
    key = tier.digest(dict(profile=name, gear=gear, condition=["generic", 0]))
    trial = focus.batch.read(focus.WORK / "results" / (key + ".json.gz"))
    request = focus.make_request(parent, name, gear, ("generic", 0), initial["iterations"])
    if trial["plan"] != initial["signature"] or trial["request"] != tier.digest(request):
        raise ValueError("Invalid Book of the Dead trial")
    count = initial["iterations"]
    focus.batch.check_result(trial["native"], parent["profiles"][name], count)
    unit = trial["native"]["raidMetrics"]["parties"][0]["players"][0]
    casts = sum(t["casts"] for a in unit["actions"] if a["id"].get("itemId") == BOOK for t in a["targets"])
    [pet] = [p for p in unit["pets"] if p["name"] == "Summoned Skeleton"]
    if casts != count or not pet["dps"]["avg"] > 0:
        raise ValueError(f"{name}: Book of the Dead did not summon a damaging guardian")
    return dict(case=key, request=trial["request"], casts=casts, iterations=count, guardianDps=pet["dps"]["avg"])


class Bench(joint.Bench):
    def __init__(self, parent, names, workers):
        self.parent, self.workers = parent, workers
        self.cache, self.origins, self.lookup = {}, Counter(), {}
        self.folder = WORK / "samples"
        self.folder.mkdir(parents=True, exist_ok=True)
        for folder in (focus.WORK, focus.WORK / "extra", focus.WORK / "confirmation"):
            archive = close.source_plan(folder)
            if archive["parent"] != parent["signature"] or archive["engine"] != parent["engineSha256"]:
                raise ValueError("Sample archive uses a different engine or parent plan")
            for key, case in archive["cases"].items():
                if case["profile"] not in names or case["condition"] != ["generic", 0]:
                    continue
                req = focus.make_request(parent, case["profile"], case["gear"], case["condition"],
                                         archive["iterations"], archive.get("seed"))
                self.lookup[tier.digest(req)] = folder / "results" / (key + ".json.gz"), archive["signature"]

    def point(self, args):
        key, (name, req) = args
        n = req["simOptions"]["iterations"]
        row = None
        for folder in (self.folder, tier.WORK / "live/samples", tier.WORK / "live/precision",
                       tier.WORK / "challengers/samples", close.WORK / "samples"):
            file = folder / (key + ".json.gz")
            if file.is_file():
                row = focus.batch.read(file)
                origin = folder.relative_to(focus.batch.BUILD / "cache").as_posix()
                break
        if row is None and key in self.lookup:
            file, signature = self.lookup[key]
            old = focus.batch.read(file)
            if old["plan"] != signature or old["request"] != key or old["state"] != "measured":
                raise ValueError("Invalid archived combat")
            values = focus.batch.check_result(old["native"], self.parent["profiles"][name], n)["dps"]
            return key, (values, "focus")
        if row is None:
            row = tier.simulate(req, self.parent, name, WORK)
            focus.batch.save(self.folder / (key + ".json.gz"), row)
            origin = "new"
        if (row["requestSha256"] != key or row["iterations"] != n or len(row["samples"]) != n
                or not all(map(isfinite, row["samples"])) or not isclose(fmean(row["samples"]), row["mean"])):
            raise ValueError("Invalid native sample")
        return key, (row["samples"], origin)


def compared_positions(group, base):
    if "targets" not in group:
        return group["slots"]
    changed = {p for p in group["slots"] if base[p] != group["reference"][p]}
    return sorted(set(group["targets"]) | changed)


def compare(name, group, base, db, bench):
    trials = {joint.signature(base): base}
    for donor in group["gears"]:
        gear = joint.transplant(base, donor, group["slots"])
        if not gear_problem(gear, db, name[-1]):
            trials[joint.signature(gear)] = gear
    if "menus" in group:
        for slot in compared_positions(group, base):
            for item in group["menus"][str(slot)]:
                gear = tier.equip(base, {slot: item})
                if not gear_problem(gear, db, name[-1]):
                    trials[joint.signature(gear)] = gear
    result, = joint.compare(name, trials, [SCENE], bench)
    return trials, result


def proven_positions(base, group, trials, result, bench):
    """The displayed combination must beat each rival that omits its item."""
    key = joint.signature(base)
    if key != result["winner"] and result["rivals"][key]["lower"] > 0:
        return []
    positions = []
    for pos in compared_positions(group, base):
        competing = {}
        for rival, gear in trials.items():
            if group["label"] == "finger":
                differs = base[pos] not in gear[10:12]
            else:
                differs = gear[pos] != base[pos]
            if differs:
                requests = result["requests"]
                blocks = sorted(requests[key].keys() & requests[rival].keys())
                if not blocks:
                    raise ValueError("No matching seeds for the two outfits")
                a = [v for k in blocks for v in bench.cache[requests[key][k]]]
                b = [v for k in blocks for v in bench.cache[requests[rival][k]]]
                competing[rival] = review.paired(a, b, result["critical"])["lower"]
        if competing and min(competing.values()) > 0:
            positions.append(pos)
    return positions


def solve_profile(name, base, groups, db, bench):
    current = deepcopy(base)
    history = []
    fixed = set()
    for _ in range(2 * len(groups) + 2):
        next_gear = deepcopy(current)
        marks, stage = [], {}
        for group in groups:
            trials, result = compare(name, group, current, db, bench)
            winner = trials[result["winner"]]
            positions = proven_positions(current, group, trials, result, bench)
            marks.extend(positions)
            if group["label"] not in fixed and result["resolved"] and winner != current:
                next_gear = joint.transplant(next_gear, winner, group["slots"])
            stage[group["label"]] = dict(reference=joint.signature(current), outcome=result,
                                         gears={k: focus.ids(v) for k, v in trials.items()}, confirmed=positions)
        history.append(stage)
        if next_gear == current:
            changed = {i for i in range(17) if base[i] != current[i]}
            missing = changed - set(marks)
            if not missing:
                return history, tier.projection(name, base, current, sorted(set(marks))) if marks else None
            for group in groups:
                if missing.intersection(group["slots"]):
                    fixed.add(group["label"])
                    next_gear = joint.transplant(next_gear, base, group["slots"])
        if gear_problem(next_gear, db, name[-1]):
            break
        current = next_gear
    return history, None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--warm-profile", action="append", help="Run selected profiles without replacing the full report")
    opt = parser.parse_args()
    parent, initial = tier.read_parent(), close.source_plan(focus.WORK)
    tier_plan = close.source_plan(tier.WORK / "live")
    native = {i["id"]: i for i in focus.batch.read(Path(parent["engine"]).parent / "db.json")["items"]}
    db = fdb.load(focus.batch.BUILD / "cache/ForeverDB")
    names = [f"{spec}-{side}" for spec in BOOK_PROFILES for side in "ah"]
    bench = Bench(parent, names, opt.workers)
    result = dict(revision=parent["revision"], engine=parent["engineSha256"], sourceTier=tier_plan["signature"],
                  sourceFocus=initial["signature"], reference="level 63, neutral creature, stationary, dry, no area bonus",
                  profiles={}, outfits=[])
    for name in names:
        if opt.warm_profile and name not in opt.warm_profile:
            continue
        rec = tier_plan["profiles"][name]
        base = initial["profiles"][name]
        if base != rec["reference"]:
            raise ValueError("Ring and set trials use different reference equipment")
        book = book_proof(parent, native, initial, name)
        fg = next(g for g in initial["groups"] if g["profile"] == name and g["slot"] == "finger"
                  and g["condition"] == ["generic", 0])
        ids = {x["id"] for gear in rec["trials"].values() for x in gear if x}
        limits = tier.issue_index(parent, native, ids)
        if set(limits) != {str(BOOK)} or set(fg["sharedIssues"]) != {str(BOOK)} or fg["issues"]:
            raise ValueError(f"{name}: additional effects still require review")
        groups = [dict(label="tier", slots=tier.POSITIONS, reference=base, gears=list(rec["trials"].values()),
                       targets=rec["targets"], menus=rec["menus"]),
                  dict(label="finger", slots=fg["positions"],
                       gears=[initial["cases"][r["case"]]["gear"] for r in fg["rows"]])]
        history, outfit = solve_profile(name, base, groups, db, bench)
        result["profiles"][name] = dict(book=book, rounds=history)
        if outfit:
            result["outfits"].append(outfit)
        print(name, len(history), outfit and outfit["positions"], dict(bench.origins), flush=True)
    if opt.warm_profile:
        return
    result["requests"] = len(bench.cache)
    result["plan"] = tier.digest(result)
    focus.batch.save(EXPORT, result)


if __name__ == "__main__":
    main()
