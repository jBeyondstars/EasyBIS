"""Verify the displayed non-tier leaders against their Tier 1 rivals and set thresholds."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from itertools import product
from math import isclose, isfinite
from pathlib import Path
from statistics import NormalDist, fmean

import raid_dps_tier as tier
import raid_dps_water as water


WORK = tier.WORK / "challengers"
EXPORT = tier.batch.BUILD / "corrections/raid_dps_tier_challengers.json"
TARGET = {"DRUID-4": (9, 280996), "HUNTER-2": (9, 280894), "HUNTER-4": (9, 280894), "WARRIOR-1": (2, 280903)}
EXTRA_SEED = 19841227
FERAL_CONTEXTS = set(product((0, 2), (0, 1), (0, 14, 15)))


def feral_outfits(pending, focus_gear, cohorts):
    """Release a focus footwear result only when its exact full outfit also beats the T1 in every context."""
    outfits = []
    for profile in ("DRUID-4-a", "DRUID-4-h"):
        matching = [row for row in pending if row["profile"] == profile]
        reference = focus_gear.get(profile)
        if len(matching) != 1 or not reference or len(reference) != 17 or reference[9].get("id") != water.STRIDERS:
            continue
        candidate = matching[0]
        projected = tier.projection(profile, reference, reference, [9])
        if candidate.get("tierCompetitor") != 280996 or any(
                candidate.get(key) != projected[key] for key in ("reference", "winner", "positions")):
            continue
        if any(candidate.get(key, [0] * 17) != projected.get(key, [0] * 17)
               for key in ("referenceSuffixes", "winnerSuffixes")):
            continue
        rows = [row for row in cohorts if row["profile"] == profile]
        contexts = {(row["mob"], row["area"], row["water"]) for row in rows}
        if len(rows) != len(FERAL_CONTEXTS) or contexts != FERAL_CONTEXTS:
            continue
        if all(row["slot"] == 9 and row["rival"] == 280996 and row["thresholdCount"] == 16
               and row["uniqueBest"] and not row["limits"] and not row["replacements"]
               and row["reference"] == reference and row["best"] == reference
               and row["n"] == (8000 if row["mob"] == 0 or row["water"] == 0 else 2000)
               and row["referenceMinusTier"] > row["halfWidth"] >= 0 for row in rows):
            outfits.append(projected)
    return outfits


def stored(parent, name, request, lookup, specs):
    fingerprint = tier.digest(request)
    n = request["simOptions"]["iterations"]
    # All caches are keyed on the complete native request. Include seed, effect IDs,
    # conditional bonuses, rotation, and the encounter in that key.
    for folder in (
        WORK / "samples",
        tier.WORK / "warrior/samples",
        tier.WORK / "alternatives/samples",
        water.WORK,
        tier.focus.WORK / "feral-feet",
    ):
        path = folder / (fingerprint + ".json.gz")
        if path.is_file():
            row = tier.batch.read(path)
            break
    else:
        match = lookup.get(fingerprint)
        if match:
            path, signature = match
            old = tier.batch.read(path)
            if old["plan"] != signature or old["request"] != fingerprint or old["state"] != "measured":
                raise ValueError(f"Stale matched focus request {fingerprint}")
            if specs and not tier.warrior.active_rotation(name, old["native"]):
                raise ValueError("Archived warrior rotation did not land its main attack")
            values = tier.batch.check_result(old["native"], parent["profiles"][name], n)["dps"]
            row = dict(requestSha256=fingerprint, iterations=n, mean=fmean(values), samples=values)
        else:
            row = tier.simulate(request, parent, name, WORK, specs)
        tier.batch.save(WORK / "samples" / (fingerprint + ".json.gz"), row)
    if (
        row["requestSha256"] != fingerprint
        or row["iterations"] != n
        or len(row["samples"]) != n
        or not all(map(isfinite, row["samples"]))
        or not isclose(fmean(row["samples"]), row["mean"], rel_tol=1e-10)
    ):
        raise ValueError("Conditional checkpoint is not the expected complete, paired DPS sample")
    return row


def cases(parent, configs):
    lookups = {}
    for work in (tier.focus.WORK, tier.focus.WORK / "warrior"):
        source = tier.batch.read(work / "plan.json.gz")
        if tier.digest({k: v for k, v in source.items() if k != "signature"}) != source["signature"]:
            raise ValueError("Invalid signed focus comparison")
        for key, case in source["cases"].items():
            if case["profile"] not in configs:
                continue
            path = work / "results" / (key + ".json.gz")
            if path.exists():
                req = tier.focus.make_request(
                    parent,
                    case["profile"],
                    case["gear"],
                    case["condition"],
                    2000,
                    warrior=bool(source.get("warriorRotation")),
                )
                lookups[tier.digest(req)] = (path, source["signature"])
    return lookups


def make_request(parent, name, gear, mob, area, wet, n, seed):
    warrior = name.startswith("WARRIOR-")
    req = tier.focus.make_request(parent, name, gear, ("mob", mob) if mob else ("generic", 0), n, seed, warrior)
    if area:
        req["encounter"]["areaTypes"] = [area]
    if wet and gear[9]["id"] == water.STRIDERS:
        req = water.wet_request(req, wet)
    return req


def main():
    with tier.batch.locked(WORK):
        parent = tier.read_parent()
        targets = {f"{spec}-{side}": {pos: item} for spec, (pos, item) in TARGET.items() for side in "ah"}
        path = WORK / "plan.json.gz"
        if path.is_file():
            plan = tier.batch.read(path)
            if (tier.digest({key: value for key, value in plan.items() if key != "signature"}) != plan["signature"]
                    or plan["parent"] != parent["signature"] or set(plan["profiles"]) != set(targets)):
                raise ValueError("Invalid signed challenger inventory")
        else:
            plan = tier.make_plan(parent, challengers=targets)
            tier.batch.save(path, plan)
        previous = WORK / "requests.json.gz"
        saved_changes = {}
        if previous.is_file():
            evidence = tier.batch.read(previous)
            if evidence["parent"] != plan["signature"]:
                raise ValueError("The previous cohort inventory belongs to another plan")
            saved_changes = {row["profile"]: {int(slot): value for slot, value in row["replacements"].items()}
                             for row in evidence["cohorts"] if row["replacements"]}
        configs = dict(plan["profiles"])
        lookup = cases(parent, configs)
        native = {i["id"]: i for i in tier.batch.read(Path(parent["engine"]).parent / "db.json")["items"]}
        all_results = {}
        jobs = {}
        tasks = {}
        cohorts = []
        engine = parent["engineSha256"]

        def case(name, gear, mob, area, wet, n=2000):
            seed = tier.batch.SEED if n == 2000 else EXTRA_SEED
            req = make_request(parent, name, gear, mob, area, wet, n, seed)
            key = tier.digest(req)
            if key not in jobs:
                jobs[key] = (name, req)
            return key

        # Test all binary tier thresholds against the actual ordinary choice per slot.
        # Retain clean control outfits for both hunter specs as well as the real Prism outfits.
        alt_plan = tier.batch.read(tier.WORK / "alternatives/plan.json.gz")
        from raid_dps_tier_context import substitute, one
        import sys

        sys.path.insert(0, str(tier.batch.BUILD / "tests"))
        from test_addon import Game

        game = Game(saved="EasyBISDB={altCount=6}")
        game.ns.SetPhase(game.ns, 1)
        native_db = tier.batch.read(Path(parent["engine"]).parent / "db.json")
        db = tier.fdb.load(tier.batch.BUILD / "cache/ForeverDB")
        enchants = tier.focus.enchant_lookup(native_db["enchants"])
        suffixes = {r["id"] for r in native_db["randomSuffixes"]}
        for name, rec in sorted(configs.items()):
            spec, side = name.rsplit("-", 1)
            pos, rival_id = TARGET[spec]
            ref = rec["reference"]
            tiers = {
                i: next(g[i] for g in rec["trials"].values() if native[g[i]["id"]].get("setId") == rec["sets"][0])
                for i in tier.POSITIONS
            }
            refs = [(ref, rec["referenceLimits"], {})]
            if rec["referenceLimits"]:
                cls, index = spec.split("-")
                game.ns.SetSide(game.ns, side)
                picks = game.ns.Ladders.For(cls, int(index), "pve")
                effects = {
                    row.key: one(enchants[row.ids[1]])
                    for row in game.ns.Enchants.For(cls, int(index), 1).values()
                    if row.ids[1]
                }
                replacements = saved_changes.get(name)
                if replacements is None:
                    if tier.batch.digest(tier.batch.BUILD.parent / "Data/Lists.lua") != plan["listSha256"]:
                        raise ValueError("Live alternatives changed since the signed comparison")
                    replacements = substitute(name, rec, picks, native, parent, suffixes, effects, db)
                clean = deepcopy(ref)
                for p, change in replacements.items():
                    clean[p] = change["new"]
                if spec == "HUNTER-4" and clean != alt_plan["profiles"][name]["reference"]:
                    raise ValueError("Prior hunter control changed")
                refs.append((clean, {}, replacements))
            for base, limits, replaced in refs:
                pool = {}
                for flags in product((False, True), repeat=4):
                    changes = {}
                    for i, flag in zip(tier.POSITIONS, flags, strict=True):
                        if flag:
                            changes[i] = tiers[i]
                        elif native[base[i]["id"]].get("setId") == rec["sets"][0]:
                            changes[i] = next(x for x in rec["menus"][str(i)] if x["id"] != tiers[i]["id"])
                    gear = tier.equip(base, changes)
                    tier.add_trial(pool, gear, db, side, native)
                lead = tier.digest(base)[:24]
                rival = tier.digest(tier.equip(base, {pos: {"id": rival_id}}))[:24]
                if lead not in pool or rival not in pool:
                    raise ValueError("The live duel is absent from the threshold lattice")
                envs = [(0, 0)]
                if spec == "DRUID-4":
                    envs += [(2, 0), (0, 1), (2, 1)]
                elif spec.startswith("HUNTER"):
                    envs += [(1, 0), (4, 0)]
                else:
                    envs.append((6, 0))
                for mob, area in envs:
                    for wet in [0, 14, 15] if spec == "DRUID-4" else [0]:
                        samples = {key: case(name, gear, mob, area, wet) for key, gear in pool.items()}
                        extra = {}
                        if spec == "DRUID-4" and (mob == 0 or wet == 0):
                            extra = {key: case(name, pool[key], mob, area, wet, 6000) for key in (lead, rival)}
                        cohorts.append(
                            dict(
                                profile=name,
                                reference=base,
                                replacements=replaced,
                                limits=limits,
                                slot=pos,
                                rivalItem=rival_id,
                                mob=mob,
                                area=area,
                                water=wet,
                                referenceKey=lead,
                                rivalKey=rival,
                                gear=pool,
                                samples=samples,
                                extra=extra,
                            )
                        )
        tier.batch.save(WORK / "requests.json.gz", dict(parent=plan["signature"], engine=engine, cohorts=cohorts))
        with ThreadPoolExecutor(max_workers=6) as pool:
            from concurrent.futures import as_completed

            for key, (name, req) in jobs.items():
                tasks[pool.submit(stored, parent, name, req, lookup, name.startswith("WARRIOR-"))] = key
            for i, future in enumerate(as_completed(tasks), 1):
                all_results[tasks[future]] = future.result()
                if i % 50 == 0 or i == len(tasks):
                    print(f"{i}/{len(tasks)} conditional outfit measurements", flush=True)
        result = []
        critical = NormalDist().inv_cdf(1 - 0.05 / (2 * len(cohorts) * 16 * 15))
        for c in cohorts:
            lead, rival = c["referenceKey"], c["rivalKey"]
            ref, alt = [all_results[c["samples"][k]]["samples"] for k in (lead, rival)]
            short = tier.paired(ref, alt, critical)
            if c["extra"]:
                ref = ref + all_results[c["extra"][lead]]["samples"]
                alt = alt + all_results[c["extra"][rival]]["samples"]
            delta, width = tier.paired(ref, alt, critical)
            high = max(c["samples"], key=lambda k: all_results[c["samples"][k]]["mean"])
            high_samples = all_results[c["samples"][high]]["samples"]
            rivals = {}
            for k, request_id in c["samples"].items():
                if k != high:
                    if c["extra"] and {high, k} == {lead, rival}:
                        m, h = (delta if high == lead else -delta), width
                    else:
                        m, h = tier.paired(high_samples, all_results[request_id]["samples"], critical)
                    rivals[k] = [m, h]
            result.append(
                dict(
                    profile=c["profile"],
                    reference=c["reference"],
                    replacements=c["replacements"],
                    limits=c["limits"],
                    slot=c["slot"],
                    rival=c["rivalItem"],
                    mob=c["mob"],
                    area=c["area"],
                    water=c["water"],
                    n=len(ref),
                    referenceMinusTier=delta,
                    halfWidth=width,
                    firstBlock=short,
                    best=c["gear"][high],
                    bestMean=fmean(high_samples),
                    thresholdCount=len(c["samples"]),
                    uniqueBest=all(m > h for m, h in rivals.values()),
                    critical=critical,
                )
            )
        focus_export = tier.batch.read(tier.focus.RESULT)
        original_focus = tier.batch.read(tier.focus.WORK / "plan.json.gz")
        if (tier.digest({key: value for key, value in original_focus.items() if key != "signature"}) != plan["focusPlan"]
                or original_focus["signature"] != plan["focusPlan"] or focus_export["plan"] != plan["focusPlan"]
                or focus_export["revision"] != parent["revision"] or focus_export["engine"] != engine
                or focus_export["native"] != parent["nativeSha256"]):
            raise ValueError("The focus candidates and T1 results belong to different simulations")
        pending = [row for row in focus_export["tierPending"] if row["profile"] in ("DRUID-4-a", "DRUID-4-h")]
        tier.batch.save(
            EXPORT,
            dict(
                revision=parent["revision"],
                plan=plan["signature"],
                outfits=feral_outfits(pending, original_focus["profiles"], result),
                focusPending=dict(plan=original_focus["signature"], rowsSha256=tier.digest(pending)),
                cohorts=result,
                distinctRequests=len(jobs),
                proof=tier.digest(cohorts),
            ),
        )


if __name__ == "__main__":
    main()
