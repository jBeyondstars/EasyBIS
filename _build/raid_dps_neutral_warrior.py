"""Verify the Warrior phase-one loadouts against a neutral, dry raid boss."""

import argparse
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations, product
from math import comb, isclose, isfinite
from pathlib import Path
from statistics import NormalDist, fmean
import sys

import raid_dps_close as close
import raid_dps_focus as focus
import raid_dps_joint as joint
import raid_dps_tier as tier
from raid_sim_profiles import gear_problem


WORK = focus.batch.BUILD / "cache/raid-dps-neutral-warrior-20261211"
EXPORT = focus.batch.BUILD / "corrections/raid_dps_neutral_warrior.json"
NEUTRAL = (0, 0, 0)
TIER_POS = tier.POSITIONS


def snapshot(parent, source, plan, joint_result, native_db, db):
    sys.path.insert(0, str(focus.batch.BUILD / "tests"))
    from test_addon import Game

    game = Game(saved="EasyBISDB={altCount=6}")
    game.ns.SetPhase(game.ns, 1)
    enchant_map = focus.enchant_lookup(native_db["enchants"])
    suffixes = {x["id"] for x in native_db["randomSuffixes"]}
    profiles = {}
    for name, cfg in plan["profiles"].items():
        cls, index, side = name.split("-")
        game.ns.SetSide(game.ns, side)
        grid = game.ns.Ladders.For(cls, int(index), "pve")
        effects = {}
        for enchant in game.ns.Enchants.For(cls, int(index), 1).values():
            if enchant.ids[1]:
                values = enchant_map.get(enchant.ids[1], ())
                if len(values) != 1:
                    raise ValueError(f"{name}: ambiguous or absent enchant {enchant.ids[1]}")
                effects[enchant.key] = next(iter(values))

        def part(v, i):
            return focus.item_piece(v, i, db, effects, suffixes)

        actual = [part(focus.assigned(i, grid), i) for i in range(17)]
        if actual != cfg["reference"]:
            raise ValueError(f"{name}: current live gear, suffixes or enchants have changed")
        dry = joint_result["profiles"][name]["dryResult"]
        armor = next(g for g in cfg["trials"].values() if focus.ids(g) == dry["gear"])
        if not any((c["mob"], c["area"]) == (0, 0) and c["lowerVsReference"] > 0 for c in dry["verified"]):
            raise ValueError(f"{name}: no verified dry neutral result")
        slots = {g["slot"]: g["positions"] for g in source["groups"] if g["profile"] == name}
        slots.pop("shoulder", None)  # evaluated with its T1 thresholds
        variants = {}

        def pool(slot):
            return focus.unique_picks([*grid[slot].best.values(), *grid[slot].alts.values()])

        for key, positions in slots.items():
            saved = []
            if key == "finger":
                options = combinations(pool("finger"), 2)
            elif key == "weapons":
                options = [(m, None) for m in pool("main") if db.gear[m.id]["inv"] == 17] + [
                    (m, o)
                    for m, o in product(pool("main"), pool("off"))
                    if db.gear[m.id]["inv"] != 17 and (not o.pairedWith or o.pairedWith == m.id)
                ]
            else:
                options = [(v,) for v in pool(key)]
            for group in options:
                saved.append([part(v, i) for i, v in zip(positions, group, strict=True)])
            for g in source["groups"]:
                if g["profile"] == name and g["slot"] == key and g["condition"] == ["generic", 0]:
                    saved.extend([[source["cases"][r["case"]]["gear"][i] for i in positions] for r in g["rows"]])
            if key == "finger":
                # The two unenchanted ring slots are symmetric. Preserve the actual UI order for every pair.
                order = {v.id: k for k, v in enumerate(pool("finger"))}
                saved = [sorted(p, key=lambda v: order.get(v["id"], 1000000 + v["id"])) for p in saved]
            variants[key] = {
                "positions": positions,
                "choices": list({tier.digest(row): row for row in saved}.values()),
            }
        tier_meta = focus.batch.read(joint.TIER / "plan.json.gz")["profiles"][name]
        tier_positions = sorted({2, 9, *dry["diffs"], *tier_meta["targets"]})
        tier_choices = {str(i): tier.menu_for(tier_meta, i) for i in tier_positions}
        profiles[name] = dict(
            reference=actual,
            dry=armor,
            slots=variants,
            armor=cfg["trials"],
            armorPositions=tier_positions,
            armorChoices=tier_choices,
        )
    return profiles


