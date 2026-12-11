"""Compare the equipped non-Warrior DPS outfits on a neutral, dry single boss."""

from copy import deepcopy
from itertools import combinations
from math import comb, isclose, isfinite
from pathlib import Path
from statistics import NormalDist, fmean

import raid_dps_close as close
import raid_dps_neutral_prism as prism
import raid_dps_projection as projection
import raid_dps_tier_challengers as challengers

focus, joint, tier, batch = close.focus, close.joint, close.tier, close.focus.batch
WORK = batch.BUILD / "cache/raid-dps-neutral-nonwar-20261211"
EXPORT = batch.BUILD / "corrections/raid_dps_neutral_nonwar.json"
SCENE = (0, 0, 0)
LOOKS = [*joint.LOOKS, (32000, 202612129)]
TARGETS = {
    f"{spec}-{side}"
    for side in "ah"
    for spec in ("DRUID-4", "HUNTER-1", "ROGUE-2", "ROGUE-3", "SHAMAN-1")
}


class Bench(close.Bench):
    def __init__(self, parent, workers):
        super().__init__(parent, workers)
        self.db = tier.fdb.load(batch.BUILD / "cache/ForeverDB")
        self.native = {
            i["id"]: i
            for i in batch.read(Path(parent["engine"]).parent / "db.json")["items"]
        }
        self.verified = set()
        for folder in (focus.WORK, focus.WORK / "extra", focus.WORK / "confirmation"):
            p = close.source_plan(folder)
            for key, case in p["cases"].items():
                if case["profile"] not in TARGETS - close.PROFILES:
                    continue
                req = focus.make_request(
                    parent,
                    case["profile"],
                    case["gear"],
                    case["condition"],
                    p["iterations"],
                    p.get("seed"),
                )
                self.lookup[tier.digest(req)] = (
                    folder / "results" / (key + ".json.gz"),
                    p["signature"],
                )

    def key(self, name, gear, scene, look):
        if tuple(scene) not in (SCENE, (0, 0, 14), (5, 0, 0)):
            raise ValueError("Unregistered neutral or supplementary encounter")
        identity = (name, joint.signature(gear))
        if identity not in self.verified:
            issues = self.model_issues(name, gear)
            if close.gear_problem(gear, self.db, name[-1]) or issues:
                raise ValueError(
                    f"{name}: illegal outfit or incomplete DPS model: {issues}"
                )
            self.verified.add(identity)
        n, seed = LOOKS[look]
        req = challengers.make_request(
            self.parent, name, deepcopy(gear), *scene, n, seed
        )
        return tier.digest(req), req

    def model_issues(self, name, gear):
        issues = tier.issue_index(
            self.parent, self.native, {p["id"] for p in gear if p}
        )
        return close.previous.audit_issues(issues, self.native)

    def point(self, args):
        key, (name, req) = args
        n = req["simOptions"]["iterations"]
        namepart = key + ".json.gz"
        roots = (
            close.WORK / "samples",
            tier.WORK / "live/samples",
            challengers.WORK / "samples",
        )
        if key in self.lookup or any((root / namepart).is_file() for root in roots):
            _, (values, source) = super().point(args)
            return key, (values, "close" if source == "campaign" else source)
        path = WORK / "samples" / namepart
        if path.is_file():
            row = batch.read(path)
        else:
            row = tier.simulate(req, self.parent, name, WORK)
            batch.save(path, row)
        values = row["samples"]
        if (
            row["requestSha256"] != key
            or row["iterations"] != n
            or len(values) != n
            or not all(map(isfinite, values))
            or not isclose(fmean(values), row["mean"], rel_tol=1e-10)
        ):
            raise ValueError(f"Bad neutral checkpoint {key}")
        return key, (values, "neutral")


