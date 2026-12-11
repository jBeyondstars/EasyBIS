"""Verify exact phase-one T1 outfit transitions on the already measured Warrior focus outfits."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from itertools import product
from math import comb, isclose, isfinite
from statistics import NormalDist, fmean

import fdb
import raid_dps_focus as focus
import raid_dps_focus_review as review
import raid_dps_tier as tier
import raid_dps_tier_challengers as challengers
import raid_dps_tier_precision as precision
import raid_dps_water as water
from raid_sim_profiles import gear_problem


WORK = focus.batch.BUILD / "cache/raid-dps-joint-20261211"
EXPORT = focus.batch.BUILD / "corrections/raid_dps_joint.json"
FOCUS = focus.WORK / "warrior"
TIER = tier.WORK / "warrior"
T1 = {280900, 280902, 280903, 280904}
LOOKS = [(2000, focus.batch.SEED), (6000, precision.EXTRA_SEED), (12000, 202612111)]


def signature(gear):
    return tier.digest(gear)[:24]


def transplant(base, variant, positions):
    result = deepcopy(base)
    for pos in positions:
        result[pos] = deepcopy(variant[pos])
    return result


def context_menu(gears, native):
    changed = {pos for pos in tier.POSITIONS if len({g[pos].get("id") for g in gears}) > 1}
    ids = {g[pos]["id"] for g in gears for pos in changed}
    # The 4-piece adds damage versus Humanoids and Loop of Lingering Echoes adds AP in Haunted
    # areas. Keep their conjunction even if the neutral winner uses fewer than four pieces.
    mobs = {0, 6}
    areas = {0, 7}
    for i in ids:
        for kind, value in focus.conditions(i, native):
            if kind == "mob":
                mobs.add(value)
            elif kind == "area":
                areas.add(value)
    return list(product(sorted(mobs), sorted(areas), [0,14] if water.STRIDERS in ids else [0]))


def candidates(audit, finalists, reference, base, extra):
    """Keep A's statistically close rivals, the strongest representative of each threshold, and the two real references."""
    audit_gears = {k:v["gear"] for k,v in audit["evidence"].items()}
    lead = finalists["winner"]
    selected = {signature(lead):lead}
    thresholds = defaultdict(list)
    thresholds[sum(p.get("id") in T1 for p in lead)].append((0, lead))
    for key, margin in finalists["rivals"].items():
        gear = audit_gears[key]
        thresholds[sum(p.get("id") in T1 for p in gear)].append((margin["delta"], gear))
        if margin["delta"] <= 1.5 * margin["halfWidth"]:
            selected[key] = gear
    for rows in thresholds.values():
        near = min(r[0] for r in rows)
        for delta, gear in rows:
            if delta <= near + .01:
                selected[signature(gear)] = gear
    selected[signature(reference)] = reference
    for raw in extra:
        selected[signature(raw)] = raw
    trials = {}
    for old in selected.values():
        trial = transplant(base, old, tier.POSITIONS)
        trials[signature(trial)] = trial
    return trials


def inputs():
    parent = tier.read_parent()
    initial = focus.batch.read(FOCUS / "plan.json.gz")
    f = focus.batch.read(FOCUS / "export.json")
    t = focus.batch.read(TIER / "plan.json.gz")
    audit = focus.batch.read(TIER / "comparisons.json.gz")
    report = focus.batch.read(focus.batch.BUILD / "corrections/raid_dps_tier_precision_warrior.json")
    if (any(tier.digest({k:v for k,v in obj.items() if k != "signature"}) != obj["signature"] for obj in (initial,t))
            or t["focusPlan"] != initial["signature"] or f["plan"] != initial["signature"] or not f.get("warriorRotation")
            or t["signature"] != report["plan"] or audit["plan"] != report["plan"]
            or tier.digest(audit) != report["originalAudit"] or initial["parent"] != parent["signature"]
            or t["parent"] != parent["signature"] or f["invalidProfiles"]):
        raise ValueError("Mismatched or inactive source campaign")
    return parent, initial, f, t, audit, report