class Bench(joint.Bench):
    def point(self, args):
        key, (name, req) = args
        cache = WORK / "samples" / (key + ".json.gz")
        others = (
            joint.WORK / "samples",
            joint.TIER / "samples",
            joint.TIER / "precision",
            joint.challengers.WORK / "samples",
        )
        if key in self.lookup or any((folder / cache.name).exists() for folder in others):
            return super().point(args)
        if cache.exists():
            row = focus.batch.read(cache)
        else:
            row = tier.simulate(req, self.parent, name, WORK, warrior_rotation=True)
            focus.batch.save(cache, row)
        values = row["samples"]
        if (
            row["requestSha256"] != key
            or len(values) != row["iterations"]
            or len(values) != req["simOptions"]["iterations"]
            or not all(isfinite(x) for x in values)
            or not isclose(fmean(values), row["mean"], rel_tol=1e-10)
            or row["actions"].get(str(tier.warrior.SIGNATURE_SPELL[name.rsplit("-", 1)[0]]), 0) <= 0
        ):
            raise ValueError(f"Invalid native evidence {name} {key}")
        return key, (values, "neutral")


def limits(trial, issues, native):
    problems = tier.model_limits(trial, issues)
    eskhandar = sum(native.get(piece.get("id"), {}).get("setId") == 261 for piece in trial)
    if eskhandar < 4:
        problems = {
            k: [v for v in rows if v != "Spirit of Eskhandar: four-piece summon is not implemented"]
            for k, rows in problems.items()
        }
    return {k: v for k, v in problems.items() if v}


def shared_armor(gear, positions, trials, proof, bench):
    """Certify a worn piece only when it is shared by the contenders and has a direct single-slot control."""
    worn = joint.signature(gear)
    measurements = proof["requests"]
    comparisons = {}
    for key in trials.keys() - {worn}:
        common = measurements[worn].keys() & measurements[key].keys()
        a = joint.pooled(bench, measurements[worn], common)
        b = joint.pooled(bench, measurements[key], common)
        comparisons[key] = joint.review.paired(a, b, proof["critical"])
    if any(v["delta"] + v["pairedSE"] * proof["critical"] < 0 for v in comparisons.values()):
        return [], {}
    weakest = {}
    for pos in positions:
        differing = {k: v for k, v in comparisons.items() if trials[k][pos] != gear[pos]}
        if not any([i for i in TIER_POS if trial[i] != gear[i]] == [pos] for trial in trials.values()):
            continue
        rival = min(differing, key=lambda k: differing[k]["lower"])
        weakest[str(pos)] = dict(rival=rival, **differing[rival])
    return [int(pos) for pos, v in weakest.items() if v["lower"] > 0], weakest


def groups(name, cfg, gear, db, native, issues):
    for group in ["tier", *cfg["slots"]]:
        if group == "tier":
            positions = cfg["armorPositions"]
            outfits = [joint.transplant(gear, old, TIER_POS) for old in cfg["armor"].values()]
            outfits.extend(
                tier.equip(gear, {int(pos): v}) for pos, menu in cfg["armorChoices"].items() for v in menu
            )
        else:
            positions = cfg["slots"][group]["positions"]
            outfits = []
            for parts in cfg["slots"][group]["choices"]:
                trial = deepcopy(gear)
                for pos, item in zip(positions, parts, strict=True):
                    trial[pos] = item
                outfits.append(trial)
        trials, blocked = {}, {}
        for trial in [gear, *outfits]:
            if gear_problem(trial, db, name[-1]) or any(
                native.get(i, {}).get("unique") and focus.ids(trial).count(i) > 1 for i in focus.ids(trial) if i
            ):
                continue
            problem = limits(trial, issues, native)
            if problem:
                blocked.update(problem)
                continue
            trials[joint.signature(trial)] = trial
        if joint.signature(gear) not in trials or len(trials) < 2:
            raise ValueError(f"{name} {group}: no validated reference and controls")
        yield group, positions, trials, blocked