def duel(name, trials, bench, scene=SCENE):
    """Keep earlier pairwise exclusions; spend the additional seed only on surviving gear."""
    # Four prespecified sequential looks, with only prefixes used in each pair.
    # Once eliminated an outfit is not restarted, and any challenger of the final
    # winner must have a positive direct lower bound on their common prefix.
    keys = sorted(trials)
    if len(keys) < 2:
        raise ValueError("Need both alternatives")
    critical = NormalDist().inv_cdf(1 - 0.01 / (2 * len(LOOKS) * comb(len(keys), 2)))
    active = set(keys)
    jobs = {k: [] for k in keys}
    bounds = {}

    def contrast(a, b):
        length = min(len(jobs[a]), len(jobs[b]))
        va = [v for k in jobs[a][:length] for v in bench.cache[k]]
        vb = [v for k in jobs[b][:length] for v in bench.cache[k]]
        diff = close.previous.paired(va, vb, critical)
        bounds[a, b] = dict(**diff, n=len(va))
        bounds[b, a] = dict(
            delta=-diff["delta"],
            pairedSE=diff["pairedSE"],
            lower=-diff["delta"] - critical * diff["pairedSE"],
            n=len(va),
        )

    for look, _ in enumerate(LOOKS):
        have = bench.measure(name, trials, [scene], look, {scene: sorted(active)})
        for key in active:
            jobs[key].append(have[scene, key])
        for a, b in combinations(sorted(active), 2):
            contrast(a, b)
        keep = {
            k
            for k in active
            if not any(bounds[q, k]["lower"] > 0 for q in active - {k})
        }
        if not keep:
            raise ValueError("All neutral finalists eliminated")
        active = keep
        if len(keep) == 1 or all(
            bounds[a, b]["delta"] == bounds[a, b]["pairedSE"] == 0
            for a, b in combinations(keep, 2)
        ):
            break
    # Also retain the direct contrasts to discarded gear. A transitive result
    # alone cannot certify a requested individual item or full outfit.
    for look in range(1, len(LOOKS)):
        pending = []
        needed = set()
        for a in sorted(active):
            for b in sorted(set(keys) - active):
                d = bounds[a, b]
                if (
                    d["lower"] <= 0
                    and d["pairedSE"]
                    and min(len(jobs[a]), len(jobs[b])) == look
                ):
                    pending.append((a, b))
                    needed.update(k for k in (a, b) if len(jobs[k]) == look)
        if needed:
            more = bench.measure(name, trials, [scene], look, {scene: sorted(needed)})
            for key in needed:
                jobs[key].append(more[scene, key])
            for a, b in pending:
                contrast(a, b)
    pool = {k: {r: bounds[k, r] for r in keys if r != k} for k in sorted(active)}
    return dict(
        scenario=scene,
        trials=trials,
        requests=jobs,
        critical=critical,
        finalists=sorted(active),
        comparisons=pool,
    )


def proven(result, pos, pair=False):
    """Positions certified by beating every measured outfit lacking their item."""
    trials = result["trials"]
    out = {}
    for key in result["finalists"]:
        contrasts = result["comparisons"][key]
        if any(
            c["delta"] + result["critical"] * c["pairedSE"] < 0
            for c in contrasts.values()
        ):
            continue
        marks = []
        for i in pos:
            wanted = trials[key][i].get("id", 0)
            against = [
                r
                for other, r in contrasts.items()
                if wanted
                not in [trials[other][j].get("id", 0) for j in (pos if pair else [i])]
            ]
            if against and all(r["lower"] > 0 for r in against):
                marks.append(i)
        if marks:
            out[key] = marks
    return out


def choose(result, base, positions, pair=False):
    good = proven(result, positions, pair)
    equipped = joint.signature(base)
    if not good:
        return base, []

    def preference(key):
        change = sum(base[i] != result["trials"][key][i] for i in positions)
        return (-len(good[key]), key != equipped, change, key)

    best = min(good, key=preference)
    return result["trials"][best], good[best]


def transfer(trials, base, positions):
    out = {}
    for old in trials:
        gear = joint.transplant(base, old, positions)
        out[joint.signature(gear)] = gear
    return out


def focus_menu(plan, name, slot, base):
    g = next(
        g
        for g in plan["groups"]
        if g["profile"] == name
        and g["slot"] == slot
        and g["condition"] == ["generic", 0]
    )
    return transfer(
        (plan["cases"][r["case"]]["gear"] for r in g["rows"]), base, g["positions"]
    )


def armor_menu(name, base):
    _, plan, audit, reviewed = close.armor.load_source("live")
    old = close.armor.tested_gears(
        plan["profiles"][name], audit["profiles"][name], reviewed["profiles"][name]
    )
    return transfer(old.values(), base, tier.POSITIONS)


def feral_feet(plan, name, base, tier_rows):
    options = focus_menu(plan, name, "feet", base)
    cohort = next(
        c
        for c in tier_rows
        if c["profile"] == name
        and not any((c["water"], c["area"], c["mob"]))
        and not c["limits"]
        and not c["replacements"]
    )
    return {**options, **transfer(cohort["gear"].values(), base, tier.POSITIONS)}


