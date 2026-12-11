"""Rank dry-neutral Retribution armor across the observed range of the hammer's proc rate."""
import argparse
from collections import Counter
from copy import deepcopy
from math import isclose, isfinite
from statistics import fmean

import fdb
import raid_dps_close as close
import raid_dps_focus as focus
import raid_dps_joint as joint
import raid_dps_neutral_caster as caster
import raid_dps_tier as tier
import raid_wowsims_models as models
from raid_sim_profiles import player


WORK = focus.batch.BUILD / "cache/raid-dps-neutral-retribution"
EXPORT = focus.batch.BUILD / "corrections/raid_dps_neutral_retribution.json"
CLI = focus.batch.BUILD / "cache/wowsims-effects-9774cb96/wowsimcli.exe"
VERSION = models.UPSTREAM
ENGINE = models.ENGINES[VERSION]
RATES = {148: "observed-low", 170: "observed", 198: "observed-high"}


class Bench(joint.Bench):
    def __init__(self, parent, workers, rate):
        self.parent, self.workers, self.rate = parent, workers, rate
        self.cache, self.origins = {}, Counter()
        self.folder = WORK / ENGINE[:12] / "samples"
        self.folder.mkdir(parents=True, exist_ok=True)

    def key(self, name, gear, scene, look):
        if scene != caster.SCENE:
            raise ValueError("This comparison is for dry, neutral targets")
        n, seed = joint.LOOKS[look]
        req = focus.make_request(self.parent, name, gear, ("generic", 0), n, seed)
        weapon = player(req)["equipment"]["items"][14]
        if weapon["id"] != 280206:
            raise ValueError("Proc sensitivity control requires Abysswalker Greathammer")
        req = models.native_request(req, self.parent, name, VERSION, RATES[self.rate])
        return tier.digest(req), req

    def point(self, args):
        key, (name, req) = args
        file = self.folder / (key + ".json.gz")
        origin = "reused" if file.is_file() else "new"
        if file.is_file():
            row = focus.batch.read(file)
        else:
            row = tier.simulate(req, self.parent, name, WORK)
            focus.batch.save(file, row)
        if (row["requestSha256"] != key or len(row["samples"]) != req["simOptions"]["iterations"]
                or not all(map(isfinite, row["samples"])) or not isclose(fmean(row["samples"]), row["mean"])
                or row["actions"].get("1307940", 0) <= 0):
            raise ValueError(f"{name}: invalid damage or inactive hammer proc")
        return key, (row["samples"], origin)


def verify(name, original, proposed, groups, benches, db):
    checks = []
    current = deepcopy(proposed)
    for _ in range(3):
        marks = set(range(17))
        for rate, bench in benches.items():
            certified = set()
            for group in groups:
                trials, result = caster.compare(name, group, current, db, bench)
                positions = caster.proven_positions(current, group, trials, result, bench)
                certified.update(positions)
                checks.append(dict(rate=rate, slot=group["label"], reference=focus.ids(current), result=result,
                                   gears={k: focus.ids(v) for k, v in trials.items()}, positions=positions))
            marks.intersection_update(certified)
        changed = {i for i in range(17) if current[i] != original[i]}
        if changed <= marks:
            return checks, tier.projection(name, original, current, sorted(marks)) if marks else None
        # A partial ring or tier transition may no longer be legal. Restore the entire group.
        for group in groups:
            if (changed - marks).intersection(group["slots"]):
                current = joint.transplant(current, original, group["slots"])
    return checks, None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--warm-side", choices=("a", "h"), help="Cache one faction without replacing the full report")
    opt = parser.parse_args()
    parent = tier.read_parent()
    if focus.batch.digest(CLI) != ENGINE:
        raise ValueError("Unexpected proc sensitivity simulator")
    parent = dict(parent, engine=str(CLI))
    initial = close.source_plan(focus.WORK)
    sets = close.source_plan(tier.WORK / "live")
    db = fdb.load(focus.batch.BUILD / "cache/ForeverDB")
    benches = {rate: Bench(parent, opt.workers, rate) for rate in RATES}
    out = dict(revision=tier.UPDATE_REVISION, engineRevision=VERSION, engine=ENGINE,
               aliases={r: models.HAMMER_IDS[s] for r, s in RATES.items()},
               reference="dry neutral level 63; same implementation for all arms of each paired comparison",
               profiles={}, outfits=[], focus=initial["signature"], tier=sets["signature"])
    for side in opt.warm_side or "ah":
        name = "PALADIN-3-" + side
        rec = sets["profiles"][name]
        original = initial["profiles"][name]
        if rec["reference"] != original or set(rec["referenceLimits"]) != {"280206"}:
            raise ValueError("Unexpected Retribution reference")
        groups = [dict(label="tier", slots=tier.POSITIONS, reference=original, gears=list(rec["trials"].values()),
                       targets=rec["targets"], menus=rec["menus"])]
        for g in initial["groups"]:
            if g["profile"] == name and g["slot"] in ("hands", "finger") and g["condition"] == ["generic", 0]:
                if g["issues"] or set(g["sharedIssues"]) != {"280206"}:
                    raise ValueError("Unreviewed additional Retribution effect")
                groups.append(dict(label=g["slot"], slots=g["positions"],
                                   gears=[initial["cases"][r["case"]]["gear"] for r in g["rows"]]))
        central, candidate = caster.solve_profile(name, original, groups, db, benches[170])
        proposed = deepcopy(original)
        if candidate:
            suffixes = candidate.get("winnerSuffixes", [0] * len(original))
            for i, item in enumerate(candidate["winner"]):
                if item:
                    proposed[i]["id"] = item
                    proposed[i].pop("randomSuffix", None)
                    if suffixes[i]:
                        proposed[i]["randomSuffix"] = suffixes[i]
        checks, outfit = verify(name, original, proposed, groups, benches, db)
        out["profiles"][name] = dict(central=central, checks=checks)
        if outfit:
            out["outfits"].append(outfit)
        print(name, outfit and outfit["positions"], flush=True)
    if opt.warm_side:
        return
    out["plan"] = tier.digest(out)
    focus.batch.save(EXPORT, out)


if __name__ == "__main__":
    main()