def make_plan(parent, initial, f, t, audit, report):
    native = {i["id"]:i for i in focus.batch.read(focus.update.ENGINE / "db.json")["items"]}
    db = fdb.load(focus.batch.BUILD / "cache/ForeverDB")
    profiles = {}
    for outfit in f["outfits"]:
        name = outfit["profile"]
        a = initial["profiles"][name]
        if focus.ids(a) != outfit["reference"] or a != t["profiles"][name]["reference"]:
            raise ValueError("T1 and focus references differ, including enchants or suffixes")
        base = next(case["gear"] for case in initial["cases"].values()
                    if case["profile"] == name and focus.ids(case["gear"]) == outfit["winner"])
        extra = []
        if name.startswith("WARRIOR-1"):
            # Include the competing faction shoulder actually measured in the focus comparison.
            off = next(g for g in initial["groups"] if g["profile"] == name and g["slot"] == "shoulder"
                       and g["condition"] == ["generic",0])
            extra += [initial["cases"][r["case"]]["gear"] for r in off["rows"]]
        trials = candidates(audit["profiles"][name], report["profiles"][name], a, base, extra)
        if any(gear_problem(g, db, name[-1]) or tier.model_limits(g, t["issues"]) for g in trials.values()):
            raise ValueError("Unmodelled or illegal T1 finalist")
        scenarios = context_menu(list(trials.values()), native)
        profiles[name] = dict(reference=base, positions=outfit["positions"], trials=trials, scenarios=scenarios)
    plan = dict(revision=parent["revision"], engine=parent["engineSha256"], native=parent["nativeSha256"],
                focus=f["plan"], tier=t["signature"], precision=tier.digest(report), looks=LOOKS, profiles=profiles)
    plan["signature"] = tier.digest(plan)
    return plan


class Bench:
    def __init__(self, parent, workers):
        self.parent = parent
        self.workers = workers
        self.cache = {}
        self.origins = Counter()
        self.lookup = {}
        for sub in ("", "extra", "confirmation"):
            folder = FOCUS / sub
            plan = focus.batch.read(folder / "plan.json.gz")
            for key, case in plan["cases"].items():
                req = focus.make_request(parent, case["profile"], case["gear"], case["condition"], plan["iterations"],
                                         plan.get("seed"), warrior=True)
                self.lookup[tier.digest(req)] = (folder/"results"/(key+".json.gz"), plan["signature"])

    def key(self, name, gear, scene, look):
        mob, area, wet = scene
        n, seed = LOOKS[look]
        req = challengers.make_request(self.parent, name, deepcopy(gear), mob, area, wet, n, seed)
        return tier.digest(req), req

    def point(self, args):
        key, (name, req) = args
        n = req["simOptions"]["iterations"]
        roots = (WORK/"samples", TIER/"samples", TIER/"precision", challengers.WORK/"samples",
                 tier.WORK/"warrior-independent"/"samples")
        row, origin = None, None
        if key in self.lookup:
            path, sig = self.lookup[key]
            old = focus.batch.read(path)
            if old["plan"] != sig or old["request"] != key or not tier.warrior.active_rotation(name, old["native"]):
                raise ValueError(f"Stale focus evidence {key}")
            values = focus.batch.check_result(old["native"], self.parent["profiles"][name], n)["dps"]
            row, origin = dict(requestSha256=key, iterations=n, samples=values, mean=fmean(values)), "focus"
        else:
            for folder in roots:
                path = folder / (key+".json.gz")
                if path.is_file():
                    row = focus.batch.read(path)
                    origin = folder.relative_to(focus.batch.BUILD/"cache").as_posix()
                    break
        if row is None:
            row = tier.simulate(req, self.parent, name, WORK, warrior_rotation=True)
            focus.batch.save(WORK/"samples"/(key+".json.gz"), row)
            origin = (WORK/"samples").relative_to(focus.batch.BUILD/"cache").as_posix()
        if (row["requestSha256"] != key or row["iterations"] != n or len(row["samples"]) != n
                or not all(isfinite(x) for x in row["samples"]) or not isclose(fmean(row["samples"]),row["mean"],rel_tol=1e-10)):
            raise ValueError(f"Unverified joint request {key}")
        if "actions" in row and row["actions"].get(str(tier.warrior.SIGNATURE_SPELL[name.rsplit("-",1)[0]]), 0) <= 0:
            raise ValueError(f"No primary strike damage in {key}")
        return key, (row["samples"], origin)

    def measure(self, name, gear, scenarios, look, subset):
        jobs, keys = {}, {}
        for scene in scenarios:
            for outfit in subset[tuple(scene)]:
                key, req = self.key(name, gear[outfit], scene, look)
                keys[tuple(scene),outfit] = key
                if key not in self.cache:
                    jobs[key] = (name, req)
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            for key, (samples, origin) in pool.map(self.point, jobs.items()):
                self.cache[key] = samples
                self.origins[origin] += 1
        return keys