def run_profile(name, close_proof, fplan, tier_rows, bench):
    spec = name.rsplit("-", 1)[0]
    source = close_proof["groups"].get(name, {}).get("finger")
    base = deepcopy(source["reference"] if source else fplan["profiles"][name])
    prior = list(source["priorMarks"] if source else [9])
    if spec == "HUNTER-1":
        prior = next(
            r["positions"] for r in close_proof["outfits"] if r["profile"] == name
        )
    if spec == "SHAMAN-1":
        prior = next(
            r["positions"] for r in close_proof["outfits"] if r["profile"] == name
        )
    evidence = {}

    def run(label, trials):
        evidence[label] = duel(name, trials, bench)
        print(name, label, len(trials), len(evidence[label]["finalists"]), flush=True)
        return evidence[label]

    rings = run("rings", focus_menu(fplan, name, "finger", base))
    proposed, new_marks = choose(rings, base, [10, 11], pair=True)
    marks = set(new_marks)
    if spec.startswith("ROGUE"):
        armor = run("armor", armor_menu(name, proposed))
        # Current 4T1 or 2T1 must keep every previous mark with these rings.
        p = proven(armor, tier.POSITIONS).get(joint.signature(proposed), [])
        if not set(prior) <= set(p):
            return [], dict(
                reference=base,
                proposed=proposed,
                prior=prior,
                checks=evidence,
                status="armorUnresolved",
            )
        marks.update(prior)
    elif spec == "DRUID-4":
        feet = run("footwearAndTier", feral_feet(fplan, name, proposed, tier_rows))
        verified = proven(feet, [9]).get(joint.signature(proposed), [])
        if not verified:
            return [], dict(
                reference=base,
                proposed=proposed,
                prior=prior,
                checks=evidence,
                status="footwearUnresolved",
            )
        marks.add(9)
        weapons = run("weapons", focus_menu(fplan, name, "weapons", proposed))
        chosen, verified = choose(weapons, proposed, [14, 15])
        if proposed == chosen:
            marks.update(i for i in verified if chosen[i].get("id"))
    elif spec == "SHAMAN-1":
        if proposed != base:
            menu = armor_menu(name, proposed)
            direct = {
                k: v
                for k, v in menu.items()
                if all(v[i] == proposed[i] for i in tier.POSITIONS if i != 0)
            }
            head = run("head", direct)
            if 0 not in proven(head, [0]).get(joint.signature(proposed), []):
                return [], dict(
                    reference=base,
                    proposed=proposed,
                    prior=prior,
                    checks=evidence,
                    status="headUnresolved",
                )
        marks.add(0)
    elif proposed != base:
        for slot, pos in (("back", 3), ("legs", 8)):
            if pos not in prior:
                continue
            check = run(slot, focus_menu(fplan, name, slot, proposed))
            if pos not in proven(check, [pos]).get(joint.signature(proposed), []):
                return [], dict(
                    reference=base,
                    proposed=proposed,
                    prior=prior,
                    checks=evidence,
                    status="hunterUnresolved",
                )
            marks.add(pos)
    else:
        marks.update(prior)
    if proposed == base:
        marks.update(prior)
    if proposed != base and not set(prior) <= marks:
        return [], dict(
            reference=base,
            proposed=proposed,
            prior=prior,
            checks=evidence,
            status="priorUnresolved",
        )
    row = tier.projection(name, base, proposed, sorted(marks))
    return [row], dict(
        reference=base,
        proposed=proposed,
        prior=prior,
        checks=evidence,
        status="verified",
    )


def conditions(name, note, close_proof, fplan, bench):
    proposed = note["proposed"]
    if name.startswith("DRUID-4"):
        opts = focus_menu(fplan, name, "weapons", proposed)
        narrow = {k: v for k, v in opts.items() if v[14]["id"] in (278477, 278614)}
        return {"giantWeapons": duel(name, narrow, bench, (5, 0, 0))}
    if name.startswith("ROGUE"):
        past = close_proof["groups"][name]["finger"]
        tested = (
            past["conditionalSingleWinner"]
            if "conditionalSingleWinner" in past
            else past["winner"]
        )
        old = past["priorVerification"]
        water = next(row for row in old["closest"] if row["scenario"] == [0, 0, 14])
        ids = old["trials"][water["winner"]]
        # Substitute the previously identified wet armor so the new ring(s) and
        # every other slot remain equipped on both sides of this contrast.
        original = armor_menu(name, proposed)
        rival = next(
            gear
            for gear in original.values()
            if all(gear[i]["id"] == ids[i] for i in tier.POSITIONS)
        )
        trials = {joint.signature(g): g for g in (proposed, rival)}
        if len(trials) != 2 or rival[9]["id"] != 278930:
            raise ValueError("Expected the actual wet footwear challenger")
        return {
            "wetArmor": duel(name, trials, bench, (0, 0, 14)),
            "priorSameRings": tested == proposed,
        }
    return {}


