"""Independent 16,000-fight confirmation of screened Tier 1 outfits and conditional single swaps."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
import math
from statistics import NormalDist, fmean

import raid_dps_tier as tier
import raid_dps_tier_precision as precision
from raid_role_measured import paired_interval

N = 16000
SEED = 58321703
EXPORT = tier.batch.BUILD / "corrections/raid_dps_tier_finalists.json"
ALPHA = 0.05
FINAL_ALPHA = 0.0175
DIRECT_ALPHA = 0.0075
DIRECT_SEED = 64738913


def interval(a, b, critical):
    delta, width = paired_interval(a, b, critical)
    return dict(delta=delta, halfWidth=width, n=len(a))


def winner_set(keys, pairs):
    lost = set()
    for (a, b), row in pairs.items():
        if row["delta"] > row["halfWidth"]:
            lost.add(b)
        elif row["delta"] < -row["halfWidth"]:
            lost.add(a)
    left = set(keys) - lost
    if not left:
        raise ValueError("All finalists excluded")
    return sorted(left)


def load_source(stage):
    folder = tier.WORK / stage
    filename = "raid_dps_tier_precision" + ("_warrior" if stage == "warrior" else "") + ".json"
    proof = tier.batch.read(EXPORT.parent / filename)
    plan = tier.batch.read(folder / "plan.json.gz")
    audit = tier.batch.read(folder / "comparisons.json.gz")
    if (
        tier.digest({k: v for k, v in plan.items() if k != "signature"}) != plan["signature"]
        or plan["signature"] != proof["plan"]
        or proof["plan"] != audit["plan"]
        or proof["originalAudit"] != tier.digest(audit)
        or plan["parent"] != tier.UPDATE_PLAN
        or plan["engine"] != tier.UPDATE_CLI
        or plan["database"] != tier.UPDATE_DB
        or plan["iterations"] != 2000
        or proof["extraIterations"] != precision.EXTRA
        or len({SEED, DIRECT_SEED, plan["seed"], proof["extraSeed"]}) != 4
        or plan.get("contextOnly")
        or bool(plan.get("warriorRotation")) != (stage == "warrior")
    ):
        raise ValueError(f"Unverified prior evidence: {stage}")
    return folder, plan, audit, proof


def tested_gears(rec, evidence, summary):
    gears = {k: v["gear"] for k, v in evidence["evidence"].items()}
    current = summary["winner"]
    gears[tier.digest(current)[:24]] = current
    missing = summary["baselineRequests"].keys() - gears.keys()
    # The precision pass can change leader, and then explore other legal single-slot neighbours.
    pending = list(gears.values())
    while missing and pending:
        previous, pending = pending, []
        for gear in previous:
            for i in tier.POSITIONS:
                for item in tier.menu_for(rec, i):
                    new = tier.equip(gear, {i: item})
                    key = tier.digest(new)[:24]
                    if key in missing:
                        gears[key] = new
                        pending.append(new)
                        missing.remove(key)
    if missing or any(k != tier.digest(gear)[:24] for k, gear in gears.items()):
        raise ValueError("Unresolved prior equipment request")
    return {k: gears[k] for k in summary["baselineRequests"]}


def samples(parent, profile, gear, folder, n, seed, humanoid, corrected, expect=None, create=False):
    req = tier.request(parent, profile, gear, n, corrected)
    req["simOptions"]["randomSeed"] = str(seed)
    if humanoid:
        req["encounter"]["targets"][0]["mobType"] = 6
    key = tier.digest(req)
    if expect and expect != key:
        raise ValueError(f"{profile}: prior request no longer matches")
    path = folder / (key + ".json.gz")
    if create and not path.exists():
        tier.batch.save(path, tier.simulate(req, parent, profile, folder, corrected))
    row = tier.batch.read(path)
    spell = tier.warrior.SIGNATURE_SPELL.get(profile.rsplit("-", 1)[0])
    if (
        row["requestSha256"] != key
        or row["iterations"] != n
        or len(row["samples"]) != n
        or not all(map(math.isfinite, row["samples"]))
        or not math.isclose(fmean(row["samples"]), row["mean"], rel_tol=1e-10)
        or corrected
        and create
        and row.get("actions", {}).get(str(spell), 0) <= 0
    ):
        raise ValueError(f"{profile}: incomplete or inactive checkpoint {key}")
    return row


def finalize(stage, parent, workers, db, native, only=None):
    folder, plan, audit, proof = load_source(stage)
    dest = folder / "finalists"
    dest.mkdir(exist_ok=True)
    status, projections = {}, []
    corrected = stage == "warrior"
    for profile, summary in sorted(proof["profiles"].items()):
        if only and profile not in only:
            continue
        if summary["modelLimits"] or (profile.startswith("WARRIOR-") != corrected):
            continue
        rec = plan["profiles"][profile]
        gears = tested_gears(rec, audit["profiles"][profile], summary)
        first = tier.digest(summary["winner"])[:24]
        cap = math.prod(len(tier.menu_for(rec, i)) for i in tier.POSITIONS)
        # Half of the per-profile 5% error budget over both previous looks and every
        # possible pair in the four-slot menu. Screen on those simultaneous bounds.
        screen = NormalDist().inv_cdf(1 - ALPHA / 2 / (2 * cap * (cap - 1)))
        old = [first] + sorted(
            k for k, r in summary["rivals"].items() if r["delta"] <= r["halfWidth"] * screen / summary["critical"]
        )
        if len(old) > 4:
            status[profile] = dict(skipped="More than four plausible finalists", finalists=old)
            continue
        rivals = list(old)
        four = []
        if corrected:
            four = [
                k
                for k, gear in gears.items()
                if sum(native.get(piece.get("id"), {}).get("setId") == 2102 for piece in gear) >= 4
            ]
            if four and not set(four).intersection(rivals):
                # Pick the best available four-piece challenger using only prior data.
                rivals.append(min(four, key=lambda k: summary["rivals"].get(k, {"delta": 0})["delta"]))
        if len(rivals) > 4:
            status[profile] = dict(
                skipped="Conditional and generic finalists exceed bounded protocol", finalists=old
            )
            continue
        mobs = [0, 6] if corrected and set(rivals).intersection(four) and set(rivals) - set(four) else [0]
        if len(rivals) < 2:
            route = (
                tier.projection(profile, rec["reference"], gears[first], summary["valid"])
                if summary["valid"]
                else None
            )
            if route:
                projections.append(route)
            status[profile] = dict(
                skipped="Already resolved at previous look", finalists=old, priorCritical=screen, projected=route
            )
            continue
        comparisons = math.comb(len(rivals), 2) * len(mobs)
        # Remaining alpha is spent on every pair and both planned target types.
        # This holdout is independent of the two seeds that selected the finalists.
        z = NormalDist().inv_cdf(1 - FINAL_ALPHA / (2 * comparisons))
        todo = [(m, k) for m in mobs for k in rivals]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            measured = dict(
                zip(
                    todo,
                    pool.map(
                        lambda x: samples(
                            parent, profile, gears[x[1]], dest, N, SEED, x[0] == 6, corrected, create=True
                        ),
                        todo,
                    ),
                    strict=True,
                )
            )
        report = {}
        surviving = {}
        for mob in mobs:
            comparisons_by_pair = {
                (a, b): interval(measured[mob, a]["samples"], measured[mob, b]["samples"], z)
                for a, b in combinations(rivals, 2)
            }
            # A control eliminated on generic in the first two looks may not overturn
            # an unrelated prior interval, but a contradictory holdout forbids projection.
            winners = winner_set(rivals, comparisons_by_pair)
            surviving[mob] = winners
            report[str(mob)] = dict(
                survivors=winners,
                edges=[dict(a=a, b=b, **r) for (a, b), r in comparisons_by_pair.items()],
                requests={k: measured[mob, k]["requestSha256"] for k in rivals},
                means={k: measured[mob, k]["mean"] for k in rivals},
            )
            if corrected:
                spell = str(tier.warrior.SIGNATURE_SPELL[profile.rsplit("-", 1)[0]])
                report[str(mob)]["activation"] = {
                    "spell": int(spell),
                    "requiresPositiveCastsAndDamage": True,
                    "damage": {k: measured[mob, k]["actions"][spell] for k in rivals},
                }
        eligible = set(surviving[0]) & set(old)
        ambiguous = not eligible or bool(set(surviving[0]) - set(old))
        all_survivors = sorted(set().union(*surviving.values()))
        valid = set(rec["targets"]) | {
            i for i in tier.POSITIONS if any(gears[k][i] != rec["reference"][i] for k in all_survivors)
        }
        common = [
            i
            for i in sorted(valid)
            if all(gears[k][i] == gears[all_survivors[0]][i] for k in all_survivors)
            and any(gear[i] != gears[all_survivors[0]][i] for gear in gears.values())
        ]
        route = None
        direct = {}
        missing = []
        if not ambiguous and len(all_survivors) == 1:
            winner = gears[all_survivors[0]]
            missing = sorted(tier.neighbours(winner, rec, db, profile[-1], native).keys() - gears.keys())
            if (
                not missing
                and all(winner[i] == rec["reference"][i] or i in common for i in tier.POSITIONS)
                and common
            ):
                route = tier.projection(profile, rec["reference"], winner, common)
        if not route and not ambiguous:
            direct, route = single_projection(
                parent,
                profile,
                rec,
                gears,
                common,
                gears[all_survivors[0]],
                summary,
                folder,
                screen,
                plan,
                corrected,
                db,
                native,
                bool(len(mobs) > 1),
                workers,
            )
        if route:
            projections.append(route)
        status[profile] = dict(
            priorCandidates=old,
            tested=rivals,
            gear={k: gears[k] for k in rivals},
            priorCritical=screen,
            holdoutCritical=z,
            groups=report,
            common=common,
            missingWinnerNeighbours=missing,
            singleSwapChecks=direct,
            projected=route,
            humanoidCoverage="independent comparison of selected neutral finalists and four-piece control only"
            if 6 in mobs
            else None,
            priorTested=len(gears),
            possibleMenuSize=cap,
        )
        print(
            profile,
            "prior",
            len(old),
            "holdout",
            len(rivals) * len(mobs),
            "survivors",
            surviving,
            "projection",
            route and route["positions"],
            flush=True,
        )
    return dict(
        plan=plan["signature"],
        precision=tier.digest(proof),
        originalAudit=tier.digest(audit),
        profiles=status,
        outfits=projections,
    )


def single_projection(
    parent,
    profile,
    rec,
    gears,
    shared,
    winner,
    summary,
    work,
    screen,
    plan,
    corrected,
    db,
    native,
    conditional,
    workers,
):
    """An invariant item only transfers if it also wins directly on the displayed outfit."""
    choices, checks = {}, {}
    if conditional:
        # A changed slot shared by both target-specific winners must be confirmed on
        # the reference, which can wear a different number of set pieces. An unchanged
        # slot need not be retested after selecting a single changed item to project.
        changed = [i for i in shared if rec["reference"][i] != winner[i]]
        if changed:
            shared = [min(changed, key=lambda i: (i not in rec["targets"], i))]
    for pos in shared:
        menu = {}
        for item in tier.menu_for(rec, pos):
            gear = tier.equip(rec["reference"], {pos: item})
            tier.add_trial(menu, gear, db, profile[-1], native)
        wanted = tier.equip(rec["reference"], {pos: winner[pos]})
        key = tier.digest(wanted)[:24]
        if key not in menu or len(menu) < 2:
            continue
        if not menu.keys() <= gears.keys():
            checks[str(pos)] = {
                "item": winner[pos]["id"],
                "unresolved": "untested legal single-slot rivals",
                "missing": sorted(menu.keys() - gears.keys()),
            }
            continue
        original = {
            k: samples(
                parent,
                profile,
                g,
                work / "samples",
                plan["iterations"],
                plan["seed"],
                False,
                corrected,
                expect=summary["baselineRequests"][k],
            )
            for k, g in menu.items()
        }
        second = {
            k: samples(
                parent,
                profile,
                menu[k],
                work / "precision",
                precision.EXTRA,
                precision.EXTRA_SEED,
                False,
                corrected,
                expect=summary["extraRequests"][k],
            )
            for k in menu.keys() & summary["extraRequests"].keys()
        }
        contrasts = {}
        for k in sorted(menu.keys() - {key}):
            a, b = original[key]["samples"], original[k]["samples"]
            if key in second and k in second:
                a, b = a + second[key]["samples"], b + second[k]["samples"]
            contrasts[k] = interval(a, b, screen)
        pending = [k for k, d in contrasts.items() if abs(d["delta"]) <= d["halfWidth"]]
        lost = any(d["delta"] < -d["halfWidth"] for d in contrasts.values())
        extra = {}
        passed = not lost and not pending
        # Select before looking at this fourth seed. Family includes every planned
        # direct contrast, both target types when needed, and all shared positions.
        z = NormalDist().inv_cdf(
            1 - DIRECT_ALPHA / (2 * len(shared) * (len(menu) - 1) * (2 if conditional else 1))
        )

        def verify(keys, mob, n):
            trial_keys = [key] + list(keys)
            with ThreadPoolExecutor(max_workers=workers) as pool:
                data = dict(
                    zip(
                        trial_keys,
                        pool.map(
                            lambda k: samples(
                                parent,
                                profile,
                                menu[k],
                                work / "finalists",
                                n,
                                DIRECT_SEED,
                                mob == 6,
                                corrected,
                                create=True,
                            ),
                            trial_keys,
                        ),
                        strict=True,
                    )
                )
            pairs = {k: interval(data[key]["samples"], data[k]["samples"], z) for k in keys}
            extra[str(mob)] = dict(
                critical=z,
                seed=DIRECT_SEED,
                iterations=n,
                requests={k: r["requestSha256"] for k, r in data.items()},
                comparisons=pairs,
            )
            return all(d["delta"] > d["halfWidth"] for d in pairs.values())

        if not lost and 0 < len(pending) <= 3:
            passed = verify(pending, 0, N)
        if passed and conditional:
            # No previous humanoid screening exists for these isolated substitutions.
            # Check all already-enumerated rivals rather than assuming a neutral bound.
            passed = verify(sorted(menu.keys() - {key}), 6, 4000)
        checks[str(pos)] = dict(
            item=winner[pos]["id"],
            case=key,
            win=passed,
            comparisons=contrasts,
            requests={k: r["requestSha256"] for k, r in original.items()},
            extraRequests={k: r["requestSha256"] for k, r in second.items()},
            independent=extra,
        )
        if passed:
            choices[pos] = wanted
    if not choices:
        return checks, None
    # Multiple changed, individually tested pieces cannot be composed from a single
    # baseline. Keep one actual winning swap, preferring a requested T1 slot.
    candidates = [i for i in choices if choices[i] != rec["reference"]]
    if candidates:
        pos = min(candidates, key=lambda i: (i not in rec["targets"], i))
        return checks, tier.projection(profile, rec["reference"], choices[pos], [pos])
    return checks, tier.projection(profile, rec["reference"], rec["reference"], sorted(choices))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    parser.add_argument(
        "--warm-profile",
        action="append",
        help="Cache the named profiles; the complete run writes the combined export.",
    )
    args = parser.parse_args()
    parent = tier.read_parent()
    db = tier.fdb.load(tier.batch.BUILD / "cache/ForeverDB")
    native = {i["id"]: i for i in tier.batch.read(tier.Path(parent["engine"]).parent / "db.json")["items"]}
    sources = {}
    outfits = []
    for stage in ("live", "warrior"):
        sources[stage] = finalize(stage, parent, args.workers, db, native, args.warm_profile)
        outfits.extend(sources[stage]["outfits"])
    if args.warm_profile:
        return
    out = dict(
        parent=parent["signature"],
        engine=tier.UPDATE_CLI,
        database=tier.UPDATE_DB,
        revision=parent["revision"],
        seed=SEED,
        iterations=N,
        alphaPerProfile=ALPHA,
        screenAlpha=ALPHA / 2,
        holdoutAlpha=FINAL_ALPHA,
        directAlpha=DIRECT_ALPHA,
        directSeed=DIRECT_SEED,
        sources=sources,
        outfits=outfits,
        scope="displayed default-faction gear, tested T1 combinations and legal one-slot rivals; neutral level 63 boss; additional humanoid comparisons concern only explicitly remeasured finalists",
    )
    out["signature"] = tier.digest(out)
    tier.batch.save(EXPORT, out)
    print(EXPORT, len(outfits), "projectable profiles", out["signature"], flush=True)


if __name__ == "__main__":
    main()