def pooled(bench, observed, looks):
    return [value for look in sorted(looks) for value in bench.cache[observed[look]]]


def compare(name, trials, scenarios, bench):
    scenarios = [tuple(s) for s in scenarios]
    bound = max(comb(len(trials), 2) * len(scenarios), 1)
    critical = NormalDist().inv_cdf(1 - .01 / (2 * len(LOOKS) * bound))
    selections = {s:set(trials) for s in scenarios}
    observed = defaultdict(dict)
    last = {}
    for look in range(len(LOOKS)):
        if not any(selections.values()):
            break
        keys = bench.measure(name,trials,scenarios,look,selections)
        for pair, key in keys.items():
            observed[pair][look] = key
        for s in scenarios:
            local = selections[s]
            if not local:
                continue
            available = set.intersection(*(set(observed[s, g]) for g in local))
            def observed_rank(gear):
                # Restarting a previously eliminated challenger can give it a gap in its seed history.
                # Rank finalists head to head on their common seeds before breaking a cycle on shared runs.
                wins = 0
                for other in local - {gear}:
                    same = observed[s,gear].keys() & observed[s,other].keys()
                    if fmean(pooled(bench, observed[s,gear], same)) > fmean(pooled(bench, observed[s,other], same)):
                        wins += 1
                return wins, fmean(pooled(bench, observed[s,gear], available)), gear
            leader = max(local, key=observed_rank)
            rivals = {}
            for other in trials.keys() - {leader}:
                both = observed[s, leader].keys() & observed[s, other].keys()
                a = pooled(bench, observed[s, leader], both)
                b = pooled(bench, observed[s, other], both)
                rivals[other] = {**review.paired(a,b,critical),"n":len(a),"looks":sorted(both)}
            last[s] = dict(winner=leader, rivals=rivals, resolved=all(r["lower"]>0 for r in rivals.values()))
            close = {g for g,r in rivals.items() if r["lower"] <= 0}
            if any(r["delta"] == r["pairedSE"] == 0 for g,r in rivals.items() if g in close):
                # Identically scoring outfits remain genuine ties. Other unresolved rivals may still need trials.
                close = {g for g in close if rivals[g]["pairedSE"] > 0}
            selections[s] = (close | {leader}) if close else set()
    for s, row in last.items():
        row["requests"] = {k:dict(sorted(observed[s,k].items())) for k in trials}
        row["scenario"] = list(s)
        row["critical"] = critical
    return list(last.values())


def dry_result(record, reference):
    baseline = next(row for row in record["tier"] if row["scenario"] == [0,0,0])
    if not baseline["resolved"]:
        return None
    leader = baseline["winner"]
    outfit = record["trials"][leader]
    contexts = []
    for row in record["tier"]:
        mob, area, wet = row["scenario"]
        if wet or not row["resolved"] or row["winner"] != leader:
            continue
        focus_positions = []
        for slot, checks in record["corroboration"].get(leader, {}).items():
            if any(proof["scenario"] == row["scenario"] and proof["resolved"] and proof["winner"] == leader
                   for proof in checks["checks"]):
                focus_positions.append(slot)
        edge = row["rivals"].get(signature(reference))
        contexts.append(dict(mob=mob, area=area, focusSlots=sorted(focus_positions),
                             pairedDpsVsReference=edge["delta"] if edge else 0,
                             lowerVsReference=edge["lower"] if edge else 0, pairedCombats=edge["n"] if edge else None))
    return dict(gear=outfit, diffs=[i for i in tier.POSITIONS if outfit[i] != reference[i].get("id")],
                tierPieces=[outfit[i] for i in tier.POSITIONS if outfit[i] in T1], verified=contexts)