def confirm_ranged(name, gear, trials, proof, bench):
    # The old experiment on the previous outfit could not separate the 228165 javelin from the bow.
    # Give all seven real weapons the same fresh combats on the exact final outfit.
    fixed_n, seed = 12000, 202612117
    requests, arrivals = {}, {}
    for key, trial in trials.items():
        req = joint.challengers.make_request(bench.parent, name, trial, 0, 0, 0, fixed_n, seed)
        digest = tier.digest(req)
        requests[key] = digest
        if digest not in bench.cache:
            arrivals[digest] = (name, req)
    with ThreadPoolExecutor(max_workers=bench.workers) as pool:
        for key, (samples, origin) in pool.map(bench.point, arrivals.items()):
            bench.cache[key] = samples
            bench.origins[origin] += 1
    worn = joint.signature(gear)
    critical = NormalDist().inv_cdf(1 - 0.01 / (2 * (len(joint.LOOKS) + 1) * comb(len(trials), 2)))
    rivals = {}
    for other in trials.keys() - {worn}:
        measured = proof["requests"]
        common = measured[worn].keys() & measured[other].keys()
        a = joint.pooled(bench, measured[worn], common) + bench.cache[requests[worn]]
        b = joint.pooled(bench, measured[other], common) + bench.cache[requests[other]]
        rivals[other] = dict(
            **joint.review.paired(a, b, critical),
            n=len(a),
            independent=joint.review.paired(bench.cache[requests[worn]], bench.cache[requests[other]], critical),
        )
    return dict(
        seed=seed,
        n=fixed_n,
        critical=critical,
        requests=requests,
        rivals=rivals,
        resolved=all(v["lower"] > 0 for v in rivals.values()),
    )