def remaining_scope(focus_report):
    scope = {}
    for profile, slots in focus_report["decisions"].items():
        if profile.startswith("WARRIOR"):
            continue
        for slot, checks in slots.items():
            neutral = next(c for c in checks if c["condition"] == ["generic", 0])
            scope.setdefault(profile, {})[slot] = {
                "previous": neutral["status"],
                "issues": neutral.get("issues", {}),
                "fixedOutfitIssues": neutral.get("sharedIssues", {}),
                "previousScenarios": [g["condition"] for g in checks],
            }
    return scope


def main():
    with batch.locked(WORK):
        parent = tier.read_parent()
        fp = close.source_plan(focus.WORK)
        close_proof = batch.read(close.EXPORT)
        archived = close.source_plan(close.WORK)
        if (
            close_proof["plan"] != archived["signature"]
            or archived["focus"] != fp["signature"]
        ):
            raise ValueError("Signed focus reference changed")
        tier_source = batch.read(challengers.WORK / "requests.json.gz")
        focus_report = batch.read(focus.RESULT)
        if focus_report["plan"] != fp["signature"]:
            raise ValueError("Focus report and reference disagree")
        input_routes = projection.add_final_checks(
            close_proof["inputRoutes"], close_proof["outfits"]
        )
        bench = Bench(parent, 6)
        meta = dict(
            parent=parent["signature"],
            engine=parent["engineSha256"],
            dry=True,
            target="neutral",
            close=tier.digest(close_proof),
            focus=fp["signature"],
            focusEvidence=tier.digest(focus_report),
            inputRoutes=tier.digest(input_routes),
            tierChallengers=tier.digest(tier_source),
            looks=LOOKS,
        )
        signature = tier.digest(meta)
        groups, outfits = {}, []
        for name in sorted(TARGETS):
            rows, note = run_profile(
                name, close_proof, fp, tier_source["cohorts"], bench
            )
            source = tier.variants(note["reference"])
            prior = {
                i
                for row in input_routes
                if row["profile"] == name
                and projection.equipment(row, "winner") == source
                for i in row["positions"]
            }
            if prior != set(note["prior"]):
                raise ValueError(
                    f"{name}: inherited positions do not match the recorded input route"
                )
            note["conditions"] = conditions(name, note, close_proof, fp, bench)
            outfits.extend(rows)
            groups[name] = note
            batch.save(
                WORK / (name + ".json.gz"),
                dict(plan=signature, rows=rows, evidence=note),
            )
        hunter = prism.evidence(parent, fp)
        from raid_dps_neutral_hunter import supplement

        hunter_additions = supplement(parent, fp, outfits, groups)
        meta["hunterRangedEngine"] = hunter_additions["sensitivity"].get("engine")
        meta["hunterMenus"] = {
            n: v["menu"] for n, v in hunter_additions["prismFloor"]["profiles"].items()
        }
        meta["hunterMenus"]["HUNTER-1-h-ranged"] = hunter_additions["ordinary"]["menu"]
        signature = tier.digest(meta)
        original_keys = set(bench.cache)
        stock = set(original_keys)
        for check in hunter_additions["ordinary"]["tests"].values():
            stock.update(h for runs in check["requests"].values() for h in runs)
        for rec in hunter_additions["prismFloor"]["profiles"].values():
            stock.update(h for runs in rec["requests"].values() for h in runs)
        for rec in hunter["noDynamiteSurvival"].values():
            stock.update(rec["requests"])
        sensitivity_count = hunter_additions["sensitivity"]["requests"]
        origins = dict(
            bench.origins,
            additionalStockHunter=len(stock - original_keys),
            rangedSensitivity=sensitivity_count,
        )
        for name, note in groups.items():
            batch.save(
                WORK / (name + ".json.gz"),
                dict(
                    plan=signature,
                    rows=[r for r in outfits if r["profile"] == name],
                    evidence=note,
                ),
            )
        batch.save(
            EXPORT,
            dict(
                revision=parent["revision"],
                plan=signature,
                inputs=meta,
                outfits=outfits,
                profiles=groups,
                coverage=remaining_scope(focus_report),
                hunterPrism=hunter,
                hunterChecks=hunter_additions,
                confidence="99% simultaneous lower bounds per group, accounting for both tails, every outfit pair and four prespecified looks. Every stamp is checked directly against alternatives lacking that item.",
                requests=len(stock) + sensitivity_count,
                origins=origins,
            ),
        )


if __name__ == "__main__":
    main()