def run(workers):
    parent, init, f, t, audit, prec = inputs()
    plan = make_plan(parent,init,f,t,audit,prec)
    plan_path = WORK/"plan.json.gz"
    if plan_path.is_file() and focus.batch.read(plan_path)["signature"] != plan["signature"]:
        raise ValueError("Existing joint plan differs")
    focus.batch.save(plan_path,plan)
    (WORK/"samples").mkdir(exist_ok=True)
    print(f"Joint {plan['signature']} " + str({n:(len(r['trials']),len(r['scenarios'])) for n,r in plan['profiles'].items()}),flush=True)
    bench = Bench(parent,workers)
    report = dict(plan=plan["signature"], revision=parent["revision"], focus=plan["focus"], tier=plan["tier"],
                  checkedReferences=[],outfits=[],profiles={})
    for name, cfg in plan["profiles"].items():
        base, trials, scenarios = cfg["reference"],cfg["trials"],cfg["scenarios"]
        stage = compare(name,trials,scenarios,bench)
        ref = dict(profile=name,reference=focus.ids(base))
        if any(p.get("randomSuffix") for p in base):
            ref["referenceSuffixes"] = [p.get("randomSuffix",0) for p in base]
        report["checkedReferences"].append(ref)
        rec = dict(tier=stage, trials={k:focus.ids(v) for k,v in trials.items()}, retained=[], corroboration={})
        report["profiles"][name] = rec
        candidates = {row["winner"] for row in stage}
        credible = {key for row in stage for key in [row["winner"], *(k for k,v in row["rivals"].items() if v["lower"] <= 0)]}
        rec["sharedWithReference"] = {str(i):{"id":base[i].get("id"), "singleSlotControls":[k for k, variant in trials.items()
                                                   if [j for j in tier.POSITIONS if variant[j] != base[j]] == [i]]}
                                      for i in tier.POSITIONS if all(trials[k][i] == base[i] for k in credible)}
        universal = len(candidates) == 1 and all(row["resolved"] for row in stage)
        if not universal:
            rec["decision"] = "One or more encounter-specific finalists remain credible; keep the exact checked reference"
        for winner_key in sorted({row["winner"] for row in stage if row["resolved"]}):
            winner = trials[winner_key]
            verified_scenarios = [tuple(row["scenario"]) for row in stage if row["resolved"] and row["winner"] == winner_key]
            changed = [p for p in tier.POSITIONS if winner[p] != base[p]]
            if changed:
                positions = sorted(set(changed) | {i for i in t["profiles"][name]["targets"]
                                                   if any([j for j in tier.POSITIONS if v[j] != winner[j]] == [i]
                                                          for v in trials.values())})
                displaced = False
                for pos_group in dict.fromkeys(focus.SLOTS[i] for i in cfg["positions"]):
                    source = next(g for g in init["groups"] if g["profile"] == name and g["slot"] == pos_group
                                  and g["condition"] == ["generic",0])
                    controls = {}
                    for row in source["rows"]:
                        trial = transplant(winner,init["cases"][row["case"]]["gear"],source["positions"])
                        controls[signature(trial)] = trial
                    if signature(winner) not in controls:
                        raise ValueError(f"{name}: focus winner absent from own controls")
                    comparison_scenes = set(verified_scenarios)
                    for group in init["groups"]:
                        if group["profile"] == name and group["slot"] == pos_group:
                            kind, value = group["condition"]
                            if kind == "mob":
                                comparison_scenes.update((value, a, w) for m, a, w in verified_scenarios)
                            elif kind == "area":
                                comparison_scenes.update((m, value, w) for m, a, w in verified_scenarios)
                    checks = compare(name,controls,sorted(comparison_scenes),bench)
                    rec["corroboration"].setdefault(winner_key,{})[pos_group] = dict(
                        trials={k:focus.ids(v) for k,v in controls.items()}, checks=checks)
                    if all(row["resolved"] and row["winner"] == signature(winner) for row in checks):
                        positions.extend(source["positions"])
                        if universal:
                            rec["retained"].extend(source["positions"])
                    if any(row["winner"] != signature(winner) and row["rivals"][signature(winner)]["lower"] > 0
                           for row in checks):
                        displaced = True
                if universal and not displaced:
                    report["outfits"].append(tier.projection(name,base,winner,sorted(set(positions))))
                elif universal:
                    rec["decision"] = "Focus candidate overtakes this tier outfit in at least one scenario"
        rec["dryResult"] = dry_result(rec,base)
        print(f"{name}: {len(trials)} T1 candidates across {len(scenarios)} scenarios, "
              f"{[(row['scenario'],row['winner'],row['resolved']) for row in stage]}, {dict(bench.origins)}",flush=True)
        focus.batch.save(WORK/"progress.json",dict(completed=list(report["profiles"]),counts=dict(bench.origins)))
    report["origins"] = dict(bench.origins)
    focus.batch.save(EXPORT,report)
    print(f"{len(report['checkedReferences'])} verified references, {len(report['outfits'])} transitions",flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--workers",type=int,default=10)
    args = parser.parse_args()
    with focus.batch.locked(WORK):
        run(args.workers)