def run(workers):
    parent = tier.read_parent()
    initial = close.source_plan(joint.FOCUS)
    linked = close.source_plan(joint.WORK)
    result = focus.batch.read(joint.EXPORT)
    if (
        result["plan"] != linked["signature"]
        or result["revision"] != parent["revision"]
        or linked["focus"] != initial["signature"]
    ):
        raise ValueError("Mismatched neutral evidence")
    db = joint.fdb.load(focus.batch.BUILD / "cache/ForeverDB")
    native_db = focus.batch.read(focus.update.ENGINE / "db.json")
    native = {i["id"]: i for i in native_db["items"]}
    destination = WORK / "plan.json.gz"
    if destination.exists():
        plan = close.source_plan(WORK)
        if plan["jointProof"] != tier.digest(result) or plan["parent"] != parent["signature"]:
            raise ValueError("Source campaign has changed")
    else:
        profiles = snapshot(parent, initial, linked, result, native_db, db)
        items = {
            v["id"]
            for cfg in profiles.values()
            for sk in cfg["slots"].values()
            for choice in sk["choices"]
            for v in choice
            if v
        }
        items.update(v["id"] for cfg in profiles.values() for menu in cfg["armorChoices"].values() for v in menu)
        items.update(v["id"] for cfg in profiles.values() for g in cfg["armor"].values() for v in g if v)
        plan = dict(
            profiles=profiles,
            revision=parent["revision"],
            parent=parent["signature"],
            joint=linked["signature"],
            jointProof=tier.digest(result),
            focus=initial["signature"],
            looks=joint.LOOKS,
            listFile=focus.batch.digest(focus.batch.BUILD.parent / "Data/Lists.lua"),
            issues=tier.issue_index(parent, native, items),
        )
        plan["signature"] = tier.digest(plan)
        focus.batch.save(destination, plan)
    (WORK / "samples").mkdir(exist_ok=True)
    bench = Bench(parent, workers)
    report = dict(
        plan=plan["signature"],
        revision=plan["revision"],
        joint=plan["joint"],
        focus=plan["focus"],
        scenario="Dry, neutral, single raid boss",
        coverage="Actual displayed phase-one outfits, their legal ranked alternatives in the tested slots, "
        "and the signed Tier 1 threshold finalists. Conditions are recorded separately on the final outfit.",
        inactiveSet="The absent summon for Spirit of Eskhandar is irrelevant below four equipped set pieces. "
        "A separate unknown weapon proc still blocks that comparison.",
        reviewSha256=focus.batch.digest(Path(__file__)),
        looks=joint.LOOKS,
        rangedConfirmation={"iterations": 12000, "seed": 202612117},
        profiles={},
        outfits=[],
    )
    for name, cfg in plan["profiles"].items():
        gear, passes = cfg["dry"], []
        seen = set()
        for pass_id in range(5):
            key = joint.signature(gear)
            if key in seen:
                raise ValueError(f"{name}: outfit cycle")
            seen.add(key)
            marks, findings = set(), {}
            proposed = deepcopy(gear)
            for slot, positions, trials, blocked in groups(name, cfg, gear, db, native, plan["issues"]):
                proof = joint.compare(name, trials, [NEUTRAL], bench)[0]
                winner = trials[proof["winner"]]
                findings[slot] = dict(
                    comparison=proof,
                    blocked=blocked,
                    positions=positions,
                    trials={k: focus.ids(v) for k, v in trials.items()},
                )
                if blocked or not proof["resolved"]:
                    if slot == "finger" and not blocked:
                        certified, checks = close.incumbent_rings(
                            dict(reference=gear, positions=positions, scenarios=[NEUTRAL], trials=trials),
                            [proof],
                            bench,
                        )
                        marks.update(certified)
                        findings[slot]["individualRings"] = checks
                    if slot == "tier" and not blocked:
                        certified, checks = shared_armor(gear, positions, trials, proof, bench)
                        marks.update(certified)
                        findings[slot]["individualArmor"] = checks
                    continue
                if winner == gear:
                    marks.update(
                        i
                        for i in positions
                        if gear[i]
                        and (
                            slot != "tier"
                            or any(
                                [j for j in TIER_POS if trial[j] != gear[j]] == [i] for trial in trials.values()
                            )
                        )
                    )
                else:
                    for i in TIER_POS if slot == "tier" else positions:
                        proposed[i] = deepcopy(winner[i])
            passes.append(dict(gear=gear, groups=findings))
            print(
                f"{name} pass {pass_id + 1}: changes {[i for i in range(17) if gear[i] != proposed[i]]}; "
                f"checked {sorted(marks)}; {dict(bench.origins)}",
                flush=True,
            )
            if proposed == gear:
                break
            if gear_problem(proposed, db, name[-1]) or limits(proposed, plan["issues"], native):
                raise ValueError(f"{name}: merged outfit is not supported")
            gear = proposed
        else:
            raise ValueError(f"{name}: comparison has not converged")
        # Compare the complete result to the actual live outfit and every distinct proposed predecessor.
        used = {joint.signature(row["gear"]): row["gear"] for row in passes}
        used[joint.signature(cfg["reference"])] = cfg["reference"]
        verification = joint.compare(name, used, [NEUTRAL], bench)[0]
        # A small secondary adjustment can remain tied with the preceding outfit. The complete result
        # must nevertheless beat the actual live reference, with each certified slot checked above.
        live = joint.signature(cfg["reference"])
        if verification["winner"] != joint.signature(gear) or (
            gear != cfg["reference"] and verification["rivals"][live]["lower"] <= 0
        ):
            raise ValueError(f"{name}: final outfit has no verified gain vs the live reference")
        conditional = {}
        for slot, positions, trials, blocked in groups(name, cfg, gear, db, native, plan["issues"]):
            if slot == "ranged":
                confirmation = confirm_ranged(name, gear, trials, findings[slot]["comparison"], bench)
                findings[slot]["confirmation"] = confirmation
                if not confirmation["resolved"]:
                    marks.discard(16)
                elif not blocked:
                    marks.add(16)
                conditions = [(3, 0, 0), (8, 0, 0)]
            elif slot == "finger":
                conditions = [(0, 7, 0)]
            elif slot == "tier":
                conditions = (
                    [(6, 0, 0), (0, 0, 14)]
                    if any(g[9]["id"] == joint.water.STRIDERS for g in trials.values())
                    else [(6, 0, 0)]
                )
            else:
                continue
            conditional[slot] = joint.compare(name, trials, conditions, bench)
        projection = tier.projection(name, cfg["reference"], gear, sorted(marks))
        report["outfits"].append(projection)
        report["profiles"][name] = dict(passes=passes, verification=verification, conditional=conditional)
        focus.batch.save(
            WORK / "progress.json", dict(completed=list(report["profiles"]), counts=dict(bench.origins))
        )
    report["origins"] = dict(bench.origins)
    focus.batch.save(EXPORT, report)
    print(f"{len(report['outfits'])} neutral outfits", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=range(1, 17), default=10)
    with focus.batch.locked(WORK):
        run(parser.parse_args().workers)
